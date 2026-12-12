"""Stage 12A 定向测试：LLM 网关 Provider 中立配置（全程离线，0 次模型调用）。

覆盖：Chat/Embedding 双凭据拆分、LLM_* 优先于历史 ARK_*、
未配置时工具响亮失败（fail-closed）而 list_models 仍可用、
DoubaoClient 向后兼容别名。不发起任何网络请求、不打印任何 Key。
"""
import asyncio
import importlib
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared" / "llm_gateway"))

# 预置空值屏蔽本机 .env 中的真实凭据（load_dotenv override=False 不覆盖已有变量），
# 确保测试进程绝不持有/使用真实 Key。
_ENV_KEYS = (
    "ARK_API_KEY", "ARK_BASE_URL", "ARK_CHAT_MODEL", "ARK_EMBEDDING_MODEL",
    "LLM_CHAT_API_KEY", "LLM_CHAT_BASE_URL", "LLM_CHAT_MODEL",
    "LLM_EMBEDDING_API_KEY", "LLM_EMBEDDING_BASE_URL", "LLM_EMBEDDING_MODEL",
)
for _k in _ENV_KEYS:
    os.environ[_k] = ""

import server as gateway  # noqa: E402


def _clear_env():
    for k in _ENV_KEYS:
        os.environ[k] = ""


class GatewayProviderConfigTests(unittest.TestCase):
    def tearDown(self):
        _clear_env()
        importlib.reload(gateway)

    def test_unconfigured_fail_closed(self):
        importlib.reload(gateway)
        self.assertIsNone(gateway.chat_client)
        self.assertIsNone(gateway.embedding_client)
        with self.assertRaises(RuntimeError):
            asyncio.run(gateway.chat_completion(
                messages=[{"role": "user", "content": "hi"}], project_id="t"))
        with self.assertRaises(RuntimeError):
            asyncio.run(gateway.embedding(texts=["x"], project_id="t"))
        # list_models 不依赖 Provider 凭据，未配置时仍可用
        result = asyncio.run(gateway.list_models())
        self.assertIn("models", result)

    def test_split_credentials_precedence(self):
        os.environ.update(
            LLM_CHAT_API_KEY="dummy-chat", LLM_CHAT_BASE_URL="https://tp.example/v1",
            LLM_CHAT_MODEL="chat-m",
            LLM_EMBEDDING_API_KEY="dummy-emb", LLM_EMBEDDING_BASE_URL="https://std.example/v1",
            LLM_EMBEDDING_MODEL="emb-m",
            ARK_API_KEY="dummy-ark", ARK_BASE_URL="https://ark.example/v3",
        )
        importlib.reload(gateway)
        # LLM_* 优先于 ARK_*，且 Chat/Embedding 各自独立客户端
        self.assertEqual(gateway.chat_client.base_url, "https://tp.example/v1")
        self.assertEqual(gateway.embedding_client.base_url, "https://std.example/v1")
        self.assertEqual(gateway.CHAT_ENDPOINT, "chat-m")
        self.assertEqual(gateway.EMBEDDING_ENDPOINT, "emb-m")
        self.assertIsNot(gateway.chat_client, gateway.embedding_client)

    def test_ark_fallback_and_alias(self):
        os.environ.update(
            ARK_API_KEY="dummy-ark", ARK_BASE_URL="https://ark.example/v3",
            ARK_CHAT_MODEL="ep-x", ARK_EMBEDDING_MODEL="emb-x",
        )
        importlib.reload(gateway)
        self.assertEqual(gateway.chat_client.base_url, "https://ark.example/v3")
        self.assertEqual(gateway.embedding_client.base_url, "https://ark.example/v3")
        self.assertEqual(gateway.CHAT_ENDPOINT, "ep-x")
        from doubao import DoubaoClient, OpenAICompatClient
        self.assertIs(DoubaoClient, OpenAICompatClient)


if __name__ == "__main__":
    unittest.main()
