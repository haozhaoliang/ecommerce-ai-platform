"""Stage 07 验收：MCP Client -> stdio Server -> 共享后端真实商品数据（全程只读）。

验证点：
1. stdio 子进程真实启动、MCP 初始化握手、工具发现与参数 Schema；
2. catalog_lookup 经 svc-mcp07 最小权限服务身份查询共享后端真实库存，
   返回字段与 REST availability 一致，source=shared-catalog-api；
3. 未知 SKU 返回可理解的 isError 错误；
4. 服务身份 /api/auth/me 仅含 catalog.read，无门户/写入权限；
5. 调用前后库存 observed_at/version 不变，证明无写入。

运行前置：共享后端 8004 已启动，svc-mcp07 已经 provision 脚本供给；
凭据取自环境变量或平台 .runtime/runtime.env（gitignored），不打印任何密钥。
"""

import asyncio
import json
import os
import sys
import urllib.request
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]
PLATFORM_ROOT = ROOT.parent
BASE_URL = os.environ.get("CATALOG_API_BASE_URL", "http://127.0.0.1:8004").rstrip("/")
SKU = os.environ.get("STAGE07_TEST_SKU", "DEMO-COFFEE-LIGHT")


def _service_password() -> str:
    pwd = os.environ.get("SERVICE_MCP07_PASSWORD", "")
    if pwd:
        return pwd
    env_file = PLATFORM_ROOT / ".runtime/runtime.env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith("SERVICE_MCP07_PASSWORD="):
                return line.split("=", 1)[1]
    raise SystemExit("缺少 SERVICE_MCP07_PASSWORD（环境变量或 .runtime/runtime.env）")


def _rest(path: str, token: str = "", payload: dict | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers,
                                 method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read())


async def main() -> None:
    password = _service_password()
    token = _rest("/api/auth/login", payload={"username": "svc-mcp07", "password": password})["access_token"]

    # 最小权限身份契约：仅 catalog.read，无门户/系统/写入权限。
    me = _rest("/api/auth/me", token)
    assert me["permissions"] == ["catalog.read"], me["permissions"]
    assert me["roles"] == ["service_mcp07"], me["roles"]
    assert not me["systems"], me["systems"]

    before = _rest(f"/api/catalog/skus/{SKU}/availability", token)

    env = dict(os.environ)
    env.update({
        "CATALOG_API_BASE_URL": BASE_URL,
        "CATALOG_SERVICE_USERNAME": "svc-mcp07",
        "CATALOG_SERVICE_PASSWORD": password,
    })
    env.pop("CATALOG_DATA_JSON", None)
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "scripts/stdio_catalog_server.py")],
        cwd=str(ROOT), env=env,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            tool = next(t for t in tools.tools if t.name == "catalog_lookup")
            schema = tool.inputSchema
            assert schema.get("type") == "object"
            assert "sku_code" in schema.get("properties", {})
            assert schema["properties"]["sku_code"].get("type") == "string"
            assert "sku_code" in schema.get("required", [])

            result = await session.call_tool("catalog_lookup", {"sku_code": SKU})
            assert not result.isError, result.content
            payload = json.loads(result.content[0].text)
            assert payload == {
                "sku_code": before["sku_code"],
                "available": before["available"],
                "source": "shared-catalog-api",
            }, payload

            bad = await session.call_tool("catalog_lookup", {"sku_code": "NO-SUCH-SKU-STAGE07"})
            assert bad.isError
            assert "未知 SKU" in bad.content[0].text, bad.content[0].text

    after = _rest(f"/api/catalog/skus/{SKU}/availability", token)
    assert after == before, "库存证据在工具调用前后发生变化，疑似写入"

    print(json.dumps({
        "transport": "stdio",
        "backend": BASE_URL,
        "identity": {"username": "svc-mcp07", "permissions": me["permissions"]},
        "tool": "catalog_lookup",
        "arguments": {"sku_code": SKU},
        "result": payload,
        "unknown_sku_error": bad.content[0].text,
        "read_only_evidence": "availability observed_at/version unchanged",
    }, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
