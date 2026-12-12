"""最终收尾轮热修复回归（真实烟雾v5失败离线回放）：

1. S02-02：calculator派生单价/计算声明携带SKU subject的合法协议路径（主体溯源）；
2. unsupported_fact_claim逐条可执行纠错反馈（指出失败声明与合法替代路径）；
3. S06-01：operation声明subject错误的具体反馈；
4. S01-01：问候误判business时的conversation纠正指引；
5. S03-01/S04-01：model_api_failed保留异常类别诊断且不泄露底层细节；
6. LLM超时默认值与长上下文真实调用匹配。
7. S03-01 v7：回复中未声明货币金额（备选合计/剩余预算）的完成保护与calculator纠正路径。

全部离线，使用Scripted/合成数据，不调用任何真实计费API。
"""
import importlib,json
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.prompts import ERROR_GUIDANCE,PROMPTS
from app.enterprise.tools import Finish
from tests.enterprise.test_continuation import Scripted,who,tool,task,evidence_ids,finish_business,codes

def eid_map(messages):
    """tool_call_id→evidence_id映射，便于按工具定位证据。"""
    return {m['tool_call_id']:m['result']['evidence_id'] for m in messages
            if m.get('role')=='tool' and isinstance(m.get('result'),dict) and m['result'].get('evidence_id')}

def _facts_steps():
    return [tool('product_search',{'query':'浅烘焙 挂耳咖啡'},'s1'),
            tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'p1')]

def _derived_finish(kind='unit_price',value='8.9',subject='COFFEE-LIGHT-10'):
    def fin(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'当前价格89.00元/盒，库存120盒，每盒10包，折合约8.9元/包。',
            'answer_kind':'business','evidence_ids':list(em.values()),'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[em['p1']]},
                     {'kind':'stock','subject':'COFFEE-LIGHT-10','value':'120','evidence_ids':[em['p1']]},
                     {'kind':'pack_spec','subject':'COFFEE-LIGHT-10','value':'10','evidence_ids':[em['p1']]},
                     {'kind':kind,'subject':subject,'value':value,'evidence_ids':[em['m1']]}]},'f')
    return fin

# ---------- 1. 派生计算声明的SKU主体溯源（S02-02回放） ----------
def test_derived_unit_price_claim_with_subject_passes(tmp_path):
    """S02-02真实失败回放：89.00/10派生单价绑定SKU，输入溯源通过后必须允许完成。"""
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[
        tool('calculator',{'operation':'divide','values':['89.00','10']},'m1'),
        _derived_finish('unit_price')]))
    p=who(); tid=task(app,p,'这款现在多少钱，有货吗？'); r=app.run(p,tid)
    assert codes(app,tid,p)==[]
    assert r['status']=='completed' and r['complete'] and r['gaps']==[]

def test_derived_calculation_claim_with_subject_passes(tmp_path):
    """kind=calculation携带SKU subject同样走主体溯源，不再因计算证据无subject被拒。"""
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[
        tool('calculator',{'operation':'divide','values':['89.00','10']},'m1'),
        _derived_finish('calculation')]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert codes(app,tid,p)==[]
    assert r['status']=='completed' and r['complete']

def test_derived_claim_subject_must_trace_to_operands(tmp_path):
    """安全边界：派生声明subject必须可溯源到计算输入的商品主体，他品subject仍拒绝。"""
    seen=[]
    def capture(messages,tools):
        seen.append(messages)
        return finish_business('当前价格89.00元，库存120盒。')(messages,tools)
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[
        tool('calculator',{'operation':'divide','values':['89.00','10']},'m1'),
        _derived_finish('calculation',subject='COFFEE-DARK-10'),capture]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    errors=[m for m in seen[0] if m.get('role')=='tool' and (m.get('result') or {}).get('error')]
    assert 'COFFEE-DARK-10' in errors[-1]['result']['error']['message'],'反馈应指出失败声明的subject'
    assert r['status']=='completed'

def test_unverified_calculator_input_still_rejected(tmp_path):
    """输入溯源保护不放松：operand无原始证据/用户消息来源时仍判unverified_calculation_input。"""
    def fin(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'计算结果22.25。','answer_kind':'business',
            'evidence_ids':list(em.values()),'complete':True,'gaps':[],
            'facts':[{'kind':'amount','value':'22.25','evidence_ids':[em['m1']]}]},'f1')
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[
        tool('calculator',{'operation':'divide','values':['89.00','4']},'m1'),fin,
        finish_business('信息不足',complete=False,gaps=['缺少计算输入来源'])]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert 'unverified_calculation_input' in codes(app,tid,p)
    assert r['complete'] is False

