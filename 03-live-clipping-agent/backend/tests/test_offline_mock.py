"""Stage 4 定向测试：离线 Mock 转录器/分析器的选择逻辑与确定性输出。

验证范围（不触网、不写数据库）：
1. 默认配置下工厂仍返回真实 Provider（Groq / DeepSeek），Mock 不会静默启用。
2. OFFLINE_MOCK 显式开启时工厂返回离线替身。
3. Mock 转录时间轴完整覆盖音频时长且带 Mock 标记。
4. Mock 切片计划满足场景时长约束、互不重叠、带 Mock 标记；空/过短转录返回空。
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))

from app.services import analyzer, transcriber


class OfflineMockSelectionTests(unittest.TestCase):
    """工厂选择逻辑：默认真实 Provider，显式开关才启用 Mock。"""

    def test_default_factories_return_real_providers(self):
        with patch.object(transcriber.settings, 'offline_mock', False):
            self.assertIsInstance(transcriber.get_transcriber(), transcriber.GroqASRTranscriber)
            self.assertIsInstance(analyzer.get_analyzer(), analyzer.ClipAnalyzer)

    def test_enabled_flag_returns_offline_mocks(self):
        with patch.object(transcriber.settings, 'offline_mock', True):
            self.assertIsInstance(transcriber.get_transcriber(), transcriber.OfflineMockTranscriber)
            self.assertIsInstance(analyzer.get_analyzer(), analyzer.OfflineMockClipAnalyzer)


class OfflineMockTranscriberTests(unittest.IsolatedAsyncioTestCase):
    """Mock 转录器：确定性时间轴，不调用任何外部 API。"""

    async def test_segments_cover_duration_with_mock_marker(self):
        t = transcriber.OfflineMockTranscriber()
        segs = await t.transcribe('/nonexistent/synthetic.mp3', audio_duration=60.0)
        self.assertEqual(len(segs), 12)
        self.assertEqual(segs[0]['start'], 0.0)
        self.assertEqual(segs[-1]['end'], 60.0)
        self.assertIn('离线Mock', segs[0]['text'])
        for prev, nxt in zip(segs, segs[1:]):
            self.assertEqual(prev['end'], nxt['start'])

    async def test_deterministic_output(self):
        t = transcriber.OfflineMockTranscriber()
        a = await t.transcribe('/nonexistent/synthetic.mp3', audio_duration=37.5)
        b = await t.transcribe('/nonexistent/synthetic.mp3', audio_duration=37.5)
        self.assertEqual(a, b)
        self.assertEqual(a[-1]['end'], 37.5)


class OfflineMockAnalyzerTests(unittest.IsolatedAsyncioTestCase):
    """Mock 分析器：切片计划满足场景约束且显式标注 Mock。"""

    async def _transcript(self, duration):
        return await transcriber.OfflineMockTranscriber().transcribe('/x.mp3', audio_duration=duration)

    async def test_clips_respect_scene_constraints(self):
        transcript = await self._transcript(60.0)
        clips = await analyzer.OfflineMockClipAnalyzer('livestream').analyze(transcript)
        self.assertGreaterEqual(len(clips), 1)
        for clip in clips:
            self.assertGreaterEqual(clip['duration'], 10.0)
            self.assertLessEqual(clip['duration'], 300.0)
            self.assertIn('离线Mock', clip['summary'])
            self.assertEqual(clip['duration'], clip['end_time'] - clip['start_time'])
        for prev, nxt in zip(clips, clips[1:]):
            self.assertLessEqual(prev['end_time'], nxt['start_time'])

    async def test_empty_and_too_short_transcript(self):
        a = analyzer.OfflineMockClipAnalyzer('livestream')
        self.assertEqual(await a.analyze([]), [])
        self.assertEqual(await a.analyze(await self._transcript(5.0)), [])

    async def test_interview_scene_min_duration(self):
        transcript = await self._transcript(120.0)
        clips = await analyzer.OfflineMockClipAnalyzer('interview').analyze(transcript)
        self.assertGreaterEqual(len(clips), 1)
        for clip in clips:
            self.assertGreaterEqual(clip['duration'], 30.0)


if __name__ == '__main__':
    unittest.main()
