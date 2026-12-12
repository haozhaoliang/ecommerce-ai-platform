from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置，从环境变量或 .env 文件加载"""

    # Database
    database_url: str = "postgresql+asyncpg://slice:slice_dev@localhost:5432/ai_slice"

    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # Groq ASR
    groq_api_key: str = ""
    groq_asr_model: str = "whisper-large-v3-turbo"
    groq_asr_chunk_minutes: int = 25

    # Stage 12A：Provider 中立 ASR 配置（OpenAI 兼容 /audio/transcriptions 协议）。
    # 三项留空时回落上方 Groq 默认值，保持既有行为向后兼容；
    # 切换百炼或其他兼容服务只需在系统环境变量覆盖 ASR_API_KEY / ASR_BASE_URL / ASR_MODEL，
    # 密钥不落仓库。ASR_BASE_URL 为完整转录端点 URL。
    asr_api_key: str = ""
    asr_base_url: str = ""
    asr_model: str = ""
    # Stage 12C：ASR 协议选择。留空/groq-compat = OpenAI 兼容 /audio/transcriptions；
    # bailian-native = 百炼原生 multimodal-generation 端点（12B 实测兼容模式无此路由）。
    asr_provider: str = ""

    # 本地文件存储
    storage_dir: str = "./storage"

    # Pipeline
    temp_dir: str = "/tmp/ai-slice"

    # 服务端 FFmpeg 路径（可选，仅历史任务的时长补救需要）
    # 纯前端 FFmpeg 架构下，服务端不再切视频，留空即可
    ffmpeg_bin_dir: str = ""

    # 离线 Mock 开关（Stage 4 新增）：显式置 1 时，ASR/LLM 使用本地确定性离线替身，
    # 仅用于无付费 API 授权时的本地验收；默认关闭，真实 Provider 失败不会静默降级为 Mock。
    offline_mock: bool = False

    # Stage 5：05 素材中心（共享后端）交付代理配置。
    # 服务凭据只保存在后端进程（.env / 环境变量），绝不下发浏览器；
    # 缺失时交付接口返回 503 响亮失败，不静默降级为 Mock 交付。
    asset_center_base_url: str = "http://127.0.0.1:8004"
    asset_center_username: str = ""
    asset_center_password: str = ""

    # Worker 后台协程池大小：同一时刻最多并行处理的任务数
    # 纯前端 FFmpeg 架构下服务端只做 ASR + LLM（纯网络 I/O），无 CPU 抢核
    # 真正瓶颈是 Groq / DeepSeek 的 RPM 限制，可放心调高
    worker_concurrency: int = 10

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
