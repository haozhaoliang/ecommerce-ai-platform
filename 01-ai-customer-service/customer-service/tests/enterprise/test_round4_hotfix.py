"""Round 4 Hotfix F1–F8 RED回归：facts不得绕过计算输入溯源、FactClaim绑定顶层Evidence
并携带具体数值、calculator禁止自证/循环证明、继承Evidence注入模型上下文前安全过滤、
原始来源保留与去重、业务完成纠正统一计数。全部离线合成目录+脚本Provider，不调用真实API。

测试setup说明：max_tokens统一提高至100000，因mock Provider无真实usage、
每次调用按全量工具schema保守估计，多步链会先触发token预算而非被测守卫；
本文件不考察token预算边界（另有专项测试）。用户消息不含被测非法operand数字。"""
import json
from datetime import datetime,timezone,timedelta
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.enterprise.store import now
from app.enterprise.rag import DEFAULT_DOCS
from app.llm.base import LLMDecision
from tests.enterprise.test_continuation import Scripted,who,tool,task,evidence_ids,finish_business,codes
from tests.enterprise.test_round4_evidence import turn_a,facts_step

def bad_finish(m,t):
    """非法业务finish：无Evidence却声称完成（触发business_answer_requires_evidence）。"""
    return tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':[],'complete':True,'gaps':[]},'bad')
def incomplete_conversation(gap):
    def step(m,t):
        return tool('finish',{'answer':'无法确认。','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':[gap]},'f')
    return step
def expire_task_evidence(app,tid,p):
    """测试setup：把前序任务已存储证据观测时间改为2小时前，模拟时效流逝。"""
    row=app.store.get(tid,p.id,'task'); data=row['data']
    old=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
    data['evidence']=[{**e,'observed_at':old,'data':{**e['data'],'observed_at':old}} for e in data['evidence']]
    app.store.update(tid,p.id,data,row['version'])

# ---------- F1/F2/F3 事实验证 ----------
def test_facts_do_not_bypass_calculator_input_guard(tmp_path):
    """F1：合法price声明+非法calculator输入（267/7的7无来源）→仍须拒绝。"""
    def finish_with_facts(m,t):
        ids=evidence_ids(m)
        return tool('finish',{'answer':'合计267.00元。','answer_kind':'business','evidence_ids':ids,'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[ids[0]]}]},'f')
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        tool('calculator',{'operation':'divide','values':['267','7']},'m2'),
        finish_with_facts,incomplete_conversation('unverified_calculation_input')]))
    p=who(); tid=task(app,p,'买三盒，帮我再算一个除法。'); result=app.run(p,tid)
    assert 'unverified_calculation_input' in codes(app,tid,p)
    assert result['status']=='completed' and result['complete'] is False

def test_mixed_legal_and_illegal_facts_rejected(tmp_path):
    """F3：合法89.00与非法99.00声明混合→整体拒绝，不因一条合法而放行。"""
    def mixed(m,t):
        ids=evidence_ids(m)
        return tool('finish',{'answer':'当前价格89.00元。','answer_kind':'business','evidence_ids':ids,'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':ids},
                     {'kind':'price','subject':'COFFEE-LIGHT-10','value':'99.00','evidence_ids':ids}]},'f')
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),mixed,incomplete_conversation('unsupported_fact_claim')]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert result['complete'] is False

def test_fact_claim_outside_top_level_evidence_rejected(tmp_path):
    """F2：claim引用未列入顶层evidence_ids的calculator证据→拒绝。"""
    def claim_outside(m,t):
        ids=evidence_ids(m)
        return tool('finish',{'answer':'合计267.00元。','answer_kind':'business','evidence_ids':[ids[0]],'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'calculation','value':'267','evidence_ids':[ids[1]]}]},'f')
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        claim_outside,incomplete_conversation('unsupported_fact_claim')]))
    p=who(); tid=task(app,p,'买三盒多少钱？'); result=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert result['complete'] is False

def test_fact_claim_unknown_id_rejected(tmp_path):
    """F2：claim引用未知ID→拒绝（既有行为回归保护）。"""
    def ghost(m,t):
        ids=evidence_ids(m)
        return tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':ids,'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':['ghost:c1']}]},'f')
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),ghost,incomplete_conversation('unsupported_fact_claim')]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert result['complete'] is False

