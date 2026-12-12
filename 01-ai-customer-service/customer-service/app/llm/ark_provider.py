"""保留已配置ARK兼容能力，复用唯一兼容协议实现；无Provider或计费渠道回退。"""
from .openai_compatible_provider import CompatibleLLMProvider
from .. import config

class ArkLLMProvider(CompatibleLLMProvider):
    def __init__(self):
        super().__init__(api_key=config.ARK_API_KEY,base_url=config.ARK_BASE_URL,model=config.ARK_CHAT_MODEL,provider_name='ark')
