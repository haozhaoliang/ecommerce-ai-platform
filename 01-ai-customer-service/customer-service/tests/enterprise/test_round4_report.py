"""第四轮P1回归：多轮累计指标、预算阻断与网络失败区分、内外层输出Token预留一致、
SSE流中断最终态、v3脱敏回放样本。全部离线，不调用任何真实计费API。"""
import importlib.util,json
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
from fastapi.testclient import TestClient
from app.enterprise.application import Application
from app.enterprise.api import create_app
from app.enterprise.settings import Settings
from app.enterprise.store import DomainError,encode
from app.enterprise.evaluation import score_case
from app import config
from tests.enterprise.test_continuation import Scripted,who,tool,task,evidence_ids,finish_business

ROOT=Path(__file__).resolve().parents[2]

def _script_module():
    spec=importlib.util.spec_from_file_location('real_api_acceptance_round4',ROOT/'scripts'/'real_api_acceptance.py')
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module

# ---------- 内外层输出Token预留一致 ----------
def test_agent_output_reserve_uses_config(monkeypatch,tmp_path):
    monkeypatch.setattr(config,'LLM_MAX_OUTPUT_TOKENS',256)
    captured={}
    def step(messages,tools):
        captured['messages']=messages; captured['tools']=tools
        from app.llm.base import LLMDecision
        return LLMDecision(type='final',content='你好！')
    app=Application(Settings(runtime=tmp_path),Scripted([step]))
    p=who(); tid=task(app,p,'你好'); result=app.run(p,tid)
    assert result['complete']
    expected=(sum(len(encode(m).encode()) for m in captured['messages'])+len(encode(captured['tools']).encode()))//2+256
    llm_events=[e for e in app.store.events(tid,p.id) if e['type']=='llm']
    assert llm_events[0]['estimated_tokens']==expected
    assert result['metrics']['tokens_estimated']==expected
    assert result['metrics']['tokens_actual']==0

def test_actual_usage_recorded_separately(tmp_path):
    from app.llm.base import LLMDecision
    class Usage:
        def chat(self,messages,tools):
            return LLMDecision(type='final',content='你好！',usage={'total_tokens':77})
    app=Application(Settings(runtime=tmp_path),Usage())
    p=who(); tid=task(app,p,'你好'); result=app.run(p,tid)
    assert result['metrics']['tokens_actual']==77 and result['metrics']['tokens_estimated']==0
    assert result['metrics']['tokens']==77

# ---------- 预算阻断 vs 网络失败 ----------
def test_budget_blocked_not_counted_as_network_failure():
    module=_script_module(); stats=module.new_stats()
    class Blocked:
        def chat(self,messages,tools): raise DomainError('external_budget_exhausted')
    module._wrap_chat(Blocked(),stats)
    with pytest.raises(DomainError): Blocked().chat([],[])  # 原provider仍抛出
    wrapped=Blocked(); module._wrap_chat(wrapped,stats)
    with pytest.raises(DomainError): wrapped.chat([],[])
    assert stats['budget_blocked']==1 and stats['attempted']==0 and stats['failed']==0
    assert stats['channels']['llm']['budget_blocked']==1
    class Broken:
        def chat(self,messages,tools): raise RuntimeError('network down')
    broken=Broken(); module._wrap_chat(broken,stats)
    with pytest.raises(RuntimeError): broken.chat([],[])
    assert stats['attempted']==1 and stats['failed']==1 and stats['budget_blocked']==1
    assert stats['channels']['llm']['failed']==1

# ---------- 多轮逐轮评分与累计 ----------
def test_run_agent_case_prior_incomplete_not_masked(tmp_path):
    module=_script_module()
    app=Application(Settings(runtime=tmp_path),Scripted([
        lambda m,t: tool('finish',{'answer':'信息不足','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['missing_budget']},'p1'),
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),finish_business('当前价格89.00元。')]))
    p=who()
    case={'id':'S02-03','kind':'agent','role':'customer','setup':[],
          'prior_turns':['找到浅烘焙咖啡，每盒有几包？'],'input':'这款现在多少钱？',
          'reference':{'expected_values':['89.00']},'prior_references':[{}]}
    entry=module.run_agent_case(app,p,case)
    assert entry['result']['status']=='completed' and entry['result']['complete']
    assert entry['score']['passed'] is False
    assert any(r.startswith('prior_turn_failed') for r in entry['score']['reasons'])
    assert len(entry['turns'])==2 and entry['turns'][0]['task_id']!=entry['turns'][1]['task_id']
    assert entry['case_total_metrics']['llm_calls']==sum(t['llm_calls'] for t in entry['turns'])
    assert entry['case_total_metrics']['prior_turn_failures']==1
    assert entry['last_turn_metrics']['status']=='completed'
    assert entry['turns'][1]['tool_trace']

def test_run_agent_case_prior_reference_scored(tmp_path):
    module=_script_module()
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),finish_business('每盒10包，单价89.00元。'),
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),finish_business('当前价格89.00元，库存120。')]))
    p=who()
    case={'id':'S02-02','kind':'agent','role':'customer','setup':[],
          'prior_turns':['找到浅烘焙咖啡，每盒有几包？'],'input':'这款现在多少钱？',
          'reference':{'expected_values':['89.00']},
          'prior_references':[{'expected_facts':[{'value':'10','kind':'pack_spec','subject':'COFFEE-LIGHT-10','source_tools':['product_facts','product_search'],'reply_required':False}]}]}
    entry=module.run_agent_case(app,p,case)
    assert entry['score']['passed'] is True,entry['score']['reasons']
    assert entry['prior_turn_scores'][0]['passed'] is True

