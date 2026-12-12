"""应用配置与授权开关；每个计费通道独立配置，默认禁止外部模型调用。"""
from dataclasses import dataclass, field
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[2]
from dotenv import load_dotenv
load_dotenv(ROOT/'.env', override=False)

@dataclass
class Settings:
    """以01内部运行目录隔离历史数据库；配置错误在启动时拒绝。"""
    mode: str = field(default_factory=lambda: os.getenv('CS_MODE','standalone'))
    runtime: Path = field(default_factory=lambda: Path(os.getenv('CS_RUNTIME_DIR',str(ROOT/'.runtime'))))
    provider: str = field(default_factory=lambda: os.getenv('LLM_PROVIDER','mock'))
    allow_paid: bool = field(default_factory=lambda: os.getenv('CS_ALLOW_PAID_API')=='1')
    allow_upload: bool = field(default_factory=lambda: os.getenv('CS_ALLOW_LANGSMITH_UPLOAD')=='1')
    demo: bool = field(default_factory=lambda: os.getenv('CS_DEMO_IDENTITIES')=='1')
    business_url: str = field(default_factory=lambda: os.getenv('BUSINESS_API_BASE_URL','http://127.0.0.1:8004'))
    max_llm_calls: int = 12
    max_tool_calls: int = 24
    # 每任务内层Token预算：合法多工具任务（12工具+纠正轮，真实每调用约6-9k）需足够空间；
    # 失控防护由max_llm_calls/纠正上限/已挂载的外层累计台账（硬授权上限）共同保证，不靠压低此值。
    max_tokens: int = 80000
    # Round4：真实模型每调用约7-9s，8+工具调用与纠正轮的合法任务60s不足（个性化推荐/摘要真实超时）；
    # 默认120s，SSE流180s轮询足够覆盖；失控防护仍由LLM/工具/Token预算与纠正上限保证。
    timeout: float = 120
    live_ttl: float = 60
    embedding_provider: str = field(default_factory=lambda: os.getenv('CS_EMBEDDING_PROVIDER','test-hash'))
    embedding_model: str = field(default_factory=lambda: os.getenv('CS_EMBEDDING_MODEL','qwen3.7-text-embedding'))
    rerank_model: str = field(default_factory=lambda: os.getenv('CS_RERANK_MODEL','qwen3.7-text-rerank'))
    embedding_url: str = field(default_factory=lambda: os.getenv('CS_EMBEDDING_URL','https://dashscope.aliyuncs.com/compatible-mode/v1'))
    rerank_url: str = field(default_factory=lambda: os.getenv('CS_RERANK_URL','https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank'))
    def __post_init__(self):
        if self.mode not in {'standalone','integrated'}: raise ValueError('CS_MODE无效')
        if self.provider not in {'mock','token-plan','dashscope_standard','openai_compatible','ark'}: raise ValueError('Provider无效')
        if self.embedding_provider not in {'test-hash','dashscope'}: raise ValueError('Embedding Provider无效')
        if self.mode=='integrated' and self.demo: raise ValueError('Integrated禁止本地测试身份')
        self.runtime.mkdir(parents=True, exist_ok=True)
