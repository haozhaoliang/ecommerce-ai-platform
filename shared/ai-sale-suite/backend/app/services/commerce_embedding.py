"""电商知识库 Embedding 适配器。默认离线，真实 Provider 缺配置直接报错。"""

from __future__ import annotations

import os
import requests

from app.config import get_settings
from app.services.local_embedding import LOCAL_MODEL_ID, embed_local


def embed_text(text: str) -> tuple[list[float], str]:
    """返回向量与模型 ID，调用方据此隔离不同向量版本。"""
    settings = get_settings()
    provider = settings.commerce_embedding_provider.strip().lower()
    if provider == "local":
        return embed_local(text), LOCAL_MODEL_ID
    if provider != "openai-compatible":
        raise RuntimeError(f"不支持的 COMMERCE_EMBEDDING_PROVIDER: {provider}")
    # 普通百炼密钥与 Token Plan 密钥严格分离，禁止读取 DASHSCOPE_API_KEY。
    api_key = "".join(os.environ.get("DASHSCOPE_STANDARD_API_KEY", "").split())
    if not api_key:
        raise RuntimeError("已选择真实 Embedding，但未配置 DASHSCOPE_STANDARD_API_KEY")
    if not settings.commerce_embedding_model or not settings.commerce_embedding_base_url:
        raise RuntimeError("真实 Embedding 必须配置 COMMERCE_EMBEDDING_MODEL 和 COMMERCE_EMBEDDING_BASE_URL")
    response = requests.post(
        f"{settings.commerce_embedding_base_url.rstrip('/')}/embeddings",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": settings.commerce_embedding_model, "input": [text], "dimensions": 1024},
        timeout=settings.commerce_embedding_timeout_seconds,
    )
    if response.status_code != 200:
        raise RuntimeError(f"真实 Embedding 请求失败 HTTP {response.status_code}: {response.text[:500]}")
    items = (response.json().get("data") or [])
    if not items or not items[0].get("embedding"):
        raise RuntimeError("真实 Embedding 响应缺少 data[0].embedding")
    return [float(value) for value in items[0]["embedding"]], settings.commerce_embedding_model