# ---------- SSE流中断最终态 ----------
def test_sse_timeout_emits_stream_end(monkeypatch,tmp_path):
    import app.enterprise.api as api_module
    monkeypatch.setattr(api_module,'SSE_MAX_POLLS',2)
    application=Application(Settings(runtime=tmp_path,demo=True))
    with TestClient(create_app(application)) as c:
        h={'Authorization':'Bearer '+c.post('/api/auth/login',json={'username':'demo-customer','password':'local-demo-only-2026'}).json()['access_token']}
        sid=c.post('/api/sessions',json={},headers=h).json()['id']
        # 直接构造一个永不结束的任务，验证轮询耗尽后的显式stream_end。
        principal_id=application.store.get(sid,'','session',staff=True)['owner']
        task_row=application.store.create('task',principal_id,{'session':sid,'message':'hi','mode':'hybrid_auto','status':'running','cancel_requested':False,'replay_chain':[]})
        with c.stream('GET','/api/tasks/'+task_row['id']+'/events',headers=h) as response:
            text=''.join(chunk for chunk in response.iter_text())
        assert '"type": "stream_end"' in text and '"reason": "timeout"' in text
        assert '"type": "result"' not in text

def test_sse_result_marked_final(tmp_path):
    application=Application(Settings(runtime=tmp_path,demo=True))
    with TestClient(create_app(application)) as c:
        h={'Authorization':'Bearer '+c.post('/api/auth/login',json={'username':'demo-customer','password':'local-demo-only-2026'}).json()['access_token']}
        sid=c.post('/api/sessions',json={},headers=h).json()['id']
        t=c.post('/api/tasks',json={'session':sid,'message':'你好','mode':'hybrid_auto'},headers=h).json()
        events=c.get('/api/tasks/'+t['id']+'/events',headers=h)
        assert '"final": true' in events.text

# ---------- v3脱敏回放样本 ----------
def test_v3_replay_sample_numeric_equivalence_and_source_gap():
    sample=json.loads((ROOT/'evaluations'/'replay'/'s02-03-v3.json').read_text())
    assert sample['redacted'] is True
    assert sample['owner']=='owner-redacted' and sample['session']=='session-redacted'
    blob=json.dumps(sample,ensure_ascii=False)
    assert '85c926a07f534d5bac17f75e83f59ece' not in blob
    assert 'evaluation-73c800ad6' not in blob
    final=sample['turns'][-1]['result']
    # 1) 数值等价修复：8.9≡8.90，不再产生v3的误判。
    scored=score_case({'id':'S02-03','reference':{'expected_values':['267.00','8.90']}},final)
    assert all(f['in_evidence'] for f in scored['fact_checks'])
    assert not any(r.startswith('fact_missing_in_evidence') for r in scored['reasons'])
    # 2) 可信来源缺口不被虚构：最终Evidence缺少商品来源事实，来源绑定校验仍失败。
    ref={'expected_facts':[{'value':'89.00','kind':'price','subject':'COFFEE-LIGHT-10',
                            'source_tools':['product_facts','purchase_quote','purchase_plan'],'reply_required':False}]}
    sourced=score_case({'id':'S02-03','reference':ref},final)
    assert not sourced['passed']
    assert 'fact_missing_in_evidence:89.00' in sourced['reasons']
    # 3) 样本保留真实工具结构与指标，未注入预期答案。
    assert [e['tool'] for e in final['evidence']]==['calculator','calculator']
    assert final['metrics']['llm_calls']==4 and final['metrics']['tool_calls']==4
    # 任务A的真实工具链为 product_search→product_facts→finish，样本按原始顺序保留。
    assert any(e['tool']=='product_facts' for e in sample['turns'][0]['result']['evidence'])
