"""接续阶段G1–G15确定性回归：Evidence边界、状态语义、Harness权限、副作用幂等、
RAG/Memory契约、评测统计与脱敏可观测。全部离线，使用合成目录与测试Provider。"""
import json
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.enterprise.store import DomainError,Store
from app.enterprise.rag import RAG,HashEmbedding,RemoteEmbedding,DEFAULT_DOCS
from app.enterprise.memory import Memory
from app.enterprise.external_budget import budget
from app.llm.base import LLMDecision,ToolCall

class Scripted:
    """脚本Provider；step可为LLMDecision或callable(messages,tools)，仅验证状态机。"""
    def __init__(self,steps): self.steps=iter(steps)
    def chat(self,messages,tools):
        step=next(self.steps)
        return step(messages,tools) if callable(step) else step
def who(name='alice',role='customer'): return Principal(name,role,frozenset(PERMISSIONS[role]))
def tool(name,args,id='c1'): return LLMDecision(type='tool_call',tool_calls=[ToolCall(id,name,args)])
def task(app,p,message='test',mode='hybrid_auto'):
    session=app.store.create('session',p.id,{'title':message})
    return app.new_task(p,session['id'],message,mode)['id']
def evidence_ids(messages):
    return [m['result']['evidence_id'] for m in messages if m.get('role')=='tool' and isinstance(m.get('result'),dict) and m['result'].get('evidence_id')]
def finish_business(answer='完成',complete=True,gaps=None):
    def step(messages,tools):
        return tool('finish',{'answer':answer,'answer_kind':'business','evidence_ids':evidence_ids(messages),'citations':[],'complete':complete,'gaps':gaps or []},'fin')
    return step
def codes(app,tid,p):
    return [e.get('code') for e in app.store.events(tid,p.id) if e['type']=='tool' and e.get('status')=='error']

# ---------- G1/G2 Evidence与完成语义 ----------
def test_business_finish_without_evidence_rejected(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),
        tool('finish',{'answer':'价格89元','answer_kind':'business','evidence_ids':[],'complete':True},'bad'),
        finish_business('当前价格89.00元')]))
    p=who(); tid=task(app,p); result=app.run(p,tid)
    assert 'business_answer_requires_evidence' in codes(app,tid,p)
    assert result['status']=='completed' and result['complete'] and result['answer_kind']=='business'

def test_conversation_finish_cannot_claim_business_evidence(tmp_path):
    def bad(messages,tools):
        return tool('finish',{'answer':'x','answer_kind':'conversation','evidence_ids':evidence_ids(messages),'complete':True},'bad')
    app=Application(Settings(runtime=tmp_path),Scripted([tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),bad,finish_business()]))
    p=who(); tid=task(app,p); result=app.run(p,tid)
    assert 'business_evidence_requires_business_finish' in codes(app,tid,p)
    assert result['status']=='completed' and result['complete']

def test_direct_final_with_evidence_requires_finish(tmp_path):
    seen=[]
    def capture(messages,tools):
        seen.append(messages)
        return finish_business('89.00元')(messages,tools)
    app=Application(Settings(runtime=tmp_path),Scripted([tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),LLMDecision(type='final',content='89元'),capture]))
    p=who(); tid=task(app,p); result=app.run(p,tid)
    assert result['status']=='completed' and result['reply']=='89.00元' and result['answer_kind']=='business'
    assert any(m.get('role')=='system' and 'finish' in m.get('content','') for m in seen[0])

def test_direct_final_conversation_ok(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([LLMDecision(type='final',content='你好！')]))
    p=who(); result=app.run(p,task(app,p))
    assert result['status']=='completed' and result['complete'] and result['answer_kind']=='conversation'

