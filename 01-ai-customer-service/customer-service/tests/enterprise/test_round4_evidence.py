"""第四轮P0跨任务Evidence继承回归：同会话同owner已完成任务的证据可被后续任务
合法引用（保留原id/观测时间/可追溯链），过期、撤回、权限变更、跨用户/会话拒绝。"""
import json,time
from datetime import datetime,timezone,timedelta
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.enterprise.store import DomainError
from app.context import bounded_evidence_view
from tests.enterprise.test_continuation import Scripted,who,tool,task,evidence_ids,finish_business,codes

def turn_a(app,p,message='找到浅烘焙咖啡，每盒有几包？'):
    tid=task(app,p,message)
    return tid,app.run(p,tid)

def facts_step(sku='COFFEE-LIGHT-10'): return tool('product_facts',{'sku':sku})

def test_cross_task_reference_keeps_original_id_and_timestamp(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        facts_step(),finish_business('单价89.00元，每盒10包，库存120盒。'),
        # 第二轮：引用上一轮product_facts证据 + 本轮三次calculator
        lambda m,t: tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        lambda m,t: tool('calculator',{'operation':'multiply','values':['10','3']},'m2'),
        lambda m,t: tool('calculator',{'operation':'divide','values':['267','30']},'m3'),
        lambda m,t: tool('finish',{'answer':'3盒合计267.00元，共30包，平均每包8.90元。','answer_kind':'business',
            'evidence_ids':[INHERITED[0]]+evidence_ids(m),'citations':[],'complete':True,'gaps':[]},'fin')]))
    INHERITED=[]
    p=who(); tid_a,ra=turn_a(app,p)
    assert ra['complete'] and ra['evidence']
    original=ra['evidence'][0]; INHERITED.append(original['id'])
    tid_b=app.new_task(p,app.store.get(tid_a,p.id,'task')['data']['session'],'买三盒共多少钱？平均每包多少钱？')['id']
    rb=app.run(p,tid_b)
    assert rb['status']=='completed' and rb['complete'],rb['gaps']
    inherited=[e for e in rb['evidence'] if e['id']==original['id']]
    assert len(inherited)==1
    assert inherited[0]['observed_at']==original['observed_at']
    assert inherited[0]['data']==original['data']
    assert inherited[0]['inherited_from']==tid_a and inherited[0]['reuse']=='cross_task_reference'
    assert inherited[0]['source_task']==tid_a
    assert sum(1 for e in rb['evidence'] if e['tool']=='calculator')==3
    # 工作状态注入包含继承证据的有界视图
    assert any(e['type']=='llm' for e in app.store.events(tid_b,p.id))

def test_inherited_expired_dynamic_evidence_requires_requery(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        lambda m,t: tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':[INHERITED[0]],'citations':[],'complete':True,'gaps':[]},'bad'),
        facts_step(),finish_business('重新查询后单价89.00元。')]))
    INHERITED=[]
    p=who(); tid_a,ra=turn_a(app,p); INHERITED.append(ra['evidence'][0]['id'])
    # 模拟时间流逝：把前序任务已存储证据的观测时间改为2小时前（仅测试setup）。
    row=app.store.get(tid_a,p.id,'task'); data=row['data']
    old_stamp=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
    data['evidence']=[{**e,'observed_at':old_stamp,'data':{**e['data'],'observed_at':old_stamp}} for e in data['evidence']]
    app.store.update(tid_a,p.id,data,row['version'])
    tid_b=app.new_task(p,app.store.get(tid_a,p.id,'task')['data']['session'],'现在多少钱？')['id']
    rb=app.run(p,tid_b)
    assert 'expired_evidence_requery_required' in codes(app,tid_b,p)
    assert rb['complete'] and any(e['tool']=='product_facts' and e['id'].startswith(tid_b) for e in rb['evidence'])

