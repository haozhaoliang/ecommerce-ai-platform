# -*- coding: utf-8 -*-
"""02 LLM 调用用量台账（Stage 11 工程化完善）。

业务职责：把每次 LLM 调用的 Provider/模型/Token 统计以 JSON Lines 追加落盘，
供统一门户 /api/budget 只读汇聚；调用链为 LLMService/OfflineLLMService 各业务
方法在拿到 usage 后调用 record_llm_usage()。

状态与边界：
- mode 如实区分 real（真实 Provider）与 offline（显式离线替身，Token 恒为 0，
  不虚构估算值）；台账只记录事实，不做预算拦截（预算守卫仍属各项目自身）。
- 台账写入失败只告警、不中断内容生成业务；不记录任何密钥或提示词正文。
- 默认路径为平台根 .runtime/llm-usage-02.jsonl（gitignored），可用环境变量
  CONTENT_AGENT_USAGE_LEDGER 覆盖（测试用隔离路径）。
"""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

# 平台根目录：本文件位于 02-content-agent/app/services/ 下，parents[3] 才是仓库根
# （parents[2] 是 02-content-agent 子目录；Stage 11 验证时曾因此把台账写错位置）。
_PLATFORM_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_LEDGER = _PLATFORM_ROOT / ".runtime" / "llm-usage-02.jsonl"
_LOCK = threading.Lock()


def ledger_path() -> Path:
    """返回当前生效的台账文件路径（环境变量优先，便于测试隔离）。"""
    override = os.getenv("CONTENT_AGENT_USAGE_LEDGER", "").strip()
    return Path(override) if override else _DEFAULT_LEDGER


def record_llm_usage(operation: str, provider: str, model: str, mode: str,
                     input_tokens: int = 0, output_tokens: int = 0,
                     total_tokens: int = 0) -> None:
    """追加一条调用记录；任何落盘异常只打印告警，不影响业务流程。"""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "operation": operation,
        "provider": provider,
        "model": model,
        "mode": mode,
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "total_tokens": int(total_tokens),
    }
    try:
        path = ledger_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, ensure_ascii=False)
        with _LOCK:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
    except OSError as exc:
        print(f"[usage_ledger] 台账写入失败（不影响业务）: {type(exc).__name__}: {exc}")
