"""Speech transcription service — OpenAI 兼容云端 ASR（默认 Groq Whisper）。

Stage 12A：Provider/端点/模型/密钥全部可配置。通过系统环境变量
ASR_API_KEY / ASR_BASE_URL / ASR_MODEL 可切换到百炼等任何兼容
/audio/transcriptions（verbose_json + segment 时间戳）的服务；
留空时回落 Groq 默认配置。切片管线强依赖 segment 级 start/end，
Provider 未返回 segments 字段时响亮报错，绝不静默产出空转录。
"""

import logging
import os
import subprocess
from abc import ABC, abstractmethod

import httpx

from app.config import settings
from app.services.ffmpeg_tools import require_command

logger = logging.getLogger(__name__)

def _get_audio_duration(audio_path: str) -> float:
    """Read audio duration in seconds via ffprobe."""
    ffprobe_bin = require_command("ffprobe", "detect audio duration")
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        audio_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed to read audio duration: {result.stderr}")
    return float(result.stdout.strip())


def _split_audio(
    audio_path: str,
    chunk_seconds: int,
    known_duration: float | None = None,
) -> list[tuple[str, float]]:
    """
    Split long audio into multiple chunks.

    Returns:
        [(chunk_path, offset_seconds), ...]
    """
    duration = known_duration if known_duration and known_duration > 0 else _get_audio_duration(audio_path)
    if duration <= chunk_seconds:
        return [(audio_path, 0.0)]

    ffmpeg_bin = require_command(
        "ffmpeg",
        "split audio for cloud ASR",
    )

    base, ext = os.path.splitext(audio_path)
    chunks: list[tuple[str, float]] = []
    start = 0.0

    while start < duration:
        chunk_idx = len(chunks)
        chunk_path = f"{base}_chunk{chunk_idx:03d}{ext}"
        end = min(start + chunk_seconds, duration)

        cmd = [
            ffmpeg_bin,
            "-y",
            "-ss",
            str(start),
            "-to",
            str(end),
            "-i",
            audio_path,
            "-c",
            "copy",
            chunk_path,
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        chunks.append((chunk_path, start))
        logger.info("Audio chunk %s: %.0fs -> %.0fs -> %s", chunk_idx, start, end, chunk_path)
        start = end

    logger.info("Split audio into %s chunks (total %.0fs)", len(chunks), duration)
    return chunks


class BaseTranscriber(ABC):
    """Base transcriber."""

    @abstractmethod
    async def transcribe(
        self,
        audio_path: str,
        audio_duration: float | None = None,
    ) -> list[dict]:
        """Return timestamped transcript segments."""


class GroqASRTranscriber(BaseTranscriber):
    """云端 ASR 转录器（OpenAI 兼容协议，保留历史类名以兼容既有调用与测试）。

    默认走 Groq Whisper；设置 ASR_BASE_URL/ASR_MODEL/ASR_API_KEY 后
    可切换百炼等兼容服务，要求返回 verbose_json 的 segment 级时间戳。
    """

    # 未显式配置 ASR_BASE_URL 时的默认转录端点（Groq）
    TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def __init__(self):
        # ASR_* 优先，留空回落 Groq 默认，保证既有配置零迁移
        self.model = settings.asr_model or settings.groq_asr_model
        self.transcription_url = settings.asr_base_url.strip() or self.TRANSCRIPTION_URL
        logger.info("GroqASRTranscriber initialized: model=%s url=%s", self.model, self.transcription_url)

    def _get_api_key(self) -> str:
        api_key = (settings.asr_api_key or settings.groq_api_key).strip()
        if not api_key:
            raise RuntimeError("未配置 ASR API Key。请在系统环境变量设置 ASR_API_KEY（或 GROQ_API_KEY）。")
        return api_key

    async def _transcribe_single(self, audio_path: str) -> list[dict]:
        api_key = self._get_api_key()

        file_size_mb = os.path.getsize(audio_path) / 1024 / 1024
        logger.info(
            "Groq ASR uploading %.1f MB audio: %s, model=%s",
            file_size_mb,
            os.path.basename(audio_path),
            self.model,
        )

        with open(audio_path, "rb") as file_obj:
            audio_data = file_obj.read()

        data = {
            "model": self.model,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "segment",
        }
        headers = {"Authorization": f"Bearer {api_key}"}

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, read=600.0, write=600.0)
        ) as client:
            response = await client.post(
                self.transcription_url,
                data=data,
                files={"file": (os.path.basename(audio_path), audio_data, "audio/mpeg")},
                headers=headers,
            )

        if response.status_code != 200:
            error_detail = response.text[:500]
            logger.error(
                "Groq ASR HTTP error: status_code=%s, body=%s",
                response.status_code,
                error_detail,
            )
            raise RuntimeError(f"Cloud ASR request failed (HTTP {response.status_code}): {error_detail}")

        payload = response.json()
        # fail-closed：切片管线必须有 segment 级时间戳。Provider 只返回纯文本
        # （无 segments 字段）说明协议不匹配，立即报错而不是静默返回空转录。
        if "segments" not in payload:
            raise RuntimeError(
                "ASR Provider 未返回 segment 级时间戳（响应缺少 segments 字段）。"
                f"当前端点 {self.transcription_url} 模型 {self.model} 与切片管线协议不兼容，"
                "请更换支持 verbose_json segment 时间戳的模型/端点，或显式使用 OFFLINE_MOCK=1。"
            )
        segments = payload.get("segments") or []
        result = []
        for segment in segments:
            text = segment.get("text", "").strip()
            if not text:
                continue
            result.append(
                {
                    "start": float(segment.get("start", 0.0)),
                    "end": float(segment.get("end", 0.0)),
                    "text": text,
                }
            )

        logger.info("Groq ASR chunk transcribed: %s segments", len(result))
        return result

    async def transcribe(
        self,
        audio_path: str,
        audio_duration: float | None = None,
    ) -> list[dict]:
        chunk_minutes = max(1, settings.groq_asr_chunk_minutes)
        chunk_seconds = chunk_minutes * 60
        if audio_duration:
            logger.info("Groq ASR using known audio duration from task metadata: %.1fs", audio_duration)

        chunks = _split_audio(audio_path, chunk_seconds, known_duration=audio_duration)
        logger.info("Audio split into %s chunk(s) for Groq ASR", len(chunks))

        all_segments = []
        for index, (chunk_path, offset) in enumerate(chunks, start=1):
            logger.info("Groq transcribing chunk %s/%s (offset=%.0fs)", index, len(chunks), offset)
            segments = await self._transcribe_single(chunk_path)

            for seg in segments:
                seg["start"] += offset
                seg["end"] += offset

            all_segments.extend(segments)

            if chunk_path != audio_path and os.path.exists(chunk_path):
                os.remove(chunk_path)

        all_segments.sort(key=lambda item: item["start"])
        logger.info("Groq ASR total: %s segments from %s", len(all_segments), audio_path)
        return all_segments