def test_claim_value_mismatch_rejected(tmp_path):
    """F3：真实价格89.00，声明99.00→拒绝（数值逐字段核对）。"""
    def wrong_value(m,t):
        ids=evidence_ids(m)
        return tool('finish',{'answer':'当前价格99.00元。','answer_kind':'business','evidence_ids':ids,'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'99.00','evidence_ids':ids}]},'f')
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),wrong_value,incomplete_conversation('unsupported_fact_claim')]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert result['complete'] is False

def test_numeric_claim_requires_value(tmp_path):
    """F3：数值类kind缺value→拒绝，不能只证明存在某类工具证据。"""
    def no_value(m,t):
        ids=evidence_ids(m)
        return tool('finish',{'answer':'当前价格89.00元。','answer_kind':'business','evidence_ids':ids,'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','evidence_ids':ids}]},'f')
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),no_value,incomplete_conversation('unsupported_fact_claim')]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert result['complete'] is False

def test_other_product_same_value_not_matched(tmp_path):
    """F3：他品同值不能证明当前商品事实。测试夹具：同会话另一已完成任务持有
    TEA-PEACH-10同价89.00的合成证据（仅本地模拟，非真实目录改价）。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        lambda m,t: tool('finish',{'answer':'这款89.00元。','answer_kind':'business','evidence_ids':[PARITY[0]],'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','value':'89.00','evidence_ids':[PARITY[0]]}]},'bad'),
        incomplete_conversation('unsupported_fact_claim')]))
    PARITY=[]
    p=who(); tid_a,ra=turn_a(app,p)
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    stamp=now()
    parity={'id':'parity-task:c1','tool':'product_facts','observed_at':stamp,
            'data':{'sku':'TEA-PEACH-10','product_id':'tea-peach','amount':'89.00','available':80,'currency':'CNY','attributes':{'packs_per_box':10},'observed_at':stamp}}
    app.store.create('task',p.id,{'session':session,'message':'模拟同价他品','mode':'hybrid_auto','status':'completed','complete':True,'evidence':[parity]},identifier='parity-task')
    PARITY.append('parity-task:c1')
    tid_b=app.new_task(p,session,'这款多少钱？')['id']; result=app.run(p,tid_b)
    assert 'unsupported_fact_claim' in codes(app,tid_b,p)
    assert result['complete'] is False

def test_decimal_equivalence_claim_passes(tmp_path):
    """F3/F4：8.9≡8.90数值等价声明通过；合法多步链89→267、10×3=30、267/30=8.9。"""
    def claim(m,t):
        ids=evidence_ids(m)
        return tool('finish',{'answer':'3盒合计267.00元，共30包，平均每包8.90元。','answer_kind':'business','evidence_ids':ids,'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'calculation','value':'8.90','evidence_ids':[ids[-1]]}]},'f')
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        tool('calculator',{'operation':'multiply','values':['10','3']},'m2'),
        tool('calculator',{'operation':'divide','values':['267','30']},'m3'),claim]))
    p=who(); tid=task(app,p,'买三盒，一共多少钱？平均每包多少钱？'); result=app.run(p,tid)
    assert result['complete'],result['gaps']

def test_omitting_facts_still_guarded(tmp_path):
    """F3要求10：省略facts不能绕过calculator输入保护（既有行为回归）。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        tool('calculator',{'operation':'divide','values':['267','7']},'m2'),
        finish_business('合计267.00元。'),incomplete_conversation('unverified_calculation_input')]))
    p=who(); tid=task(app,p,'买三盒，帮我再算一个除法。'); result=app.run(p,tid)
    assert 'unverified_calculation_input' in codes(app,tid,p)
    assert result['complete'] is False

