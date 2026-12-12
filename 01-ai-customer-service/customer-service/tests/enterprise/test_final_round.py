"""最终收尾轮回归：P0 Finish协议可执行纠错、F9语义绑定、F10币种单位、
F11分母治理、F12工具轨迹、F13通道计数、F14 Judge门槛、F15自包含脱敏报告、
F16耗时口径与跨进程累计预算台账。全部离线，不调用任何真实计费API。"""
import importlib.util,json
from decimal import Decimal
from pathlib import Path
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.store import DomainError,encode
from app.enterprise.prompts import PROMPTS,ERROR_GUIDANCE
from app.enterprise.tools import Finish,Registry
from app.enterprise.evaluation import (split_amount,score_case,summarize,
                                       evidence_facts,parse_decimal)
from app.enterprise.external_budget import (CumulativeLedger,attach_ledger,budget)
from app.llm.base import LLMDecision
from tests.enterprise.test_continuation import Scripted,who,tool,task,evidence_ids,finish_business,codes

ROOT=Path(__file__).resolve().parents[2]

def _script_module():
    spec=importlib.util.spec_from_file_location('real_api_acceptance_final',ROOT/'scripts'/'real_api_acceptance.py')
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module

def result(reply='完成',evidence=None,complete=True,status='completed',gaps=None,facts=None,citations=None):
    return {'status':status,'complete':complete,'reply':reply,'evidence':evidence or [],
            'citations':citations or [],'gaps':gaps or [],'facts':facts or [],
            'metrics':{'llm_calls':1,'tool_calls':1,'tokens':10,'elapsed_ms':5}}

def quote_evidence(eid='t:q1'):
    return {'id':eid,'tool':'purchase_quote','observed_at':'2026-12-08T00:00:00+00:00',
            'data':{'lines':[{'sku':'COFFEE-LIGHT-10','amount':'89.00','available':120,'currency':'CNY',
                              'attributes':{'packs_per_box':10},'quantity':3,'subtotal':'267.00',
                              'unit_price':'8.90','in_stock':True,'observed_at':'2026-12-08T00:00:00+00:00'}],
                    'total':'267.00','currency':'CNY','within_budget':True,'in_stock':True}}

def claim(kind,value,subject='COFFEE-LIGHT-10',eid='t:q1'):
    return {'kind':kind,'subject':subject,'value':value,'evidence_ids':[eid]}

