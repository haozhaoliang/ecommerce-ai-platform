"""百炼文本 Reranker 适配器（原生协议）；仅使用普通 DASHSCOPE_STANDARD_API_KEY。

Stage 12C：12B 实测百炼兼容模式不存在 /reranks 路由（404 空体），
改用已验证的原生端点 /api/v1/services/rerank/text-rerank/text-rerank：
请求体 input.query/input.documents + parameters.top_n/return_documents，
响应 output.results[{index, relevance_score}]，对外返回契约保持不变。
端点解析：COMMERCE_RERANK_BASE_URL 若已是完整原生端点（含 /services/rerank/）
则直接使用；否则取其 scheme://host 拼原生路径，保持 Provider 可替换。
失败直接抛错，不静默降级。
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

import requests

# 12B 实测验证过的百炼原生 Rerank 路径（相对服务根）
NATIVE_RERANK_PATH = "/api/v1/services/rerank/text-rerank/text-rerank"


def _resolve_endpoint() -> str:
    """解析原生 Rerank 端点：完整端点覆盖优先，否则由 base_url 的 host 推导。"""
    base_url = os.getenv(
        "COMMERCE_RERANK_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"
    ).rstrip("/")
    if "/services/rerank/" in base_url:
        return base_url
    parsed = urlparse(base_url)
    return f"{parsed.scheme}://{parsed.netloc}{NATIVE_RERANK_PATH}"


def rerank(query: str, documents: list[str], model: str = "qwen3.7-text-rerank") -> list[dict]:
    """调用百炼原生 Rerank 端点，返回 [{index, relevance_score}]，失败直接抛错。"""
    api_key = "".join(os.environ.get("DASHSCOPE_STANDARD_API_KEY", "").split())
    if not api_key:
        raise RuntimeError("Reranker 需要 DASHSCOPE_STANDARD_API_KEY")
    response = requests.post(
        _resolve_endpoint(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "input": {"query": query, "documents": documents},
            "parameters": {"return_documents": False, "top_n": len(documents)},
        },
        timeout=int(os.getenv("COMMERCE_RERANK_TIMEOUT_SECONDS", "30")),
    )
    if response.status_code != 200:
        raise RuntimeError(f"Reranker 请求失败 HTTP {response.status_code}: {response.text[:500]}")
    results = (response.json().get("output") or {}).get("results")
    if not isinstance(results, list):
        raise RuntimeError("Reranker 响应缺少 output.results（原生协议契约不符）")
    return results