def test_cross_product_value_cannot_support_subject_bound_claim(tmp_path):
    """F4/F3：他品同价证据喂入calculator，其结果不得支撑绑定当前商品subject的
    amount声明（calculator记录无主体，subject绑定声明必须匹配同主体记录）。
    测试夹具：同会话另一已完成任务持有TEA-PEACH-10同价89.00的合成证据。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        lambda m,t: tool('finish',{'answer':'这款咖啡三盒合计267.00元。','answer_kind':'business','evidence_ids':[PARITY[0]]+evidence_ids(m),'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'amount','subject':'COFFEE-LIGHT-10','value':'267.00','evidence_ids':evidence_ids(m)}]},'bad'),
        incomplete_conversation('unsupported_fact_claim')]))
    PARITY=[]
    p=who(); session=app.store.create('session',p.id,{'title':'咖啡'})['id']
    stamp=now()
    parity={'id':'parity-task:c1','tool':'product_facts','observed_at':stamp,
            'data':{'sku':'TEA-PEACH-10','product_id':'tea-peach','amount':'89.00','available':80,'currency':'CNY','attributes':{'packs_per_box':10},'observed_at':stamp}}
    app.store.create('task',p.id,{'session':session,'message':'模拟同价他品','mode':'hybrid_auto','status':'completed','complete':True,'evidence':[parity]},identifier='parity-task')
    PARITY.append('parity-task:c1')
    tid=app.new_task(p,session,'这款咖啡买三盒多少钱？')['id']; result=app.run(p,tid)
    assert 'unsupported_fact_claim' in codes(app,tid,p)
    assert result['complete'] is False

def test_fact_claim_referencing_expired_inherited_rejected(tmp_path):
    """F2/F5：事实声明引用过期继承证据→按具体失效原因拒绝（verify先于guard）。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        lambda m,t: tool('finish',{'answer':'当前价格89.00元。','answer_kind':'business','evidence_ids':[INHERITED[0]],'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[INHERITED[0]]}]},'bad'),
        incomplete_conversation('expired_evidence_requery_required')]))
    INHERITED=[]
    p=who(); tid_a,ra=turn_a(app,p); INHERITED.append(ra['evidence'][0]['id'])
    expire_task_evidence(app,tid_a,p)
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    tid_b=app.new_task(p,session,'现在多少钱？')['id']; result=app.run(p,tid_b)
    assert 'expired_evidence_requery_required' in codes(app,tid_b,p)
    assert result['complete'] is False

def test_fact_claim_referencing_revoked_inherited_rejected(tmp_path):
    """F2/F5：事实声明引用权限已撤销的继承证据→拒绝，不得经声明路径绕过。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        lambda m,t: tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':[INHERITED[0]],'citations':[],'complete':True,'gaps':[],
            'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':[INHERITED[0]]}]},'bad'),
        incomplete_conversation('evidence_permission_revoked')]))
    INHERITED=[]
    p=who(); tid_a,ra=turn_a(app,p); INHERITED.append(ra['evidence'][0]['id'])
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    restricted=Principal(p.id,'customer',frozenset(PERMISSIONS['customer']-{'catalog.read'}))
    tid_b=app.new_task(restricted,session,'现在多少钱？')['id']; result=app.run(restricted,tid_b)
    assert 'evidence_permission_revoked' in codes(app,tid_b,restricted)
    assert result['complete'] is False

# ---------- F4 计算来源 ----------
def test_calculator_self_proof_rejected(tmp_path):
    """F4：单operand计算结果267证明自身输入267→拒绝（无原始来源）。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        tool('calculator',{'operation':'multiply','values':['267']},'m1'),
        lambda m,t: tool('finish',{'answer':'结果是267。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':True,'gaps':[]},'bad'),
        incomplete_conversation('unverified_calculation_input')]))
    p=who(); tid=task(app,p,'这个计算结果是多少？'); result=app.run(p,tid)
    assert 'unverified_calculation_input' in codes(app,tid,p)
    assert result['complete'] is False

