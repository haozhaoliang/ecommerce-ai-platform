"""Round5c回归：任务累计Token上限与外部每任务预算同源（max_tokens*2）。

旧上限max_tokens=80000同时承担"累计消耗"与"下一次调用输入+输出预留"预检，
历史输入被重复累计，导致合法任务误杀：真实环境LLM_MAX_OUTPUT_TOKENS=4096时
离线自检7步累计约86k、45天采购规划9+调用累计约80k均failed。
本文件锁定：1)4096输出预留下离线自检完整通过；2)累计上限=max_tokens*2；
3)上限仍然失败关闭（守卫不放松），外层累计硬台账不受影响。
"""
import pytest
from app import config
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.selfcheck import run_selfcheck
from app.enterprise.store import DomainError
from app.llm.base import LLMDecision, ToolCall
from tests.enterprise.test_agent import Scripted, who, task


def test_selfcheck_completes_with_real_output_reservation(tmp_path, monkeypatch):
    """真实环境输出预留4096时，离线自检7步仍应完整通过（复现真实失败模式）。"""
    monkeypatch.setattr(config, 'LLM_MAX_OUTPUT_TOKENS', 4096)
    app = Application(Settings(runtime=tmp_path))
    p = who('dev', 'developer')
    tid = task(app, p, '离线链路自检：按用户给定数量3计算小计')
    result = run_selfcheck(app, p, tid)
    assert result['status'] == 'completed' and result['complete']
    assert '267' in result['reply']


def test_cumulative_cap_equals_external_per_task_budget(tmp_path):
    """累计上限取max_tokens*2：单次9万usage的两调用任务可跑完第2次，第3次前失败关闭。"""
    big = LLMDecision(type='tool_call', tool_calls=[ToolCall('c1', 'product_facts', {'sku': 'COFFEE-LIGHT-10'})], usage={'total_tokens': 90000})
    app = Application(Settings(runtime=tmp_path), Scripted([big, big, big]))
    p = who()
    result = app.run(p, task(app, p))
    assert result['status'] == 'failed'
    assert result['metrics']['llm_calls'] == 2
    assert 'budget_exhausted' in result['gaps'] or 'context_token_budget_exhausted' in result['gaps']


def test_small_budget_still_fails_closed(tmp_path):
    """守卫不放松：极小预算仍在预检处失败关闭，不会无限执行。"""
    app = Application(Settings(runtime=tmp_path, max_tokens=500), Scripted([LLMDecision(type='final', content='你好')]))
    p = who()
    result = app.run(p, task(app, p))
    assert result['status'] == 'failed'
    assert set(result['gaps']) & {'budget_exhausted', 'context_token_budget_exhausted'}
