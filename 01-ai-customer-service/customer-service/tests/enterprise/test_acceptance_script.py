"""真实API验收脚本离线诊断回归：授权守卫、阶段记录、脱敏、失败统计保存。

所有测试均在离线环境执行：未授权路径不初始化Provider；授权路径通过monkeypatch
的假Provider/Embedding/Reranker验证诊断结构，不发出任何真实网络请求。
"""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "real_api_acceptance.py"


def _load_script_module():
    spec = importlib.util.spec_from_file_location("real_api_acceptance_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _base_env(**overrides):
    env = dict(os.environ)
    env.update({
        "CS_ALLOW_PAID_API": "0",
        "LLM_PROVIDER": "token-plan",
        # 空值显式屏蔽.env中的真实凭据（load_dotenv override=False不覆盖已存在变量）
        "DASHSCOPE_API_KEY": "",
        "DASHSCOPE_STANDARD_API_KEY": "",
        "LLM_API_KEY": "",
        "CS_EMBEDDING_API_KEY": "",
        "CS_RERANK_API_KEY": "",
        "CS_ALLOW_LANGSMITH_UPLOAD": "0",
        "CS_EMBEDDING_PROVIDER": "dashscope",
    })
    env.pop("CS_RUNTIME_DIR", None)
    env.update(overrides)
    return env


def test_unauthorized_exit_saves_stage_report_without_api(tmp_path):
    """未授权时不初始化Provider、不调用API，但仍保存阶段与零请求统计。"""
    out = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--probe", "--output", str(out),
         "--runtime-dir", str(tmp_path / "rt")],
        env=_base_env(), capture_output=True, text=True, timeout=120, cwd=str(ROOT))
    assert proc.returncode != 0
    assert "未调用API" in proc.stdout + proc.stderr
    report = json.loads(out.read_text())
    assert report["complete"] is False
    assert report["stage"] == "settings_validation"
    assert report["error"]["type"] == "authorization_or_validation"
    assert report["probes"] == {"llm": None, "embedding": None, "reranker": None}
    # 第四轮口径：新增budget_blocked与分通道统计；未授权退出时全部为0。
    req = report["budget"]["requests"]
    assert (req["attempted"], req["succeeded"], req["failed"], req["budget_blocked"]) == (0, 0, 0, 0)
    assert set(req["channels"]) == {"llm", "embedding", "reranker", "judge"}
    assert "llm_probe" in report["not_executed_stages"]


def test_provider_init_failure_records_stage_and_redacted_error(tmp_path):
    """Provider初始化失败：记录阶段、异常类型与脱敏原因，探针结果保持null，未发生请求。"""
    out = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--authorized", "--probe", "--output", str(out),
         "--runtime-dir", str(tmp_path / "rt")],
        env=_base_env(CS_ALLOW_PAID_API="1"), capture_output=True, text=True, timeout=120, cwd=str(ROOT))
    assert proc.returncode == 1
    report = json.loads(out.read_text())
    assert report["stage"] == "provider_initialization"
    assert report["error"]["type"] == "RuntimeError"
    assert "DASHSCOPE_API_KEY" in report["error"]["message"]
    assert report["complete"] is False
    assert report["probe"] is None
    assert report["probes"]["llm"] is None
    assert report["budget"]["requests"]["attempted"] == 0
    assert {"llm_probe", "embedding_probe", "reranker_probe", "agent_evaluation"} <= set(report["not_executed_stages"])


