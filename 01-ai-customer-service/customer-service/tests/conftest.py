"""离线测试入口固定使用 Mock，避免本机真实 Provider 配置触发网络调用。"""
import os


os.environ["LLM_PROVIDER"] = "mock"
