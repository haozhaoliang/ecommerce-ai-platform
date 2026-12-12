"""MCP stdio Catalog 工具服务；供真实 Client 进程调用，不包含模型调用。

Stage 07 数据来源（按环境变量选择，两条路径均为只读）：
- 配置 CATALOG_API_BASE_URL 时：以专用服务身份（CATALOG_SERVICE_USERNAME /
  CATALOG_SERVICE_PASSWORD，经 /api/auth/login 换取 Bearer Token）调用共享后端
  GET /api/catalog/skus/{sku_code}/availability，返回真实业务库存；
- 未配置时：保留原有 CATALOG_DATA_JSON 进程注入合成数据路径（离线测试用）。
异常边界：未知 SKU、鉴权失败、服务不可达均抛出可理解的 ValueError，
由 MCP 框架转换为 isError 工具结果；本服务不执行任何写入操作。
"""

import json
import os
import urllib.error
import urllib.request
from urllib.parse import quote

from mcp.server.fastmcp import FastMCP

server = FastMCP("catalog-stdio")

_HTTP_TIMEOUT_SECONDS = 5.0


def _lookup_shared_backend(sku_code: str, base_url: str) -> dict:
    """以最小权限服务身份只读查询共享后端 SKU 可售库存。

    调用链：login 获取 Token → GET availability → 映射为工具契约字段。
    不缓存凭据到磁盘；Token 仅存在于本次进程内存。
    """
    username = os.environ.get("CATALOG_SERVICE_USERNAME", "")
    password = os.environ.get("CATALOG_SERVICE_PASSWORD", "")
    if not username or not password:
        raise ValueError("已配置 CATALOG_API_BASE_URL 但缺少 CATALOG_SERVICE_USERNAME/PASSWORD 服务身份凭据")
    base = base_url.rstrip("/")
    login_body = json.dumps({"username": username, "password": password}).encode()
    login_req = urllib.request.Request(
        f"{base}/api/auth/login", data=login_body,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(login_req, timeout=_HTTP_TIMEOUT_SECONDS) as resp:
            token = json.loads(resp.read()).get("access_token", "")
    except urllib.error.HTTPError as exc:
        raise ValueError(f"Catalog 服务身份登录失败（HTTP {exc.code}）") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ValueError(f"无法连接共享目录服务 {base}: {exc}") from exc
    if not token:
        raise ValueError("共享后端登录响应缺少 access_token")

    url = f"{base}/api/catalog/skus/{quote(sku_code, safe='')}/availability"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_SECONDS) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ValueError(f"未知 SKU: {sku_code}") from exc
        if exc.code in (401, 403):
            raise ValueError(f"Catalog 服务身份鉴权失败或权限不足（HTTP {exc.code}）") from exc
        raise ValueError(f"共享目录服务返回错误（HTTP {exc.code}）") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise ValueError(f"无法连接共享目录服务 {base}: {exc}") from exc
    return {
        "sku_code": payload.get("sku_code", sku_code),
        "available": int(payload.get("available", 0)),
        "source": "shared-catalog-api",
    }


@server.tool()
def catalog_lookup(sku_code: str) -> dict:
    """查询 SKU 实时可售库存（只读）。

    配置 CATALOG_API_BASE_URL 时查询共享后端真实商品数据；
    否则回退到当前进程注入的合成 Catalog（CATALOG_DATA_JSON）。
    """
    base_url = os.environ.get("CATALOG_API_BASE_URL", "").strip()
    if base_url:
        return _lookup_shared_backend(sku_code, base_url)
    raw = os.environ.get("CATALOG_DATA_JSON", "[]")
    try:
        rows = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("CATALOG_DATA_JSON 不是合法 JSON") from exc
    for row in rows:
        if row.get("sku_code") == sku_code:
            return {
                "sku_code": sku_code,
                "available": int(row.get("available", 0)),
                "source": "mcp-stdio-catalog",
            }
    raise ValueError(f"未知 SKU: {sku_code}")


if __name__ == "__main__":
    server.run(transport="stdio")
