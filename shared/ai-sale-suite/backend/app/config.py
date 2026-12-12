# -*- coding: utf-8 -*-
"""
应用配置
"""
import secrets

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings
from functools import lru_cache
import os


class Settings(BaseSettings):
    """应用设置"""
    
    # Stage 8B fail-closed：平台运行模式必须显式配置数据库（PostgreSQL 经
    # .runtime/runtime.env 注入）。默认为空，缺失时由 get_engine() 显式报错，
    # 禁止静默回落 SQLite；测试/离线模式须显式设置 DATABASE_URL（如 sqlite://）。
    database_url: str = ""
    
    # OpenAI 配置
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    # Stage 13：蒸馏 Chat 模型名可经 OPENAI_MODEL 覆盖，便于指向任意
    # OpenAI 兼容 Provider（如 Token Plan）；默认值保持旧行为。
    openai_model: str = "gpt-4o-mini"

    # 销售考核可独立接入 OpenAI 兼容 Provider（例如 Token Plan）。
    # 与客服、Embedding、Reranker 凭据分离，避免误用其他业务密钥。
    assessment_llm_api_key: str = ""
    assessment_llm_base_url: str = ""
    assessment_llm_model: str = "qwen3.8-flash"
    assessment_llm_timeout_seconds: int = 30
    # Stage 10A：考核出题显式离线模式。True 时仅用已审核发布知识做确定性模板出题，
    # 不调用任何 LLM；默认 False，缺少 Provider 配置时保持原有响亮失败，禁止静默降级。
    quiz_offline_mode: bool = False
    
    # DeepSeek 配置
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    # Stage 13：同上，DEEPSEEK_MODEL 可覆盖蒸馏模型名（密钥仍不落仓库）。
    deepseek_model: str = "deepseek-chat"
    
    # 云端 Embedding API（DashScope / Ark，OpenAI 兼容接口）
    ark_api_key: str = ""
    ark_embedding_model: str = "text-embedding-v3"
    ark_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    # Stage 12A：04 知识提炼/RAG 的 Chat 专用 Provider（OpenAI 兼容，可指向
    # Token Plan 或百炼等任意兼容服务），与旧版 Embedding 的 ark_* 凭据分离。
    # 三项在系统环境变量配置（DATA_LLM_API_KEY/BASE_URL/MODEL），密钥不落仓库；
    # key/base_url 留空时回落 ark_*（向后兼容），模型不再硬编码 qwen-plus。
    data_llm_api_key: str = ""
    data_llm_base_url: str = ""
    data_llm_model: str = "qwen-plus"

    # 电商知识库独立 Embedding 配置；切换真实服务不会静默降级。
    commerce_embedding_provider: str = "local"
    commerce_embedding_api_key: str = ""
    commerce_embedding_base_url: str = ""
    commerce_embedding_model: str = ""
    commerce_embedding_timeout_seconds: int = 30
    
    # 豆包视觉理解模型（火山方舟）
    ark_vision_api_key: str = ""  # 火山方舟独立 API Key（与 DashScope 的 ark_api_key 不同）
    ark_vision_model: str = "ep-20260325211910-2s55z"
    ark_vision_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    
    # 微信数据库路径（默认与 docker-compose 挂载源保持一致）
    wechat_db_path: str = "../Msg/Msg"
    
    # 微信语音文件路径
    voice_file_path: str = "../FileStorage/Voice"
    
    # 火山引擎 OSS (TOS) 配置
    tos_access_key: str = ""
    tos_secret_key: str = ""
    tos_endpoint: str = ""        # e.g. https://tos-cn-beijing.volces.com
    tos_region: str = "cn-beijing"
    tos_bucket: str = ""
    tos_path_prefix: str = ""   # TOS 路径前缀，区分环境（如 dev/ prod/）
    
    # RAG 检索配置
    rag_article_similarity_threshold: float = 0.55   # knowledge_articles 最低相似度
    rag_chunk_similarity_threshold: float = 0.40     # knowledge_chunks 最低相似度
    rag_llm_max_tokens: int = 1500                   # LLM 回答最大 token 数
    rag_context_max_chars: int = 6000                 # 拼给 LLM 的上下文最大字符数
    
    # 知识库构建配置
    chunk_time_window_seconds: int = 300             # 切片时间窗口（秒）
    chunk_min_messages: int = 3                      # 最少消息数
    chunk_max_messages: int = 30                     # 最多消息数
    chunk_min_content_length: int = 80               # chunk 最低字数门槛
    chunk_min_quality_score: float = 0.4             # chunk 最低质量分（0~1）
    
    # JWT 认证配置
    jwt_secret_key: str = Field(
        default_factory=lambda: secrets.token_urlsafe(32),
        validation_alias=AliasChoices("AI_SALE_JWT_SECRET_KEY", "JWT_SECRET_KEY"),
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    
    # 服务配置
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    # 使用项目专用变量名，避免宿主系统常见的 DEBUG 变量类型冲突。
    debug: bool = Field(default=True, validation_alias="AI_SALE_DEBUG")
    app_env: str = "dev"       # dev / prod，区分本地和线上环境
    
    def resolve_chat_llm(self) -> tuple[str, str, str] | None:
        """解析 Chat LLM 凭据：DATA_LLM_* 专用配置优先，缺省回落旧版 ARK_*。

        返回 (api_key, base_url, model)；两处都未配置 key 时返回 None，
        由调用方决定响亮失败或走既有降级分支。密钥只来自进程环境/.env，
        本方法不落盘、不打印任何凭据。
        """
        api_key = self.data_llm_api_key or self.ark_api_key
        base_url = self.data_llm_base_url or self.ark_base_url
        if api_key and base_url:
            return api_key, base_url, self.data_llm_model
        return None

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()