def test_calculator_circular_proof_rejected(tmp_path):
    """F4：C1=267/30→8.9与C2=8.9×30→267互相证明→固定点不收敛，拒绝。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        tool('calculator',{'operation':'divide','values':['267','30']},'c1'),
        tool('calculator',{'operation':'multiply','values':['8.9','30']},'c2'),
        lambda m,t: tool('finish',{'answer':'平均每包8.90元，总额267.00元。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':True,'gaps':[]},'bad'),
        incomplete_conversation('unverified_calculation_input')]))
    p=who(); tid=task(app,p,'预算30元，帮我算算。'); result=app.run(p,tid)
    assert 'unverified_calculation_input' in codes(app,tid,p)
    assert result['complete'] is False

def test_unreferenced_evidence_value_not_trusted(tmp_path):
    """F4：未被finish引用的他品证据数值不能作为可信计算输入。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),facts_step('TEA-PEACH-10'),
        tool('calculator',{'operation':'multiply','values':['49','2']},'m1'),
        lambda m,t: tool('finish',{'answer':'98.00元','answer_kind':'business','evidence_ids':[evidence_ids(m)[0],evidence_ids(m)[2]],'citations':[],'complete':True,'gaps':[]},'bad'),
        incomplete_conversation('unverified_calculation_input')]))
    p=who(); tid=task(app,p,'帮我算一下。'); result=app.run(p,tid)
    assert 'unverified_calculation_input' in codes(app,tid,p)
    assert result['complete'] is False

def test_legitimate_multistep_chain_passes(tmp_path):
    """F4：合法多步依赖（原始事实→中间结果→最终结果）正常通过。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        tool('calculator',{'operation':'multiply','values':['10','3']},'m2'),
        tool('calculator',{'operation':'divide','values':['267','30']},'m3'),
        finish_business('3盒合计267.00元，共30包，平均每包8.90元。')]))
    p=who(); tid=task(app,p,'买三盒，一共多少钱？平均每包多少钱？'); result=app.run(p,tid)
    assert result['complete'],result['gaps']

def test_user_given_pure_math_passes(tmp_path):
    """F4：用户明确给值的纯数学路径不受影响。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        tool('calculator',{'operation':'divide','values':['100','4']},'m1'),
        finish_business('100除以4等于25。')]))
    p=who(); tid=task(app,p,'100除以4等于多少？'); result=app.run(p,tid)
    assert result['complete'],result['gaps']