# ---------- 2. unsupported_fact_claim逐条可执行反馈 ----------
def test_unsupported_fact_claim_feedback_identifies_claim_and_path(tmp_path):
    """S02-02第一次finish回放：unit_price绑定product_facts被拒时，反馈必须指出
    失败声明（kind/value）并给出calculator派生路径，而不是仅抽象协议描述。"""
    seen=[]
    def bad_fin(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'价格89.00元，约8.90元/包。','answer_kind':'business',
            'evidence_ids':[em['p1']],'complete':True,'gaps':[],
            'facts':[{'kind':'unit_price','subject':'COFFEE-LIGHT-10','value':'8.90','evidence_ids':[em['p1']]}]},'f1')
    def capture(messages,tools):
        seen.append(messages)
        return tool('calculator',{'operation':'divide','values':['89.00','10']},'m1')
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[bad_fin,capture,_derived_finish()]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    errors=[m for m in seen[0] if m.get('role')=='tool' and (m.get('result') or {}).get('error')]
    msg=errors[-1]['result']['error']['message']
    assert 'unit_price' in msg and '8.90' in msg,'反馈应定位失败声明'
    assert 'calculator' in msg,'反馈应给出派生计算的合法路径'
    assert r['status']=='completed' and r['complete']

# ---------- 3. operation声明subject错误反馈（S06-01回放） ----------
def test_operation_claim_subject_feedback(tmp_path):
    """S06-01真实失败回放：operation声明携带证据中不存在的subject时，
    反馈应指出subject问题与可省略subject的纠正方式。"""
    seen=[]
    def bad_fin(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'已保存虚拟清单。','answer_kind':'business',
            'evidence_ids':list(em.values()),'complete':True,'gaps':[],
            'facts':[{'kind':'operation','subject':'list_save:fabricated-id','evidence_ids':[em['l1']]}]},'f1')
    def capture(messages,tools):
        seen.append(messages)
        return finish_business('已保存虚拟清单。')(messages,tools)
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('list_save',{'name':'采购清单','items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]},'l1'),
        bad_fin,capture]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    errors=[m for m in seen[0] if m.get('role')=='tool' and (m.get('result') or {}).get('error')]
    msg=errors[-1]['result']['error']['message']
    assert 'subject' in msg and ('省略' in msg or 'list_save:fabricated-id' in msg)
    assert r['status']=='completed' and r['complete']

# ---------- 4. 问候误判与协议指引一致性（S01-01） ----------
def test_guidance_covers_greeting_and_operation_paths():
    assert 'conversation' in ERROR_GUIDANCE['business_answer_requires_evidence']
    assert '问候' in ERROR_GUIDANCE['business_answer_requires_evidence']
    assert 'operation' in ERROR_GUIDANCE['business_evidence_requires_business_finish']
    assert 'calculator' in ERROR_GUIDANCE['unsupported_fact_claim']
    schema=Finish.model_json_schema()['properties']
    assert '能力介绍' in schema['answer_kind']['description']
    assert '派生' in PROMPTS['agent']

# ---------- 5. model_api_failed诊断（S03-01/S04-01） ----------
def test_model_api_failure_records_exception_class_without_leak(tmp_path):
    class Boom:
        def chat(self,messages,tools): raise RuntimeError('secret-detail-should-not-leak')
    app=Application(Settings(runtime=tmp_path),Boom())
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert r['status']=='failed' and r['gaps']==['model_api_failed']
    ev=[e for e in app.store.events(tid,p.id) if e['type']=='error']
    assert ev and ev[-1].get('exception')=='RuntimeError','失败事件应保留异常类别供诊断'
    assert 'secret-detail' not in json.dumps(ev,ensure_ascii=False)
    assert 'secret-detail' not in r['reply']

# ---------- 6. LLM超时默认值 ----------
def test_llm_timeout_default_matches_long_context_calls(monkeypatch):
    """长上下文真实调用（8工具结果）20s默认超时不足；默认提升到60s上限内。"""
    monkeypatch.delenv('LLM_TIMEOUT_SECONDS',raising=False)
    import app.config as config
    try:
        reloaded=importlib.reload(config)
        assert reloaded.LLM_TIMEOUT_SECONDS==60
    finally:
        importlib.reload(config)

# ---------- 7. 内层任务预算与合法多工具任务 ----------
def test_default_task_budget_allows_legitimate_multi_tool_task(tmp_path):
    """S03-01类合法8工具任务：真实Usage结算下9次调用×6000=54k不应被内层预算阻断；
    外层累计台账仍是硬授权上限。失控防护由调用数/纠正上限保证。"""
    from app.llm.base import LLMDecision,ToolCall
    def step(name,args,i):
        return LLMDecision(type='tool_call',tool_calls=[ToolCall(f'c{i}',name,args)],usage={'total_tokens':6000})
    steps=[step('product_search',{'query':'咖啡'},0),step('product_facts',{'sku':'COFFEE-LIGHT-10'},1),
           step('product_search',{'query':'蜜桃冷泡茶'},2),step('product_facts',{'sku':'TEA-PEACH-10'},3),
           step('purchase_plan',{'groups':[{'name':'咖啡','skus':['COFFEE-LIGHT-10'],'minimum_units':30,'units_per_box_field':'packs_per_box'}],'budget':'500'},4),
           step('purchase_quote',{'items':[{'sku':'COFFEE-LIGHT-10','quantity':3},{'sku':'TEA-PEACH-10','quantity':2}]},5),
           step('list_save',{'name':'采购清单','items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]},6),
           step('calculator',{'operation':'multiply','values':['89.00','3']},7)]
    def fin(messages,tools):
        return tool('finish',{'answer':'方案已完成，预算内。','answer_kind':'business',
            'evidence_ids':evidence_ids(messages),'complete':True,'gaps':[]},'f')
    app=Application(Settings(runtime=tmp_path),Scripted(steps+[fin]))
    p=who(); tid=task(app,p,'预算500元采购'); r=app.run(p,tid)
    assert r['status']=='completed' and r['complete']
    assert 'context_token_budget_exhausted' not in [e.get('code') for e in app.store.events(tid,p.id) if e['type']=='error']

# ---------- 8. 输出截断与API故障区分（S03-01 v6根因） ----------
def test_truncated_tool_arguments_report_length_not_api_failure():
    """输出预算截断致工具参数JSON不完整时，Provider必须保留finish_reason=length
    交由Agent按model_output_truncated处理，不伪装成model_api_failed。"""
    from types import SimpleNamespace as NS
    from app.llm.openai_compatible_provider import CompatibleLLMProvider
    p=CompatibleLLMProvider(api_key='test-key',base_url='https://example.invalid',model='m',provider_name='test')
    class FakeCompletions:
        def create(self,**kw):
            return NS(id='r1',usage=None,choices=[NS(finish_reason='length',message=NS(
                content=None,tool_calls=[NS(id='c1',function=NS(name='finish',arguments='{"answer":"被截断'))]))])
    p.client=NS(chat=NS(completions=FakeCompletions()))
    try:
        d=p.chat([{'role':'user','content':'hi'}],[])
        assert d.finish_reason=='length'
    finally:
        p.close()

def test_agent_truncation_failure_code(tmp_path):
    from app.llm.base import LLMDecision,ToolCall
    app=Application(Settings(runtime=tmp_path),Scripted([
        LLMDecision(type='tool_call',tool_calls=[ToolCall('c1','finish',{'answer':'x'})],finish_reason='length')]))
    p=who(); tid=task(app,p); r=app.run(p,tid)
    assert r['status']=='failed' and r['gaps']==['model_output_truncated']

def test_invalid_arguments_non_length_keeps_safe_diagnostic(tmp_path):
    """非截断的参数JSON无效仍是RuntimeError，但诊断应保留受控安全消息。"""
    from app.llm.base import ModelOutputError
    class Boom:
        def chat(self,messages,tools): raise ModelOutputError('模型工具参数JSON无效: JSONDecodeError')
    app=Application(Settings(runtime=tmp_path),Boom())
    p=who(); tid=task(app,p); r=app.run(p,tid)
    ev=[e for e in app.store.events(tid,p.id) if e['type']=='error']
    assert ev and 'ModelOutputError' in ev[-1].get('exception','')
    assert 'JSON无效' in ev[-1].get('exception','')

# ---------- 7. 回复中未声明货币金额的完成保护（S03-01 v7真实失败回放） ----------
def test_reply_unverified_currency_amount_rejected(tmp_path):
    """S03-01 v7回放：备选合计¥267.00出现在回复但无calculator证据支撑，
    即使其他facts已声明也不得complete=true；反馈须指出具体金额与calculator路径。"""
    seen=[]
    def bad_finish(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'当前价格89.00元/盒，3盒合计¥267.00。',
            'answer_kind':'business','evidence_ids':list(em.values()),'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[em['p1']]}]},'f1')
    def capture(messages,tools):
        seen.append(messages)
        return finish_business('信息不足',complete=False,gaps=['缺少合计金额计算证据'])(messages,tools)
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[bad_finish,capture]))
    p=who(); tid=task(app,p,'买3盒，这款多少钱？'); r=app.run(p,tid)
    assert 'unverified_reply_amount' in codes(app,tid,p)
    errors=[m for m in seen[0] if m.get('role')=='tool' and (m.get('result') or {}).get('error')]
    msg=errors[-1]['result']['error']['message']
    assert '267.00' in msg and 'calculator' in msg,'反馈应列出未支撑金额并给出calculator纠正路径'
    assert r['complete'] is False

def test_reply_amounts_backed_by_calculator_pass(tmp_path):
    """纠正路径：267=89×3、233=500-267均经calculator并引用证据后，回复金额全部可信→完成。"""
    def fin(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'当前价格89.00元/盒，3盒合计¥267.00，500元预算剩余¥233.00。',
            'answer_kind':'business','evidence_ids':list(em.values()),'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[em['p1']]},
                     {'kind':'amount','value':'267.00','evidence_ids':[em['m1']]},
                     {'kind':'amount','value':'233.00','evidence_ids':[em['m2']]}]},'f1')
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        tool('calculator',{'operation':'subtract','values':['500','267.00']},'m2'),fin]))
    p=who(); tid=task(app,p,'买3盒，预算500元，这款多少钱？'); r=app.run(p,tid)
    assert codes(app,tid,p)==[]
    assert r['status']=='completed' and r['complete']