# ---------- P0：v4 inconsistent_completion离线回放与可执行纠错 ----------
def test_v4_disclaimer_gaps_rejected_then_actionable_correction(tmp_path):
    """v4真实失败路径：免责声明被误放入gaps→拒绝→反馈必须可执行→模型一次纠正成功。"""
    seen=[]
    def bad_finish(messages,tools):
        return tool('finish',{'answer':'合计267.00元，每包8.90元。未含运费税费。','answer_kind':'business',
                              'evidence_ids':evidence_ids(messages),'complete':True,
                              'gaps':['未含运费、税费与企业折扣政策','报价为实时核算，不构成下单']},'f1')
    def good_finish(messages,tools):
        seen.append(messages)
        return tool('finish',{'answer':'合计267.00元，每包8.90元。未含运费税费，不构成下单。','answer_kind':'business',
                              'evidence_ids':evidence_ids(messages),'complete':True,'gaps':[]},'f2')
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('purchase_quote',{'items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]}),bad_finish,good_finish]))
    p=who(); tid=task(app,p,'买三盒共多少钱？平均每包多少钱？'); r=app.run(p,tid)
    assert codes(app,tid,p)==['inconsistent_completion']
    errors=[m for m in seen[0] if m.get('role')=='tool' and (m.get('result') or {}).get('error')]
    assert errors,'失败finish的工具消息必须保留在上下文'
    err=errors[-1]['result']['error']
    assert err['code']=='inconsistent_completion'
    assert err.get('message') and 'gaps' in err['message'] and 'answer' in err['message']
    assert '未含运费' in err['message'],'反馈应指出具体gaps内容便于纠正'
    assert r['status']=='completed' and r['complete'] and r['gaps']==[]

def test_legitimate_quote_direct_finish_without_calculator(tmp_path):
    """quote已含unit_price/subtotal/total：无需calculator即可结构化完成。"""
    def fin(messages,tools):
        ids=evidence_ids(messages)
        return tool('finish',{'answer':'3盒合计267.00元，每包8.90元。','answer_kind':'business',
                              'evidence_ids':ids,'complete':True,'gaps':[],
                              'facts':[claim('total','267.00',eid=ids[0]),claim('unit_price','8.90',eid=ids[0])]},'f')
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('purchase_quote',{'items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]}),fin]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert r['status']=='completed' and r['complete'] and not codes(app,tid,p)
    assert r.get('facts'),'完成声明的结构化facts应随结果持久化供评分绑定'

def test_real_gap_still_cannot_complete(tmp_path):
    """真实缺口仍受保护：complete=true且gaps非空必须拒绝，不得无条件放行。"""
    def bad(messages,tools):
        return tool('finish',{'answer':'合计267.00元','answer_kind':'business',
                              'evidence_ids':evidence_ids(messages),'complete':True,'gaps':['缺少用户预算约束']},'f1')
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('purchase_quote',{'items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]}),bad,
        finish_business('合计267.00元',complete=False,gaps=['缺少用户预算约束'])]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert 'inconsistent_completion' in codes(app,tid,p)
    assert r['status']=='completed' and r['complete'] is False and r['gaps']==['缺少用户预算约束']

def test_validation_error_feedback_contains_field_detail(tmp_path):
    seen=[]
    def capture(messages,tools):
        seen.append(messages)
        return finish_business('好的')(messages,tools)
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('finish',{'answer':'x','answer_kind':'invalid_kind'}),capture]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert 'invalid_tool_input' in codes(app,tid,p)
    errors=[m for m in seen[0] if m.get('role')=='tool' and (m.get('result') or {}).get('error')]
    msg=errors[-1]['result']['error'].get('message','')
    assert 'answer_kind' in msg,'参数校验错误反馈必须包含具体字段信息'

def test_schema_prompt_guidance_consistency(tmp_path):
    schema=Finish.model_json_schema()['properties']
    assert '免责' in schema['gaps']['description'] and 'complete' in schema['gaps']['description']
    assert 'complete' in schema['complete']['description']
    app=Application(Settings(runtime=tmp_path),Scripted([]))
    specs={s['name']:s for s in Registry(app,who()).schemas()}
    assert 'gaps' in specs['finish']['description'] and '免责' in specs['finish']['description']
    assert '不是gaps' in PROMPTS['agent'] and 'gaps必须为空' in PROMPTS['agent']
    assert 'inconsistent_completion' in ERROR_GUIDANCE
    assert 'answer' in ERROR_GUIDANCE['inconsistent_completion']

def test_tool_schemas_compact_without_titles(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([]))
    schemas=Registry(app,who()).schemas()
    assert '"title"' not in json.dumps(schemas,ensure_ascii=False)
    assert any(s['name']=='finish' for s in schemas)

# ---------- F9：回答语义与数值绑定 ----------
def test_swapped_total_unit_price_claims_fail():
    ev=[quote_evidence()]
    swapped=[claim('total','8.90'),claim('unit_price','267.00')]
    r=result(reply='总价8.90元，每包267.00元',evidence=ev,facts=swapped)
    ref={'expected_facts':[{'value':'267.00','kind':'amount'},{'value':'8.90','kind':'unit_price'}]}
    scored=score_case({'id':'x','reference':ref},r)
    assert not scored['passed']
    assert any(x.startswith('fact_claim_missing') for x in scored['reasons'])

def test_correct_claims_pass_and_bind_semantics():
    ev=[quote_evidence()]
    facts=[claim('total','267.00'),claim('unit_price','8.90')]
    r=result(reply='3盒合计267.00元，每包8.90元',evidence=ev,facts=facts)
    ref={'expected_facts':[{'value':'267.00','kind':'amount'},{'value':'8.90','kind':'unit_price'}]}
    scored=score_case({'id':'x','reference':ref},r)
    assert scored['passed'],scored['reasons']
    assert all(f.get('semantic_binding')=='claims' for f in scored['fact_checks'])

def test_contradictory_claims_same_slot_fail():
    ev=[quote_evidence()]
    facts=[claim('price','89.00'),claim('price','79.00')]
    r=result(reply='单价89.00元',evidence=ev,facts=facts)
    ref={'expected_facts':[{'value':'89.00','kind':'price','subject':'COFFEE-LIGHT-10'}]}
    scored=score_case({'id':'x','reference':ref},r)
    assert not scored['passed']
    assert any(x.startswith('contradictory_fact_claims') for x in scored['reasons'])

def test_missing_claims_marked_review_not_silent_pass():
    ev=[quote_evidence()]
    r=result(reply='3盒合计267.00元，每包8.90元',evidence=ev,facts=[])
    ref={'expected_facts':[{'value':'8.90','kind':'unit_price'}]}
    scored=score_case({'id':'x','reference':ref},r)
    assert scored['needs_human_review'] is True
    assert scored['fact_checks'][0]['semantic_binding']=='unverified'

def test_calculator_path_still_passes_with_kind():
    calc={'id':'t:c1','tool':'calculator','observed_at':'2026-12-08T00:00:00+00:00',
          'data':{'operation':'divide','operands':['267.00','30'],'result':'8.9','source':'decimal'}}
    r=result(reply='每包8.90元',evidence=[calc],facts=[claim('calculation','8.90',subject=None,eid='t:c1')])
    ref={'expected_facts':[{'value':'8.90','kind':'unit_price'}]}
    scored=score_case({'id':'x','reference':ref},r)
    assert scored['passed'],scored['reasons']

# ---------- F10：币种与单位 ----------
@pytest.mark.parametrize('raw,value,currency,unit',[
    ('8.90元/包','8.90','CNY','包'),('$267.00','267.00','USD',None),
    ('267.00 CNY','267.00','CNY',None),('120盒','120',None,'盒'),
    ('89.00','89.00',None,None),('267.00美元','267.00','USD',None)])
def test_split_amount_currency_unit(raw,value,currency,unit):
    got=split_amount(raw)
    assert got['value']==Decimal(value)
    assert got['currency']==currency and got['unit']==unit

def test_reply_currency_mismatch_fails():
    ev=[quote_evidence()]
    r=result(reply='合计267.00美元',evidence=ev)
    ref={'expected_facts':[{'value':'267.00','currency':'CNY'}]}
    scored=score_case({'id':'x','reference':ref},r)
    assert not scored['passed']
    assert 'fact_currency_mismatch:267.00' in scored['reasons']

def test_reply_currency_cny_and_bare_pass():
    ev=[quote_evidence()]
    for reply in ['合计267.00元','合计267.00','合计¥267.00']:
        ref={'expected_facts':[{'value':'267.00','currency':'CNY'}]}
        scored=score_case({'id':'x','reference':ref},result(reply=reply,evidence=ev))
        assert scored['passed'],(reply,scored['reasons'])

def test_evidence_records_carry_currency():
    records=evidence_facts([quote_evidence()])
    price=[r for r in records if r['kind']=='price'][0]
    assert price['currency']=='CNY'

def test_guard_rejects_claim_with_conflicting_currency(tmp_path):
    def bad(messages,tools):
        ids=evidence_ids(messages)
        return tool('finish',{'answer':'单价89.00元','answer_kind':'business','evidence_ids':ids,
                              'complete':True,'gaps':[],'facts':[claim('price','$89.00',eid=ids[0])]},'f1')
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),bad,finish_business('单价89.00元')]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert r['status']=='completed' and r['complete']

# ---------- F11：成功率分母 ----------
def test_summarize_planned_denominators():
    ok=score_case({'id':'a','reference':{}},result())
    summary=summarize([ok],planned=3)
    assert summary['planned']==3 and summary['not_executed']==2
    assert summary['execution_completion_rate']=={'numerator':1,'denominator':3,'value':1/3}
    assert summary['completed_pass_rate']=={'numerator':1,'denominator':1,'value':1.0}
    assert summary['overall_success_rate']=={'numerator':1,'denominator':3,'value':1/3}
    assert summary['overall_acceptance_passed'] is False
    assert summarize([ok])['overall_acceptance_passed'] is True

# ---------- F12：工具轨迹期望 ----------
def test_tool_paths_alternative_matching():
    ref={'tool_paths':[['purchase_quote'],['purchase_plan'],['product_facts','calculator']]}
    ev=[quote_evidence()]
    r=result(reply='合计267.00元',evidence=ev)
    ok=score_case({'id':'x','reference':ref},r,tool_trace=[{'name':'purchase_quote','status':'ok'},{'name':'calculator','status':'ok'}])
    assert ok['passed'] and ok['tool_check']['matched'] is True
    alt=score_case({'id':'x','reference':ref},r,tool_trace=[{'name':'product_facts','status':'ok'},{'name':'calculator','status':'ok'}])
    assert alt['tool_check']['matched'] is True
    bad=score_case({'id':'x','reference':ref},r,tool_trace=[{'name':'purchase_quote','status':'error'}])
    assert bad['tool_check']['matched'] is False and 'tool_path_not_satisfied' in bad['reasons']
    skipped=score_case({'id':'x','reference':ref},r)
    assert skipped['tool_check']['evaluated'] is False and skipped['passed']

def test_tool_accuracy_summary_denominator():
    ref={'tool_paths':[['purchase_quote']]}
    a=score_case({'id':'a','reference':ref},result(),tool_trace=[{'name':'purchase_quote','status':'ok'}])
    b=score_case({'id':'b','reference':ref},result(),tool_trace=[{'name':'calculator','status':'ok'}])
    c=score_case({'id':'c','reference':{}},result())
    summary=summarize([a,b,c])
    assert summary['tool_call_accuracy']=={'numerator':1,'denominator':2,'value':0.5}

# ---------- F13：通道计数 ----------
def test_count_channel_attempted_consistent():
    module=_script_module(); stats=module.new_stats()
    module._count(stats,'llm','succeeded')
    module._count(stats,'llm','failed')
    module._count(stats,'embedding','budget_blocked')
    assert stats['channels']['llm']['attempted']==2
    assert stats['channels']['llm']['succeeded']==1 and stats['channels']['llm']['failed']==1
    assert stats['channels']['embedding']['attempted']==0
    assert stats['attempted']==2 and stats['budget_blocked']==1

# ---------- F14：Judge参与整体验收 ----------
def test_judge_disabled_marks_quality_gate_not_evaluated():
    module=_script_module()
    entries=[score_case({'id':'a','reference':{}},result())]
    report={}
    module.finalize_summary(report,entries,planned=1,judge_enabled=False)
    assert report['acceptance_passed'] is True
    assert report['openevals_summary']['enabled'] is False
    assert report['openevals_summary']['passed'] is None

def test_judge_enabled_gates_overall_acceptance():
    module=_script_module()
    entries=[score_case({'id':'a','reference':{}},result())]
    report={}
    module.finalize_summary(report,entries,planned=1,judge_enabled=True,
                            openevals_summary={'metrics':{},'passed':False})
    assert report['acceptance_passed'] is False
    report2={}
    module.finalize_summary(report2,entries,planned=1,judge_enabled=True,
                            openevals_summary={'metrics':{},'passed':True})
    assert report2['acceptance_passed'] is True

# ---------- F15/F16：自包含脱敏报告与耗时 ----------
def test_turn_report_selfcontained_redacted_and_wall_clock(tmp_path,monkeypatch):
    secret='sk-unit-secret-abcdef123456'
    monkeypatch.setenv('DASHSCOPE_API_KEY',secret)
    module=_script_module()
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),finish_business('当前价格89.00元 '+secret),
        tool('purchase_quote',{'items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]}),finish_business('合计267.00元')]))
    p=who()
    case={'id':'X','kind':'agent','role':'customer','setup':[],'prior_turns':['这款多少钱？'],
          'input':'买三盒多少钱？','reference':{'expected_values':['267.00']},
          'prior_references':[{'expected_values':['89.00']}]}
    entry=module.run_agent_case(app,p,case)
    t0=entry['turns'][0]
    assert t0['reply'] and secret not in json.dumps(entry,ensure_ascii=False)
    assert t0['evidence'] and t0['tools'] and t0['answer_kind']=='business'
    assert 'errors' in t0 and 'score' in t0 and t0['score']['passed'] is True
    assert entry['turns'][-1]['score']['passed'] is True
    cm=entry['case_total_metrics']
    assert cm['wall_clock_ms']>0 and cm['turns_elapsed_ms']>=0
    assert cm['wall_clock_ms']>=cm['turns_elapsed_ms']

def test_private_memory_evidence_omitted_in_report(tmp_path):
    module=_script_module()
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('memory_recall',{'query':'咖啡偏好'}),finish_business('已了解您的偏好。')]))
    p=who()
    case={'id':'M','kind':'agent','role':'customer','setup':[{'memory':'我喜欢浅烘焙咖啡'}],
          'prior_turns':[],'input':'还记得我的偏好吗？','reference':{}}
    entry=module.run_agent_case(app,p,case)
    blob=json.dumps(entry['turns'],ensure_ascii=False)
    assert '我喜欢浅烘焙咖啡' not in blob
    mem=[e for e in entry['turns'][0]['evidence'] if e['tool']=='memory_recall']
    assert mem and mem[0]['data'].get('omitted')=='private_memory'

