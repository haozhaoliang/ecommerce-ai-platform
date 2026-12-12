"""独立Python进程重启与副作用提交后崩溃的恢复验证。"""
import subprocess,sys,os,json
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.llm.base import LLMDecision,ToolCall
from app.enterprise.tools import Registry

def evidence_ids(messages):
    return [m['result']['evidence_id'] for m in messages if m.get('role')=='tool' and isinstance(m.get('result'),dict) and m['result'].get('evidence_id')]
def finish_business(messages,answer='done',complete=True,gaps=None):
    return LLMDecision(type='tool_call',tool_calls=[ToolCall('fin','finish',{'answer':answer,'answer_kind':'business','evidence_ids':evidence_ids(messages),'citations':[],'complete':complete,'gaps':gaps or []})])
class OnceProvider:
    def __init__(self,name,args): self.name,self.args=name,args
    def chat(self,messages,tools):
        if any(m.get('role')=='tool' for m in messages): return finish_business(messages)
        return LLMDecision(type='tool_call',tool_calls=[ToolCall('stable-call',self.name,self.args)])
def setup_task(app,p):
    sid=app.store.create('session',p.id,{'title':'recovery'})['id']
    return app.new_task(p,sid,'保存偏好')['id']
def test_checkpoint_resume_in_separate_process(tmp_path):
    p=Principal('recovery','customer',frozenset(PERMISSIONS['customer']))
    app=Application(Settings(runtime=tmp_path),OnceProvider('memory_save',{'text':'偏好浅烘焙'})); tid=setup_task(app,p)
    assert app.run(p,tid)['status']=='awaiting_approval'
    script='''
import sys,json
from pathlib import Path
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.llm.base import LLMDecision,ToolCall
class Provider:
 def chat(self,messages,tools):
  ids=[m['result']['evidence_id'] for m in messages if m.get('role')=='tool' and isinstance(m.get('result'),dict) and m['result'].get('evidence_id')]
  return LLMDecision(type='tool_call',tool_calls=[ToolCall('fin','finish',{'answer':'已批准','answer_kind':'business','evidence_ids':ids,'citations':[],'complete':True,'gaps':[]})])
app=Application(Settings(runtime=Path(sys.argv[1])),Provider())
p=Principal('recovery','customer',frozenset(PERMISSIONS['customer']))
r=app.run(p,sys.argv[2],{'approved':True})
print(json.dumps({'status':r['status'],'memories':len(app.store.list('memory',p.id))}))
'''
    r=subprocess.run([sys.executable,'-c',script,str(tmp_path),tid],capture_output=True,text=True,timeout=30,env={**os.environ,'LLM_PROVIDER':'mock','CS_ALLOW_PAID_API':'0'})
    assert r.returncode==0,r.stderr
    assert json.loads(r.stdout)=={'status':'completed','memories':1}
    assert len(app.store.list('memory',p.id))==1

def test_crash_after_effect_before_checkpoint_is_idempotent(tmp_path,monkeypatch):
    class SimulatedPowerLoss(BaseException): pass
    p=Principal('recovery','customer',frozenset(PERMISSIONS['customer']))
    provider=OnceProvider('ticket_create',{'summary':'请人工处理'})
    app=Application(Settings(runtime=tmp_path),provider); tid=setup_task(app,p)
    original=Registry.invoke
    def crashing(self,*a,**kw):
        result=original(self,*a,**kw)
        raise SimulatedPowerLoss()
    monkeypatch.setattr(Registry,'invoke',crashing)
    with pytest.raises(SimulatedPowerLoss): app.run(p,tid)
    assert len(app.store.list('ticket',p.id))==1
    monkeypatch.setattr(Registry,'invoke',original)
    fresh=Application(Settings(runtime=tmp_path),provider)
    assert fresh.run(p,tid)['status']=='completed'
    assert len(fresh.store.list('ticket',p.id))==1

def test_resume_invalidates_stale_dynamic_evidence(tmp_path):
    import sqlite3
    from langgraph.checkpoint.sqlite import SqliteSaver
    from datetime import datetime,timezone,timedelta
    from app.enterprise.agent import Agent
    class Mixed:
        calls=0
        def chat(self,messages,tools):
            self.calls+=1
            if self.calls==1:return LLMDecision(type='tool_call',tool_calls=[ToolCall('price','product_facts',{'sku':'COFFEE-LIGHT-10'}),ToolCall('memory','memory_save',{'text':'偏好浅烘焙'})])
            assert any(m.get('result',{}).get('error',{}).get('code')=='expired_evidence_requery_required' for m in messages)
            return finish_business(messages,'需重新查询价格',complete=False,gaps=['expired_evidence_requery_required'])
    provider=Mixed(); app=Application(Settings(runtime=tmp_path,live_ttl=.001),provider)
    p=Principal('recovery','customer',frozenset(PERMISSIONS['customer']));tid=setup_task(app,p)
    assert app.run(p,tid)['status']=='awaiting_approval'
    import time; time.sleep(.01)
    result=app.run(p,tid,{'approved':True})
    assert result['status']=='completed',result
    assert all(e['tool']!='product_facts' for e in result['evidence'])
