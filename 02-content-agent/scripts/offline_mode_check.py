# -*- coding: utf-8 -*-
"""02 显式离线模式与用量台账自检（Stage 11，stdlib unittest，零网络零付费）。

运行：02-content-agent/.venv/bin/python 02-content-agent/scripts/offline_mode_check.py
覆盖：显式开关分发、离线四方法契约、台账落盘（隔离临时路径）、真实路径缺密钥
显式报错（不静默降级）、真实路径用量记录接线。不启动服务、不触碰业务数据库。
"""
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import get_llm_service, get_image_service
from app.services.llm_service import LLMService, LLMUsageInfo
from app.services.offline_service import OfflineLLMService, OfflineImageService, OFFLINE_IMAGE_URL
from app.services.usage_ledger import ledger_path


class OfflineModeTests(unittest.TestCase):
    def setUp(self):
        # 台账隔离：每次测试写入独立临时文件，不污染平台 .runtime 台账。
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ledger = Path(self._tmp.name) / "usage.jsonl"
        env = patch.dict(os.environ, {"CONTENT_AGENT_USAGE_LEDGER": str(self.ledger)})
        env.start()
        self.addCleanup(env.stop)

    def _entries(self):
        if not self.ledger.exists():
            return []
        return [json.loads(line) for line in self.ledger.read_text().splitlines()]

    def test_explicit_switch(self):
        with patch.dict(os.environ, {"CONTENT_AGENT_PROVIDER": "offline"}):
            self.assertIsInstance(get_llm_service(), OfflineLLMService)
            self.assertIsInstance(get_image_service(), OfflineImageService)
        # 非显式 offline 一律走真实服务类（未配置时调用会显式报错，不降级）。
        for value in ("token-plan", "unconfigured", "offlin", ""):
            with patch.dict(os.environ, {"CONTENT_AGENT_PROVIDER": value}):
                self.assertIsInstance(get_llm_service(), LLMService)

    def test_offline_contract_and_ledger(self):
        async def flow():
            llm = OfflineLLMService()
            topics, usage = await llm.plan_topics("合成商品")
            self.assertTrue(topics.topics and all(t.title for t in topics.topics))
            self.assertEqual(usage.total_tokens, 0)
            chunks = []
            result = await llm.stream_write_draft_with_usage(
                topic=topics.topics[0].title, on_chunk=chunks.append)
            self.assertIn("离线合成", result.content)
            self.assertEqual("".join(chunks), result.content)
            points, _ = await llm.extract_visual_points(result.content)
            self.assertEqual(len(points), 3)
            images = await OfflineImageService().generate_images(points)
            self.assertEqual(images, [OFFLINE_IMAGE_URL] * 3)
            self.assertEqual(await OfflineImageService().generate_images([]), [])

        asyncio.run(flow())
        entries = self._entries()
        self.assertEqual([e["operation"] for e in entries],
                         ["plan_topics", "stream_write_draft", "extract_visual_points"])
        for entry in entries:
            self.assertEqual(entry["mode"], "offline")
            self.assertEqual(entry["provider"], "offline")
            self.assertEqual(entry["total_tokens"], 0)

    def test_real_path_fail_closed_without_key(self):
        with patch.dict(os.environ, {"LLM_API_KEY": "", "CONTENT_AGENT_PROVIDER": "token-plan"}):
            service = LLMService()
            with self.assertRaises(RuntimeError) as ctx:
                service._create_llm("any-model", 0.7)
            self.assertIn("CONTENT_AGENT_PROVIDER=offline", str(ctx.exception))
        # 缺密钥失败不得产生任何“成功”台账记录。
        self.assertEqual(self._entries(), [])

    def test_real_usage_recording_wiring(self):
        with patch.dict(os.environ, {"CONTENT_AGENT_PROVIDER": "token-plan"}):
            service = LLMService()
            service._record_usage("plan_topics", LLMUsageInfo(
                input_tokens=11, output_tokens=7, total_tokens=18, model="test-model"))
        entries = self._entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["mode"], "real")
        self.assertEqual(entries[0]["total_tokens"], 18)
        self.assertEqual(entries[0]["model"], "test-model")

    def test_ledger_path_override(self):
        self.assertEqual(ledger_path(), self.ledger)


if __name__ == "__main__":
    unittest.main(verbosity=2)
