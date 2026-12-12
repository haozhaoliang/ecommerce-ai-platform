"""真实API验收诊断辅助：执行阶段清单、异常安全分类与密钥脱敏。

只被 scripts/real_api_acceptance.py 与相应离线测试使用，不承载业务语义；
错误信息一律先脱敏再落盘，禁止写入完整密钥、Authorization头或请求正文。
"""
from __future__ import annotations

import os

from .store import DomainError

# 验收脚本按此顺序推进并记录阶段；未到达的阶段在报告中列为not_executed_stages。
STAGES = [
    "settings_validation",
    "provider_initialization",
    "llm_probe",
    "embedding_probe",
    "reranker_probe",
    "agent_evaluation",
    "judge_evaluation",
]

# 可能出现在环境变量中的敏感凭据；仅读取用于脱敏替换，绝不写入任何报告。
_SECRET_ENVS = (
    "DASHSCOPE_API_KEY",
    "DASHSCOPE_STANDARD_API_KEY",
    "LLM_API_KEY",
    "CS_EMBEDDING_API_KEY",
    "CS_RERANK_API_KEY",
    "LANGSMITH_API_KEY",
    "ARK_API_KEY",
)


def secret_values() -> list[str]:
    """收集当前进程已配置的密钥明文，供redact()替换；短值忽略以免误伤普通文本。"""
    return [value for value in (os.getenv(name, "") for name in _SECRET_ENVS) if len(value) >= 8]


def redact(text, secrets) -> str:
    """把文本中出现的任何密钥明文替换为***；不解析、不打印密钥本身。"""
    text = str(text)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "***")
    return text


def error_info(stage: str, exc: BaseException, secrets) -> dict:
    """把异常安全地转为可落盘诊断：类型、脱敏原因、HTTP状态与底层异常链。

    - DomainError保留业务code与HTTP状态；
    - openai/httpx异常若携带response则提取状态码；
    - cause_chain沿__cause__/__context__最多记录5层，含httpx底层异常分类，
      便于区分DNS/连接/超时/SSL等故障，而不复制可能含敏感数据的完整消息。
    """
    info: dict = {"stage": stage, "type": type(exc).__name__}
    if isinstance(exc, DomainError):
        info["code"] = exc.code
        info["http_status"] = exc.status
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status is not None:
        info["http_status"] = status
    message = redact(exc, secrets)[:500]
    if message and message != info["type"]:
        info["message"] = message
    chain: list[str] = []
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen and len(chain) < 5:
        seen.add(id(current))
        chain.append(type(current).__name__)
        following = current.__cause__ or current.__context__
        current = following if following is not current else None
    info["cause_chain"] = chain
    return info
