#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 12B 真实 Provider 最小探测 runner（每次运行只发起一次付费调用）。

业务职责：在用户授权的小额预算内，沿各模块真实代码路径逐项验证
Token Plan Chat / 百炼 Embedding / Rerank / VLM / ASR 的协议兼容性。
调用链：本脚本 → 各模块既有适配器（07 OpenAICompatClient、04 commerce_embedding/
commerce_reranker/vision_service、03 GroqASRTranscriber）→ Provider。
状态变化：每次调用（含失败）追加一条台账 .runtime/llm-usage-12b.jsonl；
不写任何业务数据库。
异常边界：
- 01 冻结模块不参与探测；
- 次数上限（chat 20 / embedding 5 / rerank 5 / vlm 5 / asr 3）与累计
  Token 上限 20000，超限直接拒跑；
- 所有 SDK 客户端显式 max_retries=0，失败立即退出由人工分析，绝不自动重试；
- 密钥只从进程环境读取，绝不打印；台账不含任何凭据。
"""
import argparse
import asyncio
import importlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / ".runtime" / "llm-usage-12b.jsonl"
CAPS = {"chat": 20, "embedding": 5, "rerank": 5, "vlm": 5, "asr": 3}
TOTAL_TOKEN_CAP = 20000
TP_BASE = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
STD_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def ledger_entries():
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text().splitlines() if line.strip()]


def guard(capability: str):
    """预算护栏：次数/Token 超限拒跑。"""
    entries = ledger_entries()
    used = sum(1 for e in entries if e["capability"] == capability)
    tokens = sum(e.get("total_tokens") or 0 for e in entries)
    if used >= CAPS[capability]:
        sys.exit(f"拒跑：{capability} 已达次数上限 {CAPS[capability]}")
    if tokens >= TOTAL_TOKEN_CAP:
        sys.exit(f"拒跑：累计 Token {tokens} 已达上限 {TOTAL_TOKEN_CAP}")


def record(entry: dict):
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def key(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"缺少系统环境变量 {name}（只检查存在性，不打印值）")
    return value


def probe_chat(args):
    """07 网关真实客户端 → Token Plan Chat，一次短对话。"""
    sys.path.insert(0, str(ROOT / "07-mcp-agent-platform" / "shared" / "llm_gateway"))
    from doubao import OpenAICompatClient
    client = OpenAICompatClient(api_key=key("DASHSCOPE_API_KEY"), base_url=TP_BASE)
    # 护栏：禁用 SDK 默认自动重试并收紧超时（不改业务代码，仅探测进程内生效）
    client.client.max_retries = 0
    client.client.timeout = 30.0
    result = asyncio.run(client.chat_completion(
        model=args.model or "qwen3.8-flash",
        messages=[{"role": "user", "content": "这是平台连通性探测。请只回复两个字：正常"}],
        temperature=0.0, max_tokens=64,
    ))
    usage = result.get("usage", {})
    print("content:", result.get("content", "")[:100])
    print("usage:", usage)
    return {"model": args.model or "qwen3.8-flash", "base_url": TP_BASE,
            "total_tokens": usage.get("total_tokens"), "detail": usage}


def probe_embedding(args):
    """04 电商 Embedding 真实路径 → 百炼标准，验证 1024 维契约。"""
    os.environ.setdefault("COMMERCE_EMBEDDING_PROVIDER", "openai-compatible")
    os.environ.setdefault("COMMERCE_EMBEDDING_MODEL", args.model or "text-embedding-v3")
    os.environ.setdefault("COMMERCE_EMBEDDING_BASE_URL", STD_BASE)
    os.environ.setdefault("COMMERCE_EMBEDDING_TIMEOUT_SECONDS", "20")
    sys.path.insert(0, str(ROOT / "shared" / "ai-sale-suite" / "backend"))
    from app.services.commerce_embedding import embed_text
    text = "合成测试：便携保温杯，容量五百毫升，保温六小时。"
    vector, model_id = embed_text(text)
    print("model_id:", model_id, "dimensions:", len(vector))
    assert len(vector) == 1024, f"维度契约不符：{len(vector)} != 1024"
    return {"model": model_id, "base_url": STD_BASE,
            "total_tokens": None, "detail": {"dimensions": len(vector), "input_chars": len(text)}}


def probe_rerank(args):
    """04 电商 Reranker 真实路径 → 百炼标准 /reranks。"""
    os.environ.setdefault("COMMERCE_RERANK_TIMEOUT_SECONDS", "20")
    sys.path.insert(0, str(ROOT / "shared" / "ai-sale-suite" / "backend"))
    from app.services.commerce_reranker import rerank
    results = rerank("保温杯容量多大", [
        "这款保温杯容量五百毫升。", "今天直播间有专属优惠。", "杯盖密封，倒置不漏水。",
    ], model=args.model or "qwen3.7-text-rerank")
    print("results:", json.dumps(results, ensure_ascii=False)[:300])
    assert isinstance(results, list) and results, "results 为空"
    return {"model": args.model or "qwen3.7-text-rerank", "base_url": STD_BASE,
            "total_tokens": None, "detail": {"n_results": len(results)}}


def probe_vlm(args):
    """04 学员名单提取真实路径 → Qwen-VL（合成图片，含合成姓名/号码）。"""
    sys.path.insert(0, str(ROOT / "shared" / "ai-sale-suite" / "backend"))
    from PIL import Image, ImageDraw, ImageFont
    import io
    img = Image.new("RGB", (420, 120), "white")
    draw = ImageDraw.Draw(img)
    font = None
    for fp in ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Light.ttc"):
        if Path(fp).exists():
            font = ImageFont.truetype(fp, 22)
            break
    lines = ["学员：合成小明", "电话：13800000000"] if font else ["Student: TEST Ming", "Phone: 13800000000"]
    draw.text((16, 16), lines[0], fill="black", font=font)
    draw.text((16, 60), lines[1], fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png = buf.getvalue()

    base_url = args.base_url or TP_BASE
    api_key = key("DASHSCOPE_API_KEY" if base_url == TP_BASE else "DASHSCOPE_STANDARD_API_KEY")
    model = args.model or "qwen3-vl-plus"
    os.environ["ARK_VISION_API_KEY"] = api_key
    os.environ["ARK_VISION_BASE_URL"] = base_url
    os.environ["ARK_VISION_MODEL"] = model
    from app.services import vision_service
    from openai import OpenAI
    # 护栏：预置 max_retries=0 客户端（业务函数使用缓存客户端，不改业务代码）
    vision_service._client = OpenAI(api_key=api_key, base_url=base_url, max_retries=0, timeout=30.0)
    result = vision_service.extract_students_from_image(png, "image/png")
    print("students:", json.dumps(result.get("students", []), ensure_ascii=False)[:300])
    return {"model": model, "base_url": base_url, "total_tokens": None,
            "detail": {"n_students": len(result.get("students", []))}}


def probe_asr(args):
    """03 云端 ASR 真实路径 → 百炼兼容 /audio/transcriptions（≤6 秒合成音频）。"""
    import wave
    audio = Path(args.audio or "/tmp/stage12b_probe.wav")
    if not audio.exists():
        sys.exit(f"缺少合成音频 {audio}（先用 macOS say 生成，见文档）")
    with wave.open(str(audio)) as w:
        duration = w.getnframes() / w.getframerate()
    if duration > 8:
        sys.exit(f"音频 {duration:.1f}s 超过 8 秒护栏")
    os.environ["ASR_API_KEY"] = key("DASHSCOPE_STANDARD_API_KEY")
    os.environ["ASR_BASE_URL"] = args.base_url or f"{STD_BASE}/audio/transcriptions"
    os.environ["ASR_MODEL"] = args.model or "qwen3-asr-flash"
    os.environ.pop("OFFLINE_MOCK", None)
    sys.path.insert(0, str(ROOT / "03-live-clipping-agent" / "backend"))
    from app.services.transcriber import get_transcriber
    transcriber = get_transcriber()
    segments = asyncio.run(transcriber.transcribe(str(audio), audio_duration=duration))
    print("segments:", json.dumps(segments, ensure_ascii=False)[:400])
    return {"model": os.environ["ASR_MODEL"], "base_url": os.environ["ASR_BASE_URL"],
            "total_tokens": None, "detail": {"audio_seconds": round(duration, 2), "n_segments": len(segments)}}


PROBES = {"chat": probe_chat, "embedding": probe_embedding, "rerank": probe_rerank,
          "vlm": probe_vlm, "asr": probe_asr}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capability", required=True, choices=PROBES)
    parser.add_argument("--model", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--audio", default="")
    args = parser.parse_args()
    guard(args.capability)
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "capability": args.capability,
             "stage": "12b", "status": "error"}
    start = time.monotonic()
    try:
        info = PROBES[args.capability](args)
        entry.update(info)
        entry["status"] = "ok"
    except Exception as exc:  # 失败立即记录并退出，绝不自动重试
        entry["error"] = f"{type(exc).__name__}: {exc}"[:600]
        record(entry)
        print("FAILED:", entry["error"], file=sys.stderr)
        sys.exit(1)
    entry["duration_ms"] = int((time.monotonic() - start) * 1000)
    record(entry)
    print("OK — 台账已记录", LEDGER)


if __name__ == "__main__":
    main()
