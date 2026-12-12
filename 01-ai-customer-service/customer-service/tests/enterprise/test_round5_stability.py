"""Round5稳定性回归：任务内证据时效窗口、派生quantity溯源、finish错误聚合、citation边界。

真实API复测（Round4）暴露：多工具任务收尾时证据必然超过live_ttl=60s导致
"finish→过期→重查→再过期"死循环；派生包数quantity声明被误拒；memory ID被
当作citation；finish逐个报错耗尽2次纠正机会。本轮修复的确定性边界验证。
"""
from datetime import datetime,timezone,timedelta
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.agent import Agent
from app.enterprise.store import DomainError
from tests.enterprise.test_agent import Scripted,tool,finish_business,who,task,evidence_ids
from tests.enterprise.test_continuation import codes

def incomplete_conversation(gap):
    def step(m,t):
        return tool('finish',{'answer':'无法确认。','answer_kind':'conversation','evidence_ids':[],'citations':[],'complete':False,'gaps':[gap]},'f')
    return step

def last_error(messages):
    errors=[m['result']['error'] for m in messages if m.get('role')=='tool' and isinstance(m.get('result'),dict) and m['result'].get('error')]
    return errors[-1] if errors else None

# ---------- A. 证据时效：入任务严格、任务内窗口放行 ----------
def test_evidence_validity_window_semantics(tmp_path):
    """90s龄证据：默认live_ttl=60拒绝；verify任务内窗口(60+120=180)放行；
    sanitize_inherited入任务过滤仍按live_ttl严格拒绝（不放松继承把关）。"""
    app=Application(Settings(runtime=tmp_path)); p=who(); agent=Agent(app,p,None)
    stamp=(datetime.now(timezone.utc)-timedelta(seconds=90)).isoformat()
    e={'id':'x','tool':'product_facts','observed_at':stamp,'data':{'sku':'COFFEE-LIGHT-10','amount':'89.00','observed_at':stamp}}
    with pytest.raises(DomainError,match='expired_evidence'): agent.check_evidence_validity(e)
    assert agent.check_evidence_validity(e,window=180)==set()
    state={'evidence':[e],'inherited':[],'inherited_blocked':[]}
    agent.verify(state,{'evidence_ids':['x'],'citations':[],'complete':True,'gaps':[]})
    valid,blocked=agent.sanitize_inherited([{**e,'source_session':'s','source_owner':p.id}],{'session':'s','owner':p.id})
    assert not valid and blocked[0]['reason']=='expired_evidence_requery_required'
    agent.close()

def test_evidence_older_than_task_window_still_rejected(tmp_path):
    """超过live_ttl+timeout的证据（如2小时前）在verify仍拒绝——窗口不是无限信任。"""
    app=Application(Settings(runtime=tmp_path)); p=who(); agent=Agent(app,p,None)
    stamp=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
    e={'id':'x','tool':'product_facts','observed_at':stamp,'data':{'sku':'COFFEE-LIGHT-10','amount':'89.00','observed_at':stamp}}
    state={'evidence':[e],'inherited':[],'inherited_blocked':[]}
    with pytest.raises(DomainError,match='expired_evidence'):
        agent.verify(state,{'evidence_ids':['x'],'citations':[],'complete':True,'gaps':[]})
    agent.close()