class OfflineMockTranscriber(BaseTranscriber):
    """离线 Mock 转录器（Stage 4 验收专用，非真实 ASR）。

    业务职责：在未授权调用 Groq 等付费 ASR API 时，按音频时长生成确定性的
    原创合成转录段，使 音频→转录→分析→切片计划 流水线可以离线贯通。
    调用链：pipeline.run_video_pipeline → get_transcriber() → 本类.transcribe。
    状态变化：无数据库写入；仅返回内存中的转录段列表。
    异常边界：时长未知且本机无 ffprobe 时抛出 RuntimeError，不做静默兜底。
    仅在 OFFLINE_MOCK=1 显式开启时启用，真实 ASR 失败不会自动降级到这里。
    """

    # 原创合成直播话术（循环使用，不含任何真实课程/客户内容）
    _SCRIPT = [
        "欢迎来到合成测试直播间，这一段是离线验收用的模拟口播内容。",
        "今天给大家演示一款便携保温杯，杯身是磨砂质感，容量五百毫升。",
        "重点来了，这款杯子保温六小时，早上装的热水下午还是温的。",
        "有朋友问价格，今天直播间给到专属优惠，还送一个杯刷。",
        "库存不多，喜欢的朋友抓紧下单，我们倒数五个数上链接。",
        "感谢大家的支持，接下来演示杯盖的密封性，倒置也不漏水。",
    ]

    async def transcribe(
        self,
        audio_path: str,
        audio_duration: float | None = None,
    ) -> list[dict]:
        """按 5 秒一段生成确定性合成转录（时间轴覆盖 0 → 音频时长）。"""
        duration = audio_duration if audio_duration and audio_duration > 0 else _get_audio_duration(audio_path)
        logger.warning(
            "OfflineMockTranscriber 启用（OFFLINE_MOCK=1）：生成合成转录，非真实 ASR。audio=%s duration=%.1fs",
            audio_path, duration,
        )
        segments: list[dict] = []
        step = 5.0
        start = 0.0
        idx = 0
        while start < duration:
            end = min(start + step, duration)
            text = self._SCRIPT[idx % len(self._SCRIPT)]
            if idx == 0:
                text = "【离线Mock转录，非真实ASR】" + text
            segments.append({"start": round(start, 3), "end": round(end, 3), "text": text})
            start = end
            idx += 1
        return segments


