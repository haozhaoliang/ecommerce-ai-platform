"""知识发布的可替换 Embedding 适配器。

本阶段未获得付费模型调用授权，因此本地验收显式使用可重复的字符 n-gram
哈希向量。它只用于验证 PostgreSQL/pgvector 数据流，不宣称具有生产语义模型效果。
切换真实 Provider 时必须显式配置，失败不会静默降级。
"""

import hashlib
import math
import re

VECTOR_DIMENSION = 1024
LOCAL_MODEL_ID = "local-hash-ngram-1024-v1"


def _tokens(text: str) -> list[str]:
    """同时保留中文字符二元组和英文/数字词，使 SKU 与商品术语可重复匹配。"""

    normalized = re.sub(r"\s+", " ", text.strip().lower())
    compact = normalized.replace(" ", "")
    grams = [compact[index : index + 2] for index in range(max(len(compact) - 1, 0))]
    words = re.findall(r"[a-z0-9_-]+", normalized)
    return grams + words or [normalized]


def embed_local(text: str) -> list[float]:
    """生成归一化稀疏哈希向量，供无外部 API 的真实 pgvector 集成测试。"""

    vector = [0.0] * VECTOR_DIMENSION
    for token in _tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % VECTOR_DIMENSION
        vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]