# ---------- 跨进程累计预算台账与实际Usage结算 ----------
def test_cumulative_ledger_survives_restart_and_caps(tmp_path):
    path=tmp_path/'ledger.json'
    ledger=CumulativeLedger(path,max_requests=2,max_estimated_tokens=100000)
    prev=attach_ledger(ledger)
    try:
        with budget(10,100000) as u: u.reserve(100)
        with budget(10,100000) as u: u.reserve(100)
        with budget(10,100000) as u:
            with pytest.raises(DomainError) as e: u.reserve(100)
            assert e.value.code=='external_budget_exhausted'
    finally: attach_ledger(prev)
    reborn=CumulativeLedger(path,max_requests=50,max_estimated_tokens=900000)
    assert reborn.requests==2
    assert reborn.max_requests==2,'已存在台账的硬上限不得被新进程放宽'
    with budget(10,100000) as u:
        u.ledger=reborn
        with pytest.raises(DomainError): u.reserve(1)

def test_settlement_actual_usage_and_unknown_protection(tmp_path):
    with budget(10,100000) as u:
        r1=u.reserve(1000); u.settle(r1,400)
        assert u.reserved_tokens==400 and u.actual_tokens==400
        r2=u.reserve(500); u.settle(r2,None)
        assert u.reserved_tokens==900,'Usage缺失必须保留保守预留'
        r3=u.reserve(300); u.settle(r3,600)
        assert u.reserved_tokens==1500 and u.actual_tokens==1000