# ---------- B. 派生quantity经calculator固定点溯源 ----------
def test_derived_quantity_claim_via_calculator(tmp_path):
    """3盒×每盒10包=30包：quantity声明引用calculator证据，subject溯源到输入商品。"""
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'pf'),
        tool('calculator',{'operation':'multiply','values':['3','10']},'m1'),
        lambda m,t: tool('finish',{'answer':'3盒共30包。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'quantity','subject':'COFFEE-LIGHT-10','value':'30','evidence_ids':evidence_ids(m)}]},'fin')]))
    p=who(); tid=task(app,p,'买3盒这款咖啡，一共多少包？'); result=app.run(p,tid)
    assert result['status']=='completed' and result['complete'],result

def test_derived_quantity_subject_must_trace_to_inputs(tmp_path):
    """计算输入来自TEA商品，quantity声明绑定COFFEE主体→拒绝（不得借用他品计算）。"""
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'TEA-PEACH-10'},'pf'),
        tool('calculator',{'operation':'multiply','values':['3','10']},'m1'),
        lambda m,t: tool('finish',{'answer':'3盒共30包。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'quantity','subject':'COFFEE-LIGHT-10','value':'30','evidence_ids':evidence_ids(m)}]},'bad'),
        incomplete_conversation('unsupported_fact_claim')]))
    p=who(); tid=task(app,p,'买3盒这款茶，一共多少包？'); result=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert result['complete'] is False

# ---------- C. finish错误聚合：一次反馈全部问题 ----------
def test_finish_problems_aggregated_single_correction(tmp_path):
    """2条坏声明+1处无支撑金额→单条错误含全部3处问题；纠正1次即完成。"""
    seen=[]
    def bad_finish(m,t):
        return tool('finish',{'answer':'单价89.00元，库存120盒，合计123.00元。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'999.00','evidence_ids':evidence_ids(m)},
                     {'kind':'stock','subject':'COFFEE-LIGHT-10','value':'999','evidence_ids':evidence_ids(m)}]},'bad')
    def capture(m,t):
        seen.append(last_error(m)); return finish_business('单价89.00元，库存120盒。')(m,t)
    app=Application(Settings(runtime=tmp_path),Scripted([tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'pf'),bad_finish,capture]))
    p=who(); tid=task(app,p,'这款咖啡多少钱？库存多少？'); result=app.run(p,tid)
    assert result['status']=='completed' and result['complete'],result
    msg=seen[0]['message']
    assert '共3处问题' in msg and '999.00' in msg and '123.00' in msg, msg
    errs=[e for e in app.store.events(tid,p.id) if e['type']=='tool' and e.get('status')=='error']
    assert len(errs)==1  # 旧行为逐个报错会产生多次finish错误事件

def test_verify_and_guard_problems_merged(tmp_path):
    """verify（非法citation）与guard（坏声明）问题合并为单条错误反馈。"""
    seen=[]
    def bad_finish(m,t):
        return tool('finish',{'answer':'单价89.00元。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':['memory:abc123'],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'999.00','evidence_ids':evidence_ids(m)}]},'bad')
    def capture(m,t):
        seen.append(last_error(m)); return incomplete_conversation('invalid_citation')(m,t)
    app=Application(Settings(runtime=tmp_path),Scripted([tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'pf'),bad_finish,capture]))
    p=who(); tid=task(app,p,'这款咖啡多少钱？'); result=app.run(p,tid)
    assert result['complete'] is False
    err=seen[0]
    assert err['code']=='invalid_citation'
    assert '共2处问题' in err['message'] and 'memory:abc123' in err['message'] and '999.00' in err['message'], err['message']

# ---------- D. citation边界细节 ----------
def test_invalid_citation_detail_lists_illegal_and_legal(tmp_path):
    """memory ID当citation→错误细节列出非法值并指明合法来源与正确放置位置。"""
    seen=[]
    def bad(m,t):
        return tool('finish',{'answer':'根据记忆推荐。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':['memory:abc123'],'complete':True,'gaps':[]},'bad')
    def capture(m,t):
        seen.append(last_error(m)); return incomplete_conversation('invalid_citation')(m,t)
    app=Application(Settings(runtime=tmp_path),Scripted([tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'pf'),bad,capture]))
    p=who(); tid=task(app,p,'推荐一款咖啡'); result=app.run(p,tid)
    assert 'invalid_citation' in codes(app,tid,p)
    err=seen[0]
    assert err['code']=='invalid_citation'
    assert 'memory:abc123' in err['message'] and 'knowledge_search' in err['message'] and 'evidence_ids' in err['message'], err['message']