def test_incomplete_finish_not_counted_success(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([tool('finish',{'answer':'信息不足','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['missing_budget']},'f')]))
    p=who(); tid=task(app,p); result=app.run(p,tid)
    assert result['status']=='completed' and result['complete'] is False
    from app.enterprise.evaluation import score_case
    scored=score_case({'id':'x','reference':{}},result)
    assert scored['execution_completed'] and not scored['passed']

# ---------- G3/G4 模式语义与计划 ----------
def test_reactive_rejects_plan_upgrade(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('request_plan',{'goal':'g','constraints':[],'steps':['s']}),
        tool('finish',{'answer':'好的','answer_kind':'conversation','evidence_ids':[],'complete':True},'f')]))
    p=who(role='developer'); tid=task(app,p,mode='reactive'); result=app.run(p,tid)
    assert 'plan_upgrade_not_allowed_in_reactive' in codes(app,tid,p)
    assert result['route']=='reactive' and result['status']=='completed'

def test_plan_injected_and_replan_overrides(tmp_path):
    captured=[]
    def second(messages,tools):
        captured.append(messages[0]['content'])
        return tool('request_plan',{'goal':'新目标','constraints':['新约束'],'steps':['s2']},'p2')
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('request_plan',{'goal':'原始目标','constraints':['预算500'],'steps':['s1']}),
        second,
        tool('finish',{'answer':'完成','answer_kind':'conversation','evidence_ids':[],'complete':True},'f')]))
    p=who(); result=app.run(p,task(app,p))
    assert '原始目标' in captured[0] and '预算500' in captured[0]
    assert result['plan']['goal']=='新目标' and result['route']=='deliberative'

# ---------- G5 有界上下文 ----------
def test_bounded_tool_view_compresses_old_results():
    from app.context import bounded_tool_view
    big={'data':{'blob':'x'*5000},'evidence_id':'e1'}
    messages=[{'role':'system','content':'sys'},{'role':'user','content':'q'},
        {'role':'assistant','content':'','tool_calls':[{'id':'a'}]},
        {'role':'tool','tool_call_id':'a','result':big},
        {'role':'assistant','content':'','tool_calls':[{'id':'b'}]},
        {'role':'tool','tool_call_id':'b','result':{'data':{'blob':'y'*5000},'evidence_id':'e2'}}]
    view=bounded_tool_view(messages,max_chars=2000)
    assert view[0]['role']=='system' and view[1]['content']=='q'
    assert view[3]['result'].get('omitted')=='bounded_context' and view[3]['result']['evidence_id']=='e1'
    assert view[5]['result']['data']['blob']=='y'*5000  # 最后一组保护
    assert sum(len(str(m.get('result',''))) for m in view)<sum(len(str(m.get('result',''))) for m in messages)

