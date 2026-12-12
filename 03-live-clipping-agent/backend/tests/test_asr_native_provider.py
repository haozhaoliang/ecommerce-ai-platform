"""Stage 12C 定向测试：百炼原生 ASR 适配（离线，0 网络调用）。

覆盖：ASR_PROVIDER 选择优先级（OFFLINE_MOCK > bailian-native > Groq 兼容）、
原生默认端点/模型、句级毫秒时间戳→segments 秒映射（dict 与 list 两种 sentence）、
请求体 input_audio/parameters.format 契约、缺 sentence/缺时间戳/空句 fail-closed。
"""
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services import transcriber


def _make_wav(path: Path, seconds: float = 0.2, rate: int = 16000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = ""

    def json(self):
        return self._payload


class FakeClient:
    captured = {}
    payload = {"output": {"sentence": {"begin_time": 160, "end_time": 5920, "text": "合成测试", "words": []}}}

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, json=None, headers=None, **kwargs):
        FakeClient.captured = {"url": url, "json": json, "headers": headers}
        return FakeResponse(FakeClient.payload)


class AsrNativeProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._backup = (
            transcriber.settings.asr_api_key,
            transcriber.settings.asr_base_url,
            transcriber.settings.asr_model,
            transcriber.settings.asr_provider,
            transcriber.settings.offline_mock,
        )
        transcriber.settings.asr_api_key = "test-key"
        self._client = transcriber.httpx.AsyncClient
        transcriber.httpx.AsyncClient = FakeClient

    def tearDown(self):
        (
            transcriber.settings.asr_api_key,
            transcriber.settings.asr_base_url,
            transcriber.settings.asr_model,
            transcriber.settings.asr_provider,
            transcriber.settings.offline_mock,
        ) = self._backup
        transcriber.httpx.AsyncClient = self._client

    def test_selection_priority(self):
        transcriber.settings.asr_provider = "bailian-native"
        transcriber.settings.offline_mock = False
        self.assertIsInstance(transcriber.get_transcriber(), transcriber.BailianNativeASRTranscriber)
        transcriber.settings.offline_mock = True
        self.assertIsInstance(transcriber.get_transcriber(), transcriber.OfflineMockTranscriber)
        transcriber.settings.offline_mock = False
        transcriber.settings.asr_provider = ""
        self.assertIsInstance(transcriber.get_transcriber(), transcriber.GroqASRTranscriber)
        self.assertNotIsInstance(transcriber.get_transcriber(), transcriber.BailianNativeASRTranscriber)

    def test_native_defaults(self):
        transcriber.settings.asr_base_url = ""
        transcriber.settings.asr_model = ""
        t = transcriber.BailianNativeASRTranscriber()
        self.assertEqual(t.transcription_url, transcriber.BailianNativeASRTranscriber.NATIVE_URL)
        self.assertEqual(t.model, "qwen-audio-3.0-asr-flash")

    async def test_sentence_dict_ms_to_seconds(self):
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "a.wav"
            _make_wav(audio)
            segments = await transcriber.BailianNativeASRTranscriber()._transcribe_single(str(audio))
        self.assertEqual(segments, [{"start": 0.16, "end": 5.92, "text": "合成测试"}])
        body = FakeClient.captured["json"]
        self.assertEqual(body["parameters"]["format"], "wav")
        self.assertEqual(body["parameters"]["sample_rate"], "16000")
        data = body["input"]["messages"][0]["content"][0]["input_audio"]["data"]
        self.assertTrue(data.startswith("data:audio/wav;base64,"))
        self.assertTrue(FakeClient.captured["url"].endswith("/multimodal-generation/generation"))

    async def test_sentence_list_mapping(self):
        FakeClient.payload = {"output": {"sentence": [
            {"begin_time": 0, "end_time": 1000, "text": "第一句"},
            {"begin_time": 1000, "end_time": 2500, "text": "第二句"},
        ]}}
        try:
            with tempfile.TemporaryDirectory() as td:
                audio = Path(td) / "a.wav"
                _make_wav(audio)
                segments = await transcriber.BailianNativeASRTranscriber()._transcribe_single(str(audio))
            self.assertEqual([s["start"] for s in segments], [0.0, 1.0])
            self.assertEqual([s["end"] for s in segments], [1.0, 2.5])
        finally:
            FakeClient.payload = {"output": {"sentence": {"begin_time": 160, "end_time": 5920, "text": "合成测试", "words": []}}}

    async def test_missing_sentence_fails_closed(self):
        FakeClient.payload = {"output": {"text": "只有纯文本"}}
        try:
            with tempfile.TemporaryDirectory() as td:
                audio = Path(td) / "a.wav"
                _make_wav(audio)
                with self.assertRaises(RuntimeError):
                    await transcriber.BailianNativeASRTranscriber()._transcribe_single(str(audio))
        finally:
            FakeClient.payload = {"output": {"sentence": {"begin_time": 160, "end_time": 5920, "text": "合成测试", "words": []}}}

    async def test_missing_timestamps_fails_closed(self):
        FakeClient.payload = {"output": {"sentence": {"text": "无时间戳"}}}
        try:
            with tempfile.TemporaryDirectory() as td:
                audio = Path(td) / "a.wav"
                _make_wav(audio)
                with self.assertRaises(RuntimeError):
                    await transcriber.BailianNativeASRTranscriber()._transcribe_single(str(audio))
        finally:
            FakeClient.payload = {"output": {"sentence": {"begin_time": 160, "end_time": 5920, "text": "合成测试", "words": []}}}

    async def test_non_200_raises(self):
        class ErrClient(FakeClient):
            async def post(self, url, json=None, headers=None, **kwargs):
                return FakeResponse({"code": "InvalidParameter"}, status_code=400)
        transcriber.httpx.AsyncClient = ErrClient
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "a.wav"
            _make_wav(audio)
            with self.assertRaises(RuntimeError):
                await transcriber.BailianNativeASRTranscriber()._transcribe_single(str(audio))


if __name__ == "__main__":
    unittest.main()