def test_budget_exhaustion_preserves_earlier_probe_results(tmp_path, monkeypatch):
    """预算在Reranker阶段耗尽：LLM/Embedding探针结果保留，失败阶段与请求统计正确保存。"""
    module = _load_script_module()
    monkeypatch.setenv("CS_ALLOW_PAID_API", "1")
    monkeypatch.setenv("LLM_PROVIDER", "token-plan")
    monkeypatch.setenv("CS_EMBEDDING_PROVIDER", "dashscope")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "")
    out = tmp_path / "report.json"

    probe_response = NS(model="qwen3.8-flash", choices=[NS(finish_reason="stop")],
                        usage=NS(model_dump=lambda: {"total_tokens": 5}))
    raw = NS(model="qwen3.8-flash",
             client=NS(chat=NS(completions=NS(create=lambda **kwargs: probe_response))))
    fake_provider = NS(provider=raw, close=lambda: None)
    monkeypatch.setattr(module, "make_provider", lambda settings: fake_provider)

    import numpy as np
    from app.enterprise.external_budget import reserve

    class FakeEmbedding:
        def __init__(self, settings): self.settings = settings
        def embed(self, texts):
            reserve(self.settings, texts)
            return np.zeros((len(texts), 1024), dtype="float32")

    class FakeReranker:
        def __init__(self, settings=None): self.settings = settings
        def rank(self, query, texts):
            reserve(self.settings, [query, texts])
            return [(0, 0.9), (1, 0.1)]

    monkeypatch.setattr(module, "RemoteEmbedding", FakeEmbedding)
    monkeypatch.setattr(module, "Reranker", FakeReranker)

    with pytest.raises(SystemExit) as exited:
        module.main(["--authorized", "--probe", "--max-api-calls", "2",
                     "--max-estimated-tokens", "8000", "--output", str(out),
                     "--runtime-dir", str(tmp_path / "rt")])
    assert exited.value.code == 1
    report = json.loads(out.read_text())
    assert report["complete"] is False
    assert report["stage"] == "reranker_probe"
    assert report["error"]["code"] == "external_budget_exhausted"
    # 已成功阶段的结果不被后续失败覆盖
    assert report["probes"]["llm"]["llm_protocol_ok"] is True
    assert report["probe"] == report["probes"]["llm"]
    assert report["probes"]["embedding"]["embedding_observed_dimensions"] == 1024
    assert report["probes"]["reranker"] is None
    # 第四轮口径：Reranker调用被预算守卫拦截，未发出网络请求，
    # 计budget_blocked而非attempted/failed；已成功的2次真实请求保留。
    req = report["budget"]["requests"]
    assert (req["attempted"], req["succeeded"], req["failed"], req["budget_blocked"]) == (2, 2, 0, 1)
    assert req["channels"]["reranker"]["budget_blocked"] == 1
    assert req["channels"]["llm"]["succeeded"] == 1
    assert req["channels"]["embedding"]["succeeded"] == 1
    assert report["budget"]["api_calls_reserved"] == 2
    assert "agent_evaluation" in report["not_executed_stages"]


def test_probe_timeout_argument_is_bounded(tmp_path):
    """探针超时独立可配置且有界；越界值在settings_validation阶段拒绝。"""
    module = _load_script_module()
    out = tmp_path / "report.json"
    with pytest.raises(SystemExit):
        module.main(["--authorized", "--probe", "--probe-timeout", "600",
                     "--output", str(out), "--runtime-dir", str(tmp_path / "rt2")])
    report = json.loads(out.read_text())
    assert report["complete"] is False
    assert "5" in report["error"]["message"] or "超时" in report["error"]["message"]


def test_error_info_redacts_secrets_and_classifies_causes():
    """诊断辅助：脱敏密钥、保留异常链、DomainError给出code与HTTP状态。"""
    from app.enterprise.diagnostics import STAGES, error_info, redact
    import httpx
    from app.enterprise.store import DomainError

    assert STAGES[0] == "settings_validation" and "judge_evaluation" in STAGES
    info = error_info("llm_probe", RuntimeError("failed with key sk-live-SECRET123"), ["sk-live-SECRET123"])
    assert info["stage"] == "llm_probe" and info["type"] == "RuntimeError"
    assert "sk-live-SECRET123" not in json.dumps(info, ensure_ascii=False)
    assert "***" in info["message"]

    inner = httpx.ConnectError("dns failure")
    outer = TimeoutError("wrapped")
    outer.__cause__ = inner
    info2 = error_info("llm_probe", outer, [])
    assert info2["cause_chain"][:2] == ["TimeoutError", "ConnectError"]

    info3 = error_info("agent_evaluation", DomainError("external_budget_exhausted", 429), [])
    assert info3["code"] == "external_budget_exhausted" and info3["http_status"] == 429
    assert redact("Authorization: Bearer abc12345", ["abc12345"]) == "Authorization: Bearer ***"