def test_quote_and_plan_paths_unaffected(tmp_path):
    """F4：purchase_quote/purchase_plan可信结构化路径不受输入守卫影响。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        tool('purchase_quote',{'items':[{'sku':'COFFEE-LIGHT-10','quantity':3}],'budget':'500'},'q1'),
        finish_business('合计267.00元，在预算内。'),
        tool('purchase_plan',{'groups':[{'name':'coffee','skus':['COFFEE-LIGHT-10'],'minimum_units':30,'units_per_box_field':'packs_per_box'}],'budget':'500'},'p1'),
        finish_business('30包共267.00元，方案可行。')]))
    p=who()
    r1=app.run(p,task(app,p,'三盒咖啡多少钱，预算500？')); assert r1['complete'],r1['gaps']
    r2=app.run(p,task(app,p,'需要30包咖啡，预算500可行吗？')); assert r2['complete'],r2['gaps']

# ---------- F5 继承Evidence注入前过滤 ----------
def test_permission_revoked_inherited_filtered_before_provider(tmp_path):
    """F5：权限撤销的继承证据在进入Provider前被过滤，system不含事实值，有失效提示。"""
    seen=[]
    def capture(m,t):
        seen.append(m[0]['content'])
        return incomplete_conversation('evidence_permission_revoked')(m,t)
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),finish_business('单价89.00元。'),capture]))
    p=who(); tid_a,ra=turn_a(app,p)
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    restricted=Principal(p.id,'customer',frozenset(PERMISSIONS['customer']-{'catalog.read'}))
    tid_b=app.new_task(restricted,session,'现在多少钱？')['id']
    rb=app.run(restricted,tid_b)
    assert '89.00' not in seen[0]
    assert 'stale_evidence' in seen[0] and 'evidence_permission_revoked' in seen[0]
    assert rb['complete'] is False
    assert all(e['id']!=ra['evidence'][0]['id'] for e in rb['evidence'])

def test_expired_inherited_filtered_before_provider(tmp_path):
    """F5：过期价格/库存不作为当前事实注入；提示重查后合法路径仍可完成。"""
    seen=[]
    def capture(m,t):
        seen.append(m[0]['content'])
        return facts_step()  # facts_step()本身返回LLMDecision工具调用
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),finish_business('单价89.00元。'),capture,finish_business('重新查询后单价89.00元。')]))
    p=who(); tid_a,ra=turn_a(app,p)
    expire_task_evidence(app,tid_a,p)
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    tid_b=app.new_task(p,session,'现在多少钱？')['id']
    rb=app.run(p,tid_b)
    assert '89.00' not in seen[0]
    assert 'stale_evidence' in seen[0] and 'expired_evidence_requery_required' in seen[0]
    assert rb['complete'],rb['gaps']
    assert all(e['id']!=ra['evidence'][0]['id'] for e in rb['evidence'])

def test_knowledge_version_changed_inherited_filtered(tmp_path):
    """F5：索引版本变更后，继承知识证据不得继续作为可信内容注入。"""
    seen=[]
    def ks(m,t): return tool('knowledge_search',{'query':'挂耳咖啡怎么冲泡'},'k1')
    def finish_k(m,t):
        cit=next(it['citation'] for msg in m if msg.get('role')=='tool' and isinstance(msg.get('result'),dict)
                 for it in (msg['result'].get('data') or {}).get('items',[]) if isinstance(it,dict) and it.get('citation'))
        return tool('finish',{'answer':'用90至94摄氏度热水分段注水冲泡。','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[cit],'complete':True,'gaps':[]},'f')
    def capture(m,t):
        seen.append(m[0]['content'])
        return incomplete_conversation('knowledge_version_changed')(m,t)
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([ks,finish_k,capture]))
    p=who(); tid_a=task(app,p,'挂耳咖啡怎么冲泡？'); ra=app.run(p,tid_a)
    assert ra['complete'],ra['gaps']
    citation=ra['citations'][0]
    app.rag.build(DEFAULT_DOCS)  # 重建产生新快照ID，模拟知识版本变更
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    tid_b=app.new_task(p,session,'再确认一下冲泡水温？')['id']
    rb=app.run(p,tid_b)
    assert citation not in seen[0]
    assert 'stale_evidence' in seen[0] and 'knowledge_version_changed' in seen[0]
    assert rb['complete'] is False

def test_resume_revalidates_inherited_evidence(tmp_path):
    """F5：审批等待期间权限变化，恢复时重新校验继承证据，不永久信任存档状态。"""
    seen=[]
    def capture_memory(m,t):
        seen.append(m[0]['content'])
        return tool('memory_save',{'text':'偏好浅烘焙咖啡'},'ms1')
    def after_resume(m,t):
        seen.append(m[0]['content'])
        return finish_business('已保存你的偏好。')(m,t)
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),finish_business('单价89.00元。'),capture_memory,after_resume]))
    p=who(); tid_a,ra=turn_a(app,p)
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    tid_b=app.new_task(p,session,'记住我的偏好并确认价格')['id']
    assert app.run(p,tid_b)['status']=='awaiting_approval'
    restricted=Principal(p.id,'customer',frozenset(PERMISSIONS['customer']-{'catalog.read'}))
    rb=app.run(restricted,tid_b,{'approved':True})
    assert rb['complete'],rb['gaps']
    assert '89.00' not in seen[1]
    assert 'stale_evidence' in seen[1] and 'evidence_permission_revoked' in seen[1]
    assert all(e['id']!=ra['evidence'][0]['id'] for e in rb['evidence'])

# ---------- F6/F7 原始来源与去重 ----------
def test_abc_inheritance_keeps_original_source_and_dedups(tmp_path):
    """F6/F7：A→B→C连续继承保留原始source_task=A；重复Evidence按原ID去重。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        lambda m,t: tool('finish',{'answer':'合计267.00元。','answer_kind':'business','evidence_ids':[A_ID[0]]+evidence_ids(m),'citations':[],'complete':True,'gaps':[]},'f')]))
    A_ID=[]
    p=who(); tid_a,ra=turn_a(app,p); A_ID.append(ra['evidence'][0]['id'])
    original=ra['evidence'][0]
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    tid_b=app.new_task(p,session,'买三盒多少钱？')['id']
    assert app.run(p,tid_b)['complete']
    tid_c=app.new_task(p,session,'再确认一下')['id']
    entries=app.store.session_evidence(session,p.id,exclude_task=tid_c)
    matched=[e for e in entries if e['id']==A_ID[0]]
    assert len(matched)==1  # 去重：A与B都持有该ID，只保留一条
    assert matched[0]['source_task']==tid_a  # 原始来源不被B覆盖
    assert matched[0]['reused_by_task']==tid_b  # 最近复用任务用独立字段
    assert matched[0]['observed_at']==original['observed_at']
    assert matched[0]['data']==original['data']