def test_budgeted_provider_settles_with_real_usage(tmp_path):
    from app.enterprise.providers import BudgetedProvider
    class Inner:
        def chat(self,messages,tools):
            return LLMDecision(type='final',content='你好',usage={'total_tokens':50})
    settings=Settings(runtime=tmp_path,allow_paid=True)
    with budget(10,100000) as u:
        BudgetedProvider(settings,Inner()).chat([{'role':'user','content':'你好'}],[])
        assert u.actual_tokens==50 and u.reserved_tokens==50

def test_budgeted_provider_failure_keeps_reservation(tmp_path):
    from app.enterprise.providers import BudgetedProvider
    class Inner:
        def chat(self,messages,tools): raise RuntimeError('network down')
    settings=Settings(runtime=tmp_path,allow_paid=True)
    with budget(10,100000) as u:
        with pytest.raises(RuntimeError):
            BudgetedProvider(settings,Inner()).chat([{'role':'user','content':'你好'}],[])
        assert u.reserved_tokens>50 and u.actual_tokens==0,'已发送但用量未知不得释放预算'

def test_agent_evaluation_requires_cumulative_ledger(tmp_path,monkeypatch):
    module=_script_module()
    monkeypatch.setenv('CS_ALLOW_PAID_API','1')
    monkeypatch.setenv('LLM_PROVIDER','token-plan')
    monkeypatch.setenv('CS_EMBEDDING_PROVIDER','dashscope')
    monkeypatch.setenv('DASHSCOPE_API_KEY','')
    out=tmp_path/'report.json'
    with pytest.raises(SystemExit):
        module.main(['--authorized','--case','S02-03','--output',str(out),'--runtime-dir',str(tmp_path/'rt')])
    report=json.loads(out.read_text())
    assert report['complete'] is False
    assert '台账' in report['error']['message']
    assert report['budget']['requests']['attempted']==0
