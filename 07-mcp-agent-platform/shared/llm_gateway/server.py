"""
LLM 网关 MCP Server — 统一的大模型调用入口。

暴露 Tool：
  - chat_completion : 对话补全（自动路由到配置的模型）
  - embedding       : 文本向量化
  - list_models     : 列出可用模型

Provider 可配置（Stage 12A）：Chat 与 Embedding 各自独立绑定
LLM_CHAT_* / LLM_EMBEDDING_* 环境变量（回落历史 ARK_*），可分别指向
Token Plan、百炼标准服务等任意 OpenAI 兼容端点；密钥只存系统环境。

启动：uv run shared/llm_gateway/server.py
端口：9001
传输：Streamable HTTP → http://127.0.0.1:9001/mcp
"""

import os
import sys
import logging
from pathlib import Path

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env")

from doubao import OpenAICompatClient
from router import ModelRouter

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("llm-gateway")

# ── 初始化 ──────────────────────────────────────────────

# Stage 07：mcp 1.9.4 有状态会话在客户端 DELETE 结束会话时会以 ClosedResourceError
# 击穿 SessionManager 任务组，导致其后所有请求 500（Task group is not initialized）。
# 网关本就按“每次调用新建短会话”使用，故启用 stateless_http 配置规避该 SDK 缺陷；
# 不改动任何工具实现，stdio 传输不受影响。
server = FastMCP("llm-gateway", host="127.0.0.1", port=9001, stateless_http=True)

# Stage 12A：Chat 与 Embedding 凭据拆分，Provider 中立、随时可换。
# 优先读 LLM_CHAT_* / LLM_EMBEDDING_*（系统环境变量注入，密钥不落仓库），
# 缺省回落历史 ARK_*（火山）配置，保持向后兼容。
def _env_pref(new_name: str, old_name: str) -> str:
    """新环境变量优先，回落旧变量；只取值用于构造客户端，绝不打印。"""
    return os.environ.get(new_name) or os.environ.get(old_name, "")


CHAT_API_KEY = _env_pref("LLM_CHAT_API_KEY", "ARK_API_KEY")
CHAT_BASE_URL = _env_pref("LLM_CHAT_BASE_URL", "ARK_BASE_URL")
CHAT_ENDPOINT = _env_pref("LLM_CHAT_MODEL", "ARK_CHAT_MODEL")
EMBEDDING_API_KEY = _env_pref("LLM_EMBEDDING_API_KEY", "ARK_API_KEY")
EMBEDDING_BASE_URL = _env_pref("LLM_EMBEDDING_BASE_URL", "ARK_BASE_URL")
EMBEDDING_ENDPOINT = _env_pref("LLM_EMBEDDING_MODEL", "ARK_EMBEDDING_MODEL")

# 未配置时客户端为 None：服务仍可启动（list_models/健康检查可用），
# 实际调用在工具入口响亮报错（fail-closed），不静默降级、不伪造结果。
chat_client = (
    OpenAICompatClient(api_key=CHAT_API_KEY, base_url=CHAT_BASE_URL)
    if CHAT_API_KEY and CHAT_BASE_URL else None
)
embedding_client = (
    OpenAICompatClient(api_key=EMBEDDING_API_KEY, base_url=EMBEDDING_BASE_URL)
    if EMBEDDING_API_KEY and EMBEDDING_BASE_URL else None
)

router = ModelRouter()


# ── Tools ───────────────────────────────────────────────

@server.tool()
async def chat_completion(
    messages: list[dict],
    project_id: str,
    model: str = "auto",
    temperature: float = 0.7,
    max_tokens: int = 2000,
) -> dict:
    """统一的 LLM 对话接口，自动路由到配置的模型。

    Args:
        messages: 对话消息列表，格式 [{"role": "user", "content": "..."}]
        project_id: 调用方项目标识（用于日志和配额追踪）
        model: 逻辑模型名 — "auto" 使用默认，或 "doubao-pro" / "doubao-lite"
            （历史逻辑标签；实际调用端点由 LLM_CHAT_MODEL 环境变量决定）
        temperature: 生成温度，0-1 之间
        max_tokens: 最大生成 token 数
    """
    if chat_client is None or not CHAT_ENDPOINT:
        raise RuntimeError(
            "Chat Provider 未配置：请在系统环境变量设置 LLM_CHAT_API_KEY / "
            "LLM_CHAT_BASE_URL / LLM_CHAT_MODEL（或历史 ARK_* 配置）。"
        )
    model_name = router.resolve(model)
    model_cfg = router.get_model_config(model_name)
    effective_max_tokens = min(max_tokens, model_cfg.get("max_tokens", max_tokens))

    logger.info(
        "chat_completion | project=%s model=%s max_tokens=%d",
        project_id, model_name, effective_max_tokens,
    )

    result = await chat_client.chat_completion(
        model=CHAT_ENDPOINT,
        messages=messages,
        temperature=temperature,
        max_tokens=effective_max_tokens,
    )
    result["model"] = model_name
    result["project_id"] = project_id
    return result


@server.tool()
async def embedding(
    texts: list[str],
    project_id: str,
) -> dict:
    """统一的文本向量化接口。

    Args:
        texts: 要向量化的文本列表
        project_id: 调用方项目标识
    """
    if embedding_client is None or not EMBEDDING_ENDPOINT:
        raise RuntimeError(
            "Embedding Provider 未配置：请在系统环境变量设置 LLM_EMBEDDING_API_KEY / "
            "LLM_EMBEDDING_BASE_URL / LLM_EMBEDDING_MODEL（或历史 ARK_* 配置）。"
        )
    logger.info("embedding | project=%s texts=%d", project_id, len(texts))

    result = await embedding_client.embedding(
        model=EMBEDDING_ENDPOINT,
        texts=texts,
    )
    result["project_id"] = project_id
    return result


@server.tool()
async def list_models() -> dict:
    """列出所有可用的 LLM 模型及其配置信息。"""
    return {"models": router.list_models()}


# ── 入口 ────────────────────────────────────────────────

if __name__ == "__main__":
    logger.info("LLM 网关 MCP Server 启动中...")
    # 只打印 Provider 端点与模型名，不打印任何 Key。
    logger.info("  Chat Provider:      %s | model=%s | configured=%s",
                CHAT_BASE_URL or "(未配置)", CHAT_ENDPOINT or "(未配置)", chat_client is not None)
    logger.info("  Embedding Provider: %s | model=%s | configured=%s",
                EMBEDDING_BASE_URL or "(未配置)", EMBEDDING_ENDPOINT or "(未配置)", embedding_client is not None)
    logger.info("  默认模型:           %s", router.default_model)
    server.run(transport="streamable-http")