def test_reply_amount_backed_but_undeclared_passes(tmp_path):
    """S02-02 v6边界：金额已有calculator证据支撑但未声明fact→允许完成。
    守卫要求证据支撑而非强制声明；评分器仍独立核验期望事实是否在证据中。"""
    def fin(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'当前价格89.00元/盒，库存120盒，每盒10包，折合约8.90元/包。',
            'answer_kind':'business','evidence_ids':list(em.values()),'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[em['p1']]},
                     {'kind':'stock','subject':'COFFEE-LIGHT-10','value':'120','evidence_ids':[em['p1']]},
                     {'kind':'pack_spec','subject':'COFFEE-LIGHT-10','value':'10','evidence_ids':[em['p1']]}]},'f1')
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[
        tool('calculator',{'operation':'divide','values':['89.00','10']},'m1'),fin]))
    p=who(); tid=task(app,p,'这款现在多少钱，有货吗？'); r=app.run(p,tid)
    assert codes(app,tid,p)==[]
    assert r['complete']

def test_user_provided_amount_restatement_passes(tmp_path):
    """用户明确给出的预算金额在回复中复述不需要额外证据（用户给值属可信起点）。"""
    def fin(messages,tools):
        em=eid_map(messages)
        return tool('finish',{'answer':'您的500元预算内，当前价格89.00元/盒。',
            'answer_kind':'business','evidence_ids':list(em.values()),'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[em['p1']]}]},'f1')
    app=Application(Settings(runtime=tmp_path),Scripted(_facts_steps()+[fin]))
    p=who(); tid=task(app,p,'预算500元，这款多少钱？'); r=app.run(p,tid)
    assert codes(app,tid,p)==[]
    assert r['complete']

def test_reply_amount_guidance_and_prompt_consistent():
    """新错误码纳入finish守卫纠正上限，指引与prompt一致且可执行。"""
    from app.enterprise.agent import FINISH_GUARD_CODES
    assert 'unverified_reply_amount' in FINISH_GUARD_CODES
    g=ERROR_GUIDANCE['unverified_reply_amount']
    assert 'calculator' in g and '金额' in g
    assert '回复' in PROMPTS['agent'] and 'calculator' in PROMPTS['agent']