def test_cross_session_evidence_not_inherited(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        lambda m,t: tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':[OTHER[0]],'citations':[],'complete':True,'gaps':[]},'bad'),
        lambda m,t: tool('finish',{'answer':'无法确认当前价格','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['missing_evidence']},'f')]))
    OTHER=[]
    p=who(); tid_a,ra=turn_a(app,p); OTHER.append(ra['evidence'][0]['id'])
    tid_b=task(app,p,'现在多少钱？')  # 新会话
    rb=app.run(p,tid_b)
    assert 'unknown_evidence' in codes(app,tid_b,p)
    assert rb['status']=='completed' and rb['complete'] is False

def test_cross_user_evidence_not_inherited(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        lambda m,t: tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':[OTHER[0]],'citations':[],'complete':True,'gaps':[]},'bad'),
        lambda m,t: tool('finish',{'answer':'无法确认','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['missing_evidence']},'f')]))
    OTHER=[]
    alice=who('alice'); tid_a,ra=turn_a(app,alice); OTHER.append(ra['evidence'][0]['id'])
    session=app.store.get(tid_a,alice.id,'task')['data']['session']
    bob=who('bob')
    with pytest.raises(DomainError,match='not_found'):
        app.store.session_evidence(session,bob.id,exclude_task='x')
    tid_b=app.new_task(bob,app.store.create('session',bob.id,{'title':'bob'})['id'],'现在多少钱？')['id']
    rb=app.run(bob,tid_b)
    assert 'unknown_evidence' in codes(app,tid_b,bob)

def test_incomplete_prior_task_evidence_not_inherited(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        facts_step(),
        lambda m,t: tool('finish',{'answer':'信息不足','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':False,'gaps':['missing_budget']},'f'),
        lambda m,t: tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':[OTHER[0]],'citations':[],'complete':True,'gaps':[]},'bad'),
        lambda m,t: tool('finish',{'answer':'无法确认','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['missing_evidence']},'f')]))
    OTHER=[]
    p=who(); tid_a,ra=turn_a(app,p)
    assert ra['status']=='completed' and ra['complete'] is False
    OTHER.append(ra['evidence'][0]['id'])
    tid_b=app.new_task(p,app.store.get(tid_a,p.id,'task')['data']['session'],'现在多少钱？')['id']
    app.run(p,tid_b)
    assert 'unknown_evidence' in codes(app,tid_b,p)

def test_permission_revoked_rejects_inherited_reference(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        facts_step(),finish_business('单价89.00元。'),
        lambda m,t: tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':[INHERITED[0]],'citations':[],'complete':True,'gaps':[]},'bad'),
        lambda m,t: tool('finish',{'answer':'权限不足，无法确认','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['evidence_permission_revoked']},'f')]))
    INHERITED=[]
    p=who(); tid_a,ra=turn_a(app,p); INHERITED.append(ra['evidence'][0]['id'])
    session=app.store.get(tid_a,p.id,'task')['data']['session']
    restricted=Principal(p.id,'customer',frozenset(PERMISSIONS['customer']-{'catalog.read'}))
    tid_b=app.new_task(restricted,session,'现在多少钱？')['id']
    rb=app.run(restricted,tid_b)
    assert 'evidence_permission_revoked' in codes(app,tid_b,restricted)
    assert rb['complete'] is False

def test_store_session_evidence_bounds_and_order(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([facts_step(),finish_business('89.00元')]*3))
    p=who(); tids=[]
    session=None
    for i in range(3):
        if session is None:
            tid=task(app,p,f'第{i}轮'); session=app.store.get(tid,p.id,'task')['data']['session']
        else:
            tid=app.new_task(p,session,f'第{i}轮')['id']
        tids.append(tid); assert app.run(p,tid)['complete']
    entries=app.store.session_evidence(session,p.id,exclude_task=tids[-1])
    assert {e['source_task'] for e in entries}=={tids[0],tids[1]}
    assert len(entries)==2
    bounded=app.store.session_evidence(session,p.id,exclude_task=tids[-1],max_tasks=1,max_entries=1)
    assert len(bounded)==1 and bounded[0]['source_task']==tids[1]
    assert app.store.session_evidence(session,p.id,exclude_task=tids[-1],max_tasks=0)==[]

def test_bounded_evidence_view_budget():
    entries=[{'id':f't{i}:c','tool':'product_facts','observed_at':'2026-12-08T00:00:00+00:00','source_task':f't{i}',
              'data':{'sku':f'SKU-{i}','amount':'89.00','available':120,'attributes':{'packs_per_box':10},'description':'x'*500}} for i in range(20)]
    view=bounded_evidence_view(entries,max_chars=4000)
    assert len(json.dumps(view,ensure_ascii=False))<=4000
    assert view and view[0]['id']=='t0:c'
    assert all('description' not in json.dumps(v,ensure_ascii=False) for v in view)
    assert bounded_evidence_view([])==[]
