"""第四轮稳定性回归：报价剩余预算事实、记忆预算溯源、审批恢复同步running、超时终态化。"""
import pytest
from fastapi.testclient import TestClient
from app.enterprise.application import Application
from app.enterprise.api import create_app
from app.enterprise.settings import Settings
from app.enterprise.tools import Registry
from app.llm.base import LLMDecision, ToolCall
from tests.enterprise.test_agent import Scripted, tool, finish_business, who, task, evidence_ids
from app.enterprise.evaluation import evidence_facts


def test_quote_remaining_amount_claim_without_calculator(tmp_path):
    """报价返回的budget/remaining可直接以kind=amount声明（省略subject），无需calculator重算。"""
    def fin(messages, tools):
        ids = evidence_ids(messages)
        return LLMDecision(type='tool_call', tool_calls=[ToolCall('fin', 'finish', {
            'answer': '3盒浅烘焙咖啡共267.00元，预算500元，剩余233.00元，库存充足。',
            'answer_kind': 'business', 'evidence_ids': ids, 'citations': [],
            'complete': True, 'gaps': [],
            'facts': [{'kind': 'total', 'value': '267.00', 'evidence_ids': ids},
                      {'kind': 'amount', 'value': '233.00', 'evidence_ids': ids}]})])
    provider = Scripted([tool('purchase_quote', {'items': [{'sku': 'COFFEE-LIGHT-10', 'quantity': 3}], 'budget': '500'}, 'q1'), fin])
    app = Application(Settings(runtime=tmp_path), provider); p = who()
    result = app.run(p, task(app, p, '3盒咖啡预算500元'))
    assert result['status'] == 'completed' and result['complete']
    facts = {(f['field'], f['kind']) for f in evidence_facts(result['evidence'])}
    assert ('budget', 'amount') in facts and ('remaining', 'amount') in facts


def test_memory_budget_operand_trusted(tmp_path):
    """用户已确认记忆中的预算数值可作为calculator operand；memory_recall证据须被引用。"""
    app = Application(Settings(runtime=tmp_path), Scripted([])); p = who()
    app.memory.put(p.id, '每月咖啡预算300元', category='preference')
    def fin(messages, tools):
        ids = evidence_ids(messages)
        calc = next(m['result']['evidence_id'] for m in messages
                    if m.get('role') == 'tool' and m.get('tool_call_id') == 'c1')
        return LLMDecision(type='tool_call', tool_calls=[ToolCall('fin', 'finish', {
            'answer': '按你确认的每月预算300元，3盒浅烘焙咖啡267.00元，剩余33元。',
            'answer_kind': 'business', 'evidence_ids': ids, 'citations': [],
            'complete': True, 'gaps': [],
            'facts': [{'kind': 'calculation', 'value': '33', 'evidence_ids': [calc]}]})])
    app.provider_override = Scripted([
        tool('memory_recall', {'query': '咖啡预算'}, 'm1'),
        tool('purchase_quote', {'items': [{'sku': 'COFFEE-LIGHT-10', 'quantity': 3}], 'budget': '300'}, 'q1'),
        tool('calculator', {'operation': 'subtract', 'values': ['300', '267.00']}, 'c1'),
        fin])
    result = app.run(p, task(app, p, '按我的预算买3盒浅烘焙咖啡'))
    assert result['status'] == 'completed', result.get('gaps')


def test_knowledge_claim_from_memory_gets_source_guidance(tmp_path):
    """kind=knowledge引用memory_recall被拒时，detail必须指出来源工具不符与合法来源。"""
    def bad_fin(messages, tools):
        ids = evidence_ids(messages)
        return LLMDecision(type='tool_call', tool_calls=[ToolCall('fin', 'finish', {
            'answer': '已了解你的偏好。', 'answer_kind': 'business', 'evidence_ids': ids,
            'citations': [], 'complete': True, 'gaps': [],
            'facts': [{'kind': 'knowledge', 'subject': 'alice', 'evidence_ids': ids}]})])
    captured = {}
    def good_fin(messages, tools):
        captured['messages'] = messages
        return finish_business('已了解您的偏好。')(messages, tools)
    app = Application(Settings(runtime=tmp_path), Scripted([
        tool('memory_recall', {'query': '咖啡偏好'}, 'm1'), bad_fin, good_fin]))
    p = who()
    app.memory.put(p.id, '喜欢浅烘焙咖啡', category='preference')
    result = app.run(p, task(app, p, '我的偏好是什么'))
    assert result['status'] == 'completed'
    errors = [m['result']['error'] for m in captured['messages']
              if m.get('role') == 'tool' and isinstance(m.get('result'), dict) and m['result'].get('error')]
    assert any(e['code'] == 'unsupported_fact_claim' and '来源工具不符' in e['message']
               and 'knowledge_search' in e['message'] for e in errors)


def test_resume_sets_running_before_background(tmp_path, monkeypatch):
    """审批通过后必须同步置running再排后台；后台启动时读到的已是running（修复UI冻结）。"""
    app = Application(Settings(runtime=tmp_path, demo=True), Scripted([tool('memory_save', {'text': '喜欢浅烘焙咖啡'})]))
    real_run = Application.run
    captured = []
    def spy_run(self, p, tid, resume=None):
        if resume is None:
            return real_run(self, p, tid, resume)
        captured.append((tid, resume, self.store.get(tid, p.id, 'task')['data']['status']))
    monkeypatch.setattr(Application, 'run', spy_run)
    with TestClient(create_app(app)) as c:
        login = c.post('/api/auth/login', json={'username': 'demo-customer', 'password': 'local-demo-only-2026'})
        assert login.status_code == 200
        h = {'Authorization': 'Bearer ' + login.json()['access_token']}
        sid = c.post('/api/sessions', json={}, headers=h).json()['id']
        tid = c.post('/api/tasks', json={'session': sid, 'message': '请记住我喜欢浅烘焙'}, headers=h).json()['id']
        assert c.get('/api/tasks/' + tid, headers=h).json()['data']['status'] == 'awaiting_approval'
        response = c.post('/api/tasks/' + tid + '/resume', json={'approved': True}, headers=h)
        assert response.status_code == 200
        # 后台spy不persist：响应后任务仍应为running，证明同步更新先于后台续跑。
        assert c.get('/api/tasks/' + tid, headers=h).json()['data']['status'] == 'running'
        assert captured and captured[0][0] == tid and captured[0][1] == {'approved': True}
        assert captured[0][2] == 'running'


def test_execute_timeout_is_terminal_not_invalid_input(tmp_path, monkeypatch):
    """工具执行中TimeoutError必须终态化为deadline_exhausted，不得误标工具输入错误。"""
    app = Application(Settings(runtime=tmp_path), Scripted([tool('calculator', {'operation': 'add', 'values': ['1', '2']})]))
    real_invoke = Registry.invoke
    def boom(self, name, args, *a, **k):
        if name == 'calculator':
            raise TimeoutError('请求时间预算已耗尽')
        return real_invoke(self, name, args, *a, **k)
    monkeypatch.setattr(Registry, 'invoke', boom)
    p = who()
    result = app.run(p, task(app, p))
    assert result['status'] == 'failed' and result['gaps'] == ['deadline_exhausted']
    assert 'deadline_exhausted' in result['reply']


def test_default_timeout_120(tmp_path):
    assert Settings(runtime=tmp_path).timeout == 120