def test_conflicting_same_id_evidence_rejected(tmp_path):
    """F7：同ID但内容/来源不一致→双方弃用，不静默择一。测试夹具模拟冲突存档。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),finish_business('单价89.00元。')]))
    p=who(); tid_a,ra=turn_a(app,p)
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    original=ra['evidence'][0]
    conflicting={**original,'data':{**original['data'],'amount':'99.00'}}
    app.store.create('task',p.id,{'session':session,'message':'冲突存档','mode':'hybrid_auto','status':'completed','complete':True,'evidence':[conflicting]},identifier='conflict-task')
    entries=app.store.session_evidence(session,p.id,exclude_task='x')
    assert all(e['id']!=original['id'] for e in entries)

def test_cross_user_isolation_still_enforced(tmp_path):
    """F6/F7：来源治理不破坏跨用户隔离（既有边界回归）。"""
    from app.enterprise.store import DomainError
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),finish_business('89.00元')]))
    alice=who('alice'); tid_a,ra=turn_a(app,alice)
    session=app.store.get(tid_a,alice.id,'task')['data']['session']
    bob=who('bob')
    with pytest.raises(DomainError,match='not_found'):
        app.store.session_evidence(session,bob.id,exclude_task='x')

# ---------- F8 统一纠正计数 ----------
def test_repeated_invalid_finish_bounded(tmp_path):
    """F8：连续3次非法finish→第3次correction_limit_exhausted，complete=False。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        facts_step(),bad_finish,bad_finish,bad_finish]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert result['status']=='failed' and result['complete'] is False
    assert 'correction_limit_exhausted' in result['gaps']
    assert result['metrics']['llm_calls']<=4

def test_alternating_free_text_and_invalid_finish_bounded(tmp_path):
    """F8：自由文本纠正与非法finish交替不能绕过共享上限。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        LLMDecision(type='final',content='价格89.00元。'),bad_finish,LLMDecision(type='final',content='价格89.00元。')]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert result['status']=='failed' and result['complete'] is False
    assert 'correction_limit_exhausted' in result['gaps']

def test_first_legal_finish_not_counted(tmp_path):
    """F8：首次合法finish不计纠正，正常完成。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([facts_step(),finish_business('当前价格89.00元。')]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert result['status']=='completed' and result['complete']
    assert 'correction_limit_exhausted' not in codes(app,tid,p)

def test_approval_rejection_not_counted_as_correction(tmp_path):
    """F8：审批拒绝是正常流程，不计纠正失败。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        tool('memory_save',{'text':'偏好浅烘焙'},'ms1'),incomplete_conversation('approval_rejected')]))
    p=who(); tid=task(app,p,'记住我的偏好')
    assert app.run(p,tid)['status']=='awaiting_approval'
    result=app.run(p,tid,{'approved':False})
    assert result['status']=='completed' and result['complete'] is False
    assert 'correction_limit_exhausted' not in result['gaps']
    assert len(app.store.list('memory',p.id))==0

def test_normal_tool_error_not_counted_as_correction(tmp_path):
    """F8：普通业务工具错误不计纠正，后续合法完成不受影响。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        tool('product_facts',{'sku':'NO-SUCH-SKU'}),facts_step(),finish_business('当前价格89.00元。')]))
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert 'sku_not_found' in codes(app,tid,p)
    assert result['status']=='completed' and result['complete']

def test_correction_count_survives_resume(tmp_path):
    """F8：interrupt前1次非法finish，批准恢复后2次非法→超限失败，计数跨恢复保持。"""
    app=Application(Settings(runtime=tmp_path,max_tokens=100000),Scripted([
        bad_finish,tool('memory_save',{'text':'偏好浅烘焙'},'ms1'),bad_finish,bad_finish]))
    p=who(); tid=task(app,p,'保存偏好并报价')
    assert app.run(p,tid)['status']=='awaiting_approval'
    result=app.run(p,tid,{'approved':True})
    assert result['status']=='failed' and result['complete'] is False
    assert 'correction_limit_exhausted' in result['gaps']
    assert len(app.store.list('memory',p.id))==1  # 批准的副作用仍正常提交
