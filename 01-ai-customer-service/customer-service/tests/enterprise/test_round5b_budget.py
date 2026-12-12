"""Round5b回归：任务级外部调用预算按RAG子调用合法最坏情形校准。

旧公式max_tool+max_llm=36把每个Embedding批次/Rerank子调用各计1次，
multi_query检索（每次knowledge_search最多4个Embedding+1个Rerank）密集时
会误杀合法任务（真实冲突复核曾因此failed）。本文件锁定：
1) run()/run_selfcheck()入口预算公式覆盖合法最坏情形；
2) Usage.reserve逐次计数，校准上限放行132次合法调用、第137次仍失败关闭；
3) 旧公式在同样合法负载下必然失败，证明校准是修正误杀而非放松守卫。
外层累计硬台账（400次/100万Token）不受本公式影响。
"""
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise import external_budget
from app.enterprise.external_budget import Usage
from app.enterprise.store import DomainError
from app.enterprise.selfcheck import run_selfcheck
from app.llm.base import LLMDecision
from tests.enterprise.test_agent import Scripted, who, task


def _spy_budget(monkeypatch):
    """记录每次budget()入口参数，同时委托原实现保持真实语义。"""
    seen = []
    original = external_budget.budget
    def spy(max_calls=24, max_tokens=64000):
        seen.append((max_calls, max_tokens))
        return original(max_calls=max_calls, max_tokens=max_tokens)
    monkeypatch.setattr(external_budget, 'budget', spy)
    return seen


def test_run_budget_calibrated_for_rag_subcalls(tmp_path, monkeypatch):
    seen = _spy_budget(monkeypatch)
    app = Application(Settings(runtime=tmp_path), Scripted([LLMDecision(type='final', content='你好，有什么可以帮您？')]))
    p = who()
    assert app.run(p, task(app, p))['status'] == 'completed'
    assert seen, 'run()必须建立任务级外部预算'
    calls, tokens = seen[0]
    s = app.settings
    assert calls >= s.max_llm_calls + s.max_tool_calls * 5
    assert tokens >= s.max_tokens


def test_selfcheck_budget_same_formula(tmp_path, monkeypatch):
    seen = _spy_budget(monkeypatch)
    app = Application(Settings(runtime=tmp_path), Scripted([]))
    p = who('dev', 'developer')
    tid = task(app, p, '离线链路自检：按用户给定数量3计算小计')
    result = run_selfcheck(app, p, tid)
    assert result['status'] == 'completed'
    assert seen
    calls, tokens = seen[0]
    s = app.settings
    assert calls == s.max_llm_calls + s.max_tool_calls * 5 + 4
    assert tokens == s.max_tokens * 2


def test_worst_case_rag_subcalls_fit_calibrated_budget():
    """合法最坏情形：12次LLM+24次knowledge_search×5子调用=132次外部调用。"""
    s = Settings()
    calibrated = s.max_llm_calls + s.max_tool_calls * 5 + 4
    usage = Usage(calibrated, s.max_tokens * 2)
    for _ in range(s.max_llm_calls):
        usage.reserve(1000)
    for _ in range(s.max_tool_calls):
        for _ in range(5):  # 4个Embedding批次+1次Rerank，每个子调用独立计数
            usage.reserve(200)
    assert usage.calls == s.max_llm_calls + s.max_tool_calls * 5 == 132
    with pytest.raises(DomainError) as e:
        for _ in range(calibrated):
            usage.reserve(200)
    assert e.value.code == 'external_budget_exhausted'


def test_old_formula_would_kill_legitimate_rag_load():
    """旧公式36次在同样合法负载下失败关闭——校准修正误杀，守卫本身不放松。"""
    s = Settings()
    old = Usage(s.max_llm_calls + s.max_tool_calls, s.max_tokens * 2)
    with pytest.raises(DomainError) as e:
        for _ in range(s.max_llm_calls):
            old.reserve(1000)
        for _ in range(s.max_tool_calls):
            for _ in range(5):
                old.reserve(200)
    assert e.value.code == 'external_budget_exhausted'
    assert old.calls == 36