class BailianNativeASRTranscriber(GroqASRTranscriber):
    """百炼原生 ASR 转录器（Stage 12C，12B 已实测契约）。

    业务职责：百炼兼容模式不存在 /audio/transcriptions 路由（12B 实测 404），
    本类走原生 multimodal-generation 端点：音频 base64 置于
    input.messages[].content[].input_audio.data，parameters.format 必填；
    响应 output.sentence 的句级 begin_time/end_time（毫秒）映射为切片管线
    必需的 segment 级 start/end（秒），字级时间戳不进入 segments 契约。
    调用链：get_transcriber()（ASR_PROVIDER=bailian-native）→ 本类.transcribe
    （继承父类分块与偏移逻辑）→ _transcribe_single → 百炼原生端点。
    异常边界：响应缺 sentence 或 sentence 缺 text/时间戳时响亮报错（fail-closed），
    绝不静默产出空转录；真实失败不降级 OfflineMock。
    """

    # 12B 实测验证过的百炼原生 ASR 端点
    NATIVE_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    DEFAULT_MODEL = "qwen-audio-3.0-asr-flash"
    _MIME = {"wav": "audio/wav", "mp3": "audio/mpeg", "m4a": "audio/mp4", "flac": "audio/flac", "ogg": "audio/ogg"}

    def __init__(self):
        # ASR_* 优先；留空回落百炼原生默认（与父类 Groq 默认区分）
        self.model = settings.asr_model or self.DEFAULT_MODEL
        self.transcription_url = settings.asr_base_url.strip() or self.NATIVE_URL
        logger.info("BailianNativeASRTranscriber initialized: model=%s url=%s", self.model, self.transcription_url)

    async def _transcribe_single(self, audio_path: str) -> list[dict]:
        import base64
        import wave

        api_key = self._get_api_key()
        ext = os.path.splitext(audio_path)[1].lstrip(".").lower() or "wav"
        with open(audio_path, "rb") as file_obj:
            audio_b64 = base64.b64encode(file_obj.read()).decode("ascii")
        parameters: dict = {"format": ext}
        if ext == "wav":
            with wave.open(audio_path) as wav_obj:
                parameters["sample_rate"] = str(wav_obj.getframerate())
        mime = self._MIME.get(ext, f"audio/{ext}")
        payload = {
            "model": self.model,
            "input": {"messages": [{"role": "user", "content": [
                {"type": "input_audio", "input_audio": {"data": f"data:{mime};base64,{audio_b64}"}}
            ]}]},
            "parameters": parameters,
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=600.0, write=600.0)) as client:
            response = await client.post(
                self.transcription_url,
                json=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )
        if response.status_code != 200:
            raise RuntimeError(f"Bailian native ASR request failed (HTTP {response.status_code}): {response.text[:500]}")
        output = response.json().get("output") or {}
        sentence = output.get("sentence")
        sentences = sentence if isinstance(sentence, list) else ([sentence] if isinstance(sentence, dict) else [])
        if not sentences:
            raise RuntimeError(
                "百炼原生 ASR 响应缺少 output.sentence 句级时间戳，与切片管线协议不兼容；"
                f"端点 {self.transcription_url} 模型 {self.model}，请检查配置或显式使用 OFFLINE_MOCK=1。"
            )
        result = []
        for item in sentences:
            text = (item.get("text") or "").strip()
            if not text:
                continue
            if item.get("begin_time") is None or item.get("end_time") is None:
                raise RuntimeError("百炼原生 ASR sentence 缺少 begin_time/end_time，fail-closed 拒绝无时间戳转录")
            result.append({
                "start": float(item["begin_time"]) / 1000.0,
                "end": float(item["end_time"]) / 1000.0,
                "text": text,
            })
        if not result:
            raise RuntimeError("百炼原生 ASR 返回空句列表，fail-closed 拒绝空转录")
        logger.info("Bailian native ASR chunk transcribed: %s segments", len(result))
        return result


def get_transcriber() -> BaseTranscriber:
    """按配置选择转录器：OFFLINE_MOCK=1 时返回离线 Mock，否则返回云端 ASR。

    云端 ASR 的 Provider/端点/模型由 ASR_*（回落 GROQ_*）环境变量决定；
    真实调用失败不会自动降级到 Mock。
    """
    if settings.offline_mock:
        return OfflineMockTranscriber()
    if settings.asr_provider.strip().lower() == "bailian-native":
        return BailianNativeASRTranscriber()
    return GroqASRTranscriber()