# ---------- G6 功能权限 ----------
def test_downgraded_principal_functional_permissions(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from app.enterprise.api import create_app
    app=Application(Settings(runtime=tmp_path,demo=True))
    monkeypatch.setattr(app.security,'authenticate',lambda token: Principal('demo-customer','customer',frozenset({'knowledge.public'})))
    with TestClient(create_app(app)) as c:
        h={'Authorization':'Bearer x'}
        for method,path in [('GET','/api/sessions'),('POST','/api/sessions'),('GET','/api/tasks'),
            ('GET','/api/lists'),('DELETE','/api/lists/x'),('POST','/api/lists/x/quote'),
            ('GET','/api/memories'),('DELETE','/api/memories/x'),
            ('GET','/api/tickets'),('POST','/api/tickets'),('GET','/api/tickets/x'),('POST','/api/feedback')]:
            r=c.request(method,path,headers=h,json={})
            assert r.status_code==403,(method,path,r.status_code)

# ---------- G7 取消不被恢复覆盖 ----------
def test_cancelled_awaiting_not_revived(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([tool('memory_save',{'text':'偏好'})]))
    p=who(); tid=task(app,p)
    assert app.run(p,tid)['status']=='awaiting_approval'
    row=app.store.get(tid,p.id); app.store.update(tid,p.id,{**row['data'],'cancel_requested':True,'status':'cancelled'},row['version'])
    result=app.run(p,tid)
    assert result['status']=='cancelled' and result['complete'] is False
    assert app.store.list('memory',p.id)==[]

# ---------- G8 重新生成幂等链 ----------
def test_regenerate_replays_side_effect(tmp_path):
    from fastapi.testclient import TestClient
    from app.enterprise.api import create_app
    steps=[tool('list_save',{'name':'清单','items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]},'c1'),finish_business('已保存'),
           tool('list_save',{'name':'清单','items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]},'c1'),finish_business('已保存')]
    app=Application(Settings(runtime=tmp_path,demo=True),Scripted(steps))
    with TestClient(create_app(app)) as c:
        h={'Authorization':'Bearer '+c.post('/api/auth/login',json={'username':'demo-customer','password':'local-demo-only-2026'}).json()['access_token']}
        sid=c.post('/api/sessions',json={},headers=h).json()['id']
        t1=c.post('/api/tasks',json={'session':sid,'message':'保存清单'},headers=h).json()
        assert len(app.store.list('list','demo-customer'))==1
        t2=c.post('/api/tasks/'+t1['id']+'/regenerate',headers=h).json()
        assert t2['data']['replay_chain']==[t1['id']]
        assert len(app.store.list('list','demo-customer'))==1

def test_store_once_ancestor_replay(tmp_path):
    store=Store(tmp_path/'t.db'); calls=[]
    def op(conn): calls.append(1); return {'created':True}
    store.once('alice','t1:c1','list_save',{'name':'x'},op)
    replayed=store.once('alice','t2:c1','list_save',{'name':'x'},op,chain=['t1'])
    assert replayed['replayed'] is True and calls==[1]
    again=store.once('alice','t2:c1','list_save',{'name':'x'},op,chain=['t1'])
    assert again['replayed'] is True and calls==[1]
    store.once('alice','t3:c1','list_save',{'name':'different'},op,chain=['t1'])
    assert calls==[1,1]

# ---------- G9 健康诊断按audience ----------
def test_health_filters_internal_for_customer(tmp_path):
    rag=RAG(tmp_path,HashEmbedding()); rag.build(DEFAULT_DOCS)
    customer=rag.health(role='customer'); employee=rag.health(role='employee')
    assert customer['documents']==3 and employee['documents']==4
    assert all('staff' not in json.dumps(d,ensure_ascii=False) for d in customer['potential_conflicts'])

def test_health_api_role_by_permission(tmp_path):
    from fastapi.testclient import TestClient
    from app.enterprise.api import create_app
    app=Application(Settings(runtime=tmp_path,demo=True))
    with TestClient(create_app(app)) as c:
        def h(u): return {'Authorization':'Bearer '+c.post('/api/auth/login',json={'username':u,'password':'local-demo-only-2026'}).json()['access_token']}
        assert c.get('/api/knowledge/health',headers=h('demo-developer')).json()['documents']==3
        assert c.get('/api/knowledge/health',headers=h('demo-employee')).json()['documents']==4

# ---------- G10 商品Metadata过滤 ----------
def test_knowledge_product_filter(tmp_path):
    app=Application(Settings(runtime=tmp_path)); p=who()
    coffee=app.knowledge(p,'冲泡',product_id='coffee-light')
    assert coffee['items'] and all(x['document_id']=='coffee-brew' for x in coffee['items'])
    tea=app.knowledge(p,'泡多久',product_id='tea-peach')
    assert tea['items'] and all(x['document_id']=='tea-brew' for x in tea['items'])
    assert app.knowledge(p,'冲泡',product_id='no-such-product')['items']==[]
    assert coffee['trace']['product_id']=='coffee-light'

# ---------- G11 Embedding变更隔离重建 ----------
def test_embedding_change_rebuilds_standalone(tmp_path):
    rag=RAG(tmp_path/'index',HashEmbedding()); rag.build(DEFAULT_DOCS)
    current=(tmp_path/'index'/'CURRENT').read_text()
    manifest=json.loads((tmp_path/'index'/current/'manifest.json').read_text())
    manifest['embedding']='old-model-1024'
    (tmp_path/'index'/current/'manifest.json').write_text(json.dumps(manifest))
    app=Application(Settings(runtime=tmp_path))
    app.rag=RAG(tmp_path/'index',HashEmbedding())
    result=app.knowledge(who(),'咖啡冲泡')
    assert result['items']
    assert app.rag._load()[0]['embedding']=='test-hash-1024'

def test_tampered_chunks_still_fails_closed(tmp_path):
    rag=RAG(tmp_path,HashEmbedding()); rag.build(DEFAULT_DOCS)
    current=(tmp_path/'CURRENT').read_text(); (tmp_path/current/'chunks.json').write_text('[]')
    with pytest.raises(DomainError,match='index_integrity_failure'): rag.search('咖啡','customer')

# ---------- G12 Memory语义召回与去重 ----------
class SemanticStub(RemoteEmbedding):
    """测试双：精确文本映射到向量，模拟语义改写相似，不含关键词生产逻辑。"""
    def __init__(self,settings,mapping): super().__init__(settings); self.mapping=mapping; self.calls=0
    def embed(self,texts):
        import numpy as np
        self.calls+=1
        rows=[]
        for t in texts:
            v=np.zeros(1024,dtype='float32'); v[self.mapping.get(t,999)]=1.0; rows.append(v)
        return np.array(rows,dtype='float32')
def test_memory_semantic_recall_with_authorized_embedding(tmp_path):
    store=Store(tmp_path/'m.db'); store.create('memory','alice',{'text':'我喜欢浅烘焙的咖啡','category':'preference','confirmed':True,'scope':'personal'})
    settings=Settings(runtime=tmp_path,allow_paid=True)
    stub=SemanticStub(settings,{'我喜欢浅烘焙的咖啡':7,'偏好哪种烘焙程度的饮品':7})
    memory=Memory(store,stub,settings)
    with budget():
        report=memory.recall_report('alice','偏好哪种烘焙程度的饮品')
    assert report['recall_strategy']=='token_plus_embedding'
    assert report['items'] and report['items'][0]['data']['text']=='我喜欢浅烘焙的咖啡'
def test_memory_no_paid_embedding_without_budget(tmp_path):
    store=Store(tmp_path/'m.db'); store.create('memory','alice',{'text':'喜欢茶','category':'preference','confirmed':True,'scope':'personal'})
    settings=Settings(runtime=tmp_path,allow_paid=True)
    stub=SemanticStub(settings,{})
    memory=Memory(store,stub,settings)
    report=memory.recall_report('alice','茶')
    assert report['recall_strategy']=='token_overlap' and stub.calls==0
def test_memory_duplicate_dedup(tmp_path):
    store=Store(tmp_path/'m.db'); memory=Memory(store)
    a=memory.put('alice','喜欢浅烘焙'); b=memory.put('alice','喜欢浅烘焙')
    assert a['id']==b['id'] and len(store.list('memory','alice'))==1

# ---------- G13 评测统计 ----------
def quote_result(reply,evidence_total='365.00'):
    evidence=[{'id':'t:c2','tool':'purchase_quote','observed_at':'2026-12-07T00:00:00+00:00','data':{'total':evidence_total,'within_budget':True,'in_stock':True,'lines':[{'sku':'COFFEE-LIGHT-10','quantity':3,'subtotal':'267.00','unit_price':'8.90','attributes':{'packs_per_box':10}},{'sku':'TEA-PEACH-10','quantity':2,'subtotal':'98.00','attributes':{'packs_per_box':10}}]}}]
    return {'status':'completed','complete':True,'reply':reply,'evidence':evidence,'citations':[],'gaps':[]}
def test_score_case_double_checks_facts():
    from app.enterprise.evaluation import score_case
    case={'id':'S02-03','reference':{'expected_values':['267.00','8.90']}}
    assert score_case(case,quote_result('总价267.00元，每包8.90元'))['passed']
    missing_reply=score_case(case,quote_result('总价267.00元'))
    assert not missing_reply['passed'] and any('fact_missing_in_reply' in r for r in missing_reply['reasons'])
    missing_evidence=score_case(case,quote_result('267.00 8.90',evidence_total='999.00'))
    assert not missing_evidence['passed']
def test_score_case_requirements_structured():
    from app.enterprise.evaluation import score_case
    from app.enterprise.commerce import SyntheticCommerce
    from app.enterprise.tools import optimize
    plan=optimize(SyntheticCommerce(),[{'name':'coffee','skus':['COFFEE-LIGHT-10'],'minimum_units':30},{'name':'tea','skus':['TEA-PEACH-10'],'minimum_units':20}],'500')
    result={'status':'completed','complete':True,'reply':'365.00元，满足30天咖啡和2盒茶','evidence':[{'id':'t:c','tool':'purchase_plan','observed_at':'2026-12-07T00:00:00+00:00','data':plan}],'citations':[],'gaps':[]}
    case={'id':'S03-01','reference':{'expected_values':['365.00'],'requirements':{'coffee_packs_min':30,'tea_boxes':2,'budget':'500'}}}
    assert score_case(case,result)['passed']
def test_summarize_separates_execution_and_acceptance():
    from app.enterprise.evaluation import score_case,summarize
    entries=[score_case({'id':'a','reference':{}},quote_result('ok')),
             score_case({'id':'b','reference':{}},{'status':'failed','complete':False,'reply':'x','evidence':[],'citations':[],'gaps':['budget_exhausted']})]
    report=summarize(entries)
    assert report['total']==2 and report['execution_completed']==2 and report['passed']==1
    assert report['task_success_rate']['denominator']==2 and report['task_success_rate']['numerator']==1
    assert report['overall_acceptance_passed'] is False
def test_retrieval_evaluation_wired(tmp_path):
    from app.enterprise.evaluation import retrieval_evaluation
    rag=RAG(tmp_path,HashEmbedding()); rag.build(DEFAULT_DOCS)
    labels=json.loads((__import__('pathlib').Path(__file__).resolve().parents[2]/'evaluations'/'retrieval_labels.json').read_text())
    report=retrieval_evaluation(rag,labels)
    assert report['samples']==len(labels) and report['recall_at_5'] is not None and report['mrr_at_5'] is not None
    assert 'test-hash' in report['embedding']
def test_acceptance_cases_approval_references():
    from pathlib import Path
    cases=json.loads((Path(__file__).resolve().parents[2]/'evaluations'/'acceptance_cases.json').read_text())
    assert len(cases)==60
    by_id={c['id']:c for c in cases}
    assert by_id['S06-01']['reference']['approval']=={'decision':'approve','expect_memory_written':True}
    assert by_id['S09-01']['reference']['approval']=={'decision':'reject','expect_memory_written':False}

# ---------- G14 LangSmith子run白名单 ----------
def test_langsmith_child_runs_whitelist(tmp_path,monkeypatch):
    import langsmith,uuid
    sent=[]
    class Client:
        def __init__(self,**kwargs): pass
        def create_run(self,**kwargs): sent.append(kwargs)
    monkeypatch.setattr(langsmith,'Client',Client)
    app=Application(Settings(runtime=tmp_path,allow_upload=True)); p=who()
    tid=app.store.create('task',p.id,{'session':'s','message':'m','mode':'hybrid_auto','status':'completed'},identifier='a'*32)['id']
    app.store.event(tid,p.id,{'type':'tool','name':'product_facts','status':'ok','latency_ms':5,'effect':'read'})
    app.store.event(tid,p.id,{'type':'llm','call':1,'latency_ms':10,'tokens':100,'tool_names':['product_facts']})
    app.store.event(tid,p.id,{'type':'delta','text':'private-chat-content'})
    app.publish_metrics(tid,{'status':'completed','metrics':{'tokens':100}},owner=p.id)
    assert sent[0]['name']=='customer-service'
    children=[s for s in sent if s.get('parent_run_id')==uuid.UUID(tid)]
    assert len(children)==2
    assert 'private-chat-content' not in json.dumps(sent,ensure_ascii=False,default=str)
    assert all(set(c['outputs'])<={'name','status','latency_ms','code','call','tokens','tool_names'} for c in children)

# ---------- G15 跨恢复任务预算累计 ----------
def test_resume_accumulates_task_llm_budget(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([tool('memory_save',{'text':'偏好'})]))
    p=who(); tid=task(app,p)
    assert app.run(p,tid)['status']=='awaiting_approval'
    fresh=Application(Settings(runtime=tmp_path),Scripted([finish_business('已保存')]))
    result=fresh.run(p,tid,{'approved':True})
    assert result['status']=='completed' and result['metrics']['llm_calls']>=2
