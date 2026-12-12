"""脚本Provider仅验证工程状态机，不作为LLM自主能力评测。"""
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.llm.base import LLMDecision,ToolCall

class Scripted:
    """脚本Provider；step可为LLMDecision或callable(messages,tools)。"""
    def __init__(self,steps): self.steps=iter(steps)
    def chat(self,messages,tools):
        step=next(self.steps)
        return step(messages,tools) if callable(step) else step
def evidence_ids(messages):
    return [m['result']['evidence_id'] for m in messages if m.get('role')=='tool' and isinstance(m.get('result'),dict) and m['result'].get('evidence_id')]
def finish_business(answer='完成',complete=True,gaps=None):
    def step(messages,tools):
        return LLMDecision(type='tool_call',tool_calls=[ToolCall('fin','finish',{'answer':answer,'answer_kind':'business','evidence_ids':evidence_ids(messages),'citations':[],'complete':complete,'gaps':gaps or []})])
    return step
def who(name='alice',role='customer'): return Principal(name,role,frozenset(PERMISSIONS[role]))
def tool(name,args,id='c1'): return LLMDecision(type='tool_call',tool_calls=[ToolCall(id,name,args)])
def task(app,p,message='test'):
    session=app.store.create('session',p.id,{'title':message})
    return app.new_task(p,session['id'],message)['id']

def test_autonomous_route_upgrade_and_quote(tmp_path):
    provider=Scripted([tool('request_plan',{'goal':'budget','constraints':['500元'],'steps':['查商品','算金额']}),tool('purchase_quote',{'items':[{'sku':'COFFEE-LIGHT-10','quantity':3},{'sku':'TEA-PEACH-10','quantity':2}],'budget':'500'},'c2'),finish_business('完成')])
    app=Application(Settings(runtime=tmp_path),provider); p=who(); result=app.run(p,task(app,p))
    assert result['route']=='deliberative' and result['status']=='completed'
    assert result['evidence'][0]['data']['total']=='365.00'

def test_approval_restart_and_reject(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([tool('memory_save',{'text':'喜欢浅烘焙咖啡'})])); p=who(); tid=task(app,p)
    assert app.run(p,tid)['status']=='awaiting_approval'
    assert app.store.list('memory',p.id)==[]
    # 新Application和SqliteSaver实例模拟进程生命周期，不依赖旧对象。
    fresh=Application(Settings(runtime=tmp_path),Scripted([finish_business('已保存')]))
    assert fresh.run(p,tid,{'approved':True})['status']=='completed'
    assert len(fresh.store.list('memory',p.id))==1
    fresh.run(p,tid)
    assert len(fresh.store.list('memory',p.id))==1
    rejected=Application(Settings(runtime=tmp_path),Scripted([tool('memory_save',{'text':'不要保存'}),LLMDecision(type='final',content='已拒绝')]))
    other=task(rejected,p); rejected.run(p,other); rejected.run(p,other,{'approved':False})
    assert len(rejected.store.list('memory',p.id))==1

def test_tool_owner_spoofing_rejected(tmp_path):
    provider=Scripted([tool('memory_save',{'text':'恶意','owner':'bob'}),LLMDecision(type='final',content='拒绝')])
    app=Application(Settings(runtime=tmp_path),provider); p=who(); result=app.run(p,task(app,p))
    assert not app.store.list('memory','bob')
    assert not app.store.list('memory',p.id)
    assert result['metrics']['tool_calls']==1

def test_cancel_without_provider_call(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([])); p=who(); tid=task(app,p)
    item=app.store.get(tid,p.id); app.store.update(tid,p.id,{**item['data'],'cancel_requested':True},item['version'])
    assert app.run(p,tid)['status']=='cancelled'
