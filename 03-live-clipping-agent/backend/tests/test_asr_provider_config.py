"""Stage 12A 定向测试：ASR Provider 中立配置与 fail-closed 行为。

覆盖：ASR_* 覆盖优先、留空回落 Groq 默认、缺 Key 响亮报错、
Provider 未返回 segment 时间戳时拒绝静默空转录。全部离线，0 次网络调用。
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services import transcriber


class AsrProviderConfigTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # 备份被测配置，测试后恢复，避免污染其他用例
        self._backup = (
            transcriber.settings.asr_api_key,
            transcriber.settings.asr_base_url,
            transcriber.settings.asr_model,
            transcriber.settings.groq_api_key,
            transcriber.settings.groq_asr_model,
        )

    def tearDown(self):
        (
            transcriber.settings.asr_api_key,
            transcriber.settings.asr_base_url,
            transcriber.settings.asr_model,
            transcriber.settings.groq_api_key,
            transcriber.settings.groq_asr_model,
        ) = self._backup

    def test_asr_env_override_wins(self):
        transcriber.settings.asr_base_url = "https://dashscope.example/compatible-mode/v1/audio/transcriptions"
        transcriber.settings.asr_model = "test-asr-model"
        t = transcriber.GroqASRTranscriber()
        self.assertEqual(t.transcription_url, transcriber.settings.asr_base_url)
        self.assertEqual(t.model, "test-asr-model")

    def test_empty_asr_falls_back_to_groq(self):
        transcriber.settings.asr_base_url = ""
        transcriber.settings.asr_model = ""
        transcriber.settings.groq_asr_model = "whisper-large-v3-turbo"
        t = transcriber.GroqASRTranscriber()
        self.assertEqual(t.transcription_url, transcriber.GroqASRTranscriber.TRANSCRIPTION_URL)
        self.assertEqual(t.model, "whisper-large-v3-turbo")

    def test_missing_key_raises(self):
        transcriber.settings.asr_api_key = ""
        transcriber.settings.groq_api_key = ""
        with self.assertRaises(RuntimeError):
            transcriber.GroqASRTranscriber()._get_api_key()

    async def test_missing_segments_fails_closed(self):
        """Provider 只返回纯文本（无 segments 字段）时必须报错，不得静默空转录。"""
        class FakeResponse:
            status_code = 200

            def json(self):
                return {"text": "只有纯文本，没有段级时间戳"}

        class FakeClient:
            def __init__(self, *args, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def post(self, *args, **kwargs):
                return FakeResponse()

        original_client = transcriber.httpx.AsyncClient
        try:
            transcriber.httpx.AsyncClient = FakeClient
            transcriber.settings.asr_api_key = "test-key"
            with tempfile.TemporaryDirectory() as temp_dir:
                audio_path = Path(temp_dir) / "sample.mp3"
                audio_path.write_bytes(b"fake mp3")
                with self.assertRaises(RuntimeError) as ctx:
                    await transcriber.GroqASRTranscriber()._transcribe_single(str(audio_path))
            self.assertIn("segment", str(ctx.exception))
        finally:
            transcriber.httpx.AsyncClient = original_client


if __name__ == "__main__":
    unittest.main()
