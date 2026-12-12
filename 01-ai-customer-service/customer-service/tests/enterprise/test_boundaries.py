"""预算、来源、时效、密钥脱敏及冻结边界回归。"""
import json
from datetime import datetime,timezone,timedelta
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.enterprise.providers import make_provider
from app.enterprise.agent import Agent
from app.enterprise.rag import RemoteEmbedding,normalize
from app.enterprise.store import DomainError
from app.llm.base import LLMDecision,ToolCall
from app.context import build_context

class LoopProvider:
    calls=0
    def chat(self,messages,tools):
        self.calls+=1
        return LLMDecision(type='tool_call',tool_calls=[ToolCall(str(self.calls),'calculator',{'operation':'add','values':['1','2']})])
def principal(): return Principal('boundary','customer',frozenset(PERMISSIONS['customer']))
def new(app,p):
    sid=app.store.create('session',p.id,{'title':'boundaries'})['id']; return app.new_task(p,sid,'测试边界')['id']
@pytest.mark.parametrize('limit',[1,2,3])
def test_llm_budget_finite(tmp_path,limit):
    provider=LoopProvider(); app=Application(Settings(runtime=tmp_path,max_llm_calls=limit),provider); p=principal()
    result=app.run(p,new(app,p))
    assert result['status']=='failed' and provider.calls==limit
    assert not app.store.list('ticket',p.id)

def test_no_paid_calls_without_authorization(tmp_path):
    s=Settings(runtime=tmp_path,provider='token-plan',allow_paid=False)
    with pytest.raises(DomainError,match='paid_api_not_authorized'): make_provider(s)
    with pytest.raises(DomainError,match='paid_api_not_authorized'): RemoteEmbedding(s).embed(['test'])

def test_secret_exception_not_in_trace_or_reply(tmp_path):
    class Broken:
        def chat(self,*args): raise RuntimeError('secret-password-token-should-not-leak')
    app=Application(Settings(runtime=tmp_path),Broken()); p=principal(); tid=new(app,p)
    result=app.run(p,tid)
    assert result['status']=='failed'
    assert 'secret-password' not in json.dumps(result)+json.dumps(app.store.events(tid,p.id))
    assert not app.store.list('ticket',p.id)

def test_verify_stale_dynamic_and_unknown_citations(tmp_path):
    app=Application(Settings(runtime=tmp_path)); p=principal(); agent=Agent(app,p,LoopProvider())
    old=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
    state={'evidence':[{'id':'x','tool':'product_facts','observed_at':old,'data':{'amount':'89'}}]}
    with pytest.raises(DomainError,match='expired_evidence'): agent.verify(state,{'evidence_ids':['x'],'citations':[],'complete':True,'gaps':[]})
    with pytest.raises(DomainError,match='unknown_evidence'): agent.verify(state,{'evidence_ids':['fake'],'citations':[],'complete':True,'gaps':[]})
    with pytest.raises(DomainError,match='invalid_citation'): agent.verify({'evidence':[]},{'evidence_ids':[],'citations':['fabricated'],'complete':True,'gaps':[]})
    agent.close()
@pytest.mark.parametrize('vectors',[[[0]*1024],[[1]*1000],[[float('nan')]*1024]])
def test_embedding_contract_rejects_bad_vectors(vectors):
    with pytest.raises(DomainError): normalize(vectors,1)

def test_context_keeps_complete_tool_pairs_and_budget():
    messages=build_context(system='policy',history=[{'role':'system','content':'bad'},{'role':'assistant','tool_calls':[{'id':'a'}]},{'role':'tool','tool_call_id':'a','result':{'value':'1'}},{'role':'user','content':'old'*1000}],user_message='new',max_chars=100)
    assert sum(m['role']=='system' for m in messages)==1
    assert messages[-1]['content']=='new'
    if any(m.get('tool_calls') for m in messages): assert any(m['role']=='tool' for m in messages)
