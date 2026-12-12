"""直接调用API的越权、工单状态及会话/记忆/清单隔离回归。"""
import pytest
from fastapi.testclient import TestClient
from app.enterprise.api import create_app
from app.enterprise.application import Application
from app.enterprise.settings import Settings

@pytest.fixture
def client(tmp_path):
    app=Application(Settings(runtime=tmp_path,demo=True))
    app.security.add_user('another-customer','password-long-enough','customer')
    with TestClient(create_app(app)) as c: yield c

def headers(c,username='demo-customer',password='local-demo-only-2026'):
    response=c.post('/api/auth/login',json={'username':username,'password':password}); assert response.status_code==200
    return {'Authorization':'Bearer '+response.json()['access_token']}

def test_direct_api_rbac_and_identity_spoofing(client):
    c=client; customer=headers(c); employee=headers(c,'demo-employee'); developer=headers(c,'demo-developer')
    assert c.get('/api/sessions').status_code==401
    for path in ['/api/developer/prompts','/api/developer/tools','/api/metrics','/api/playbooks','/api/candidates']:
        assert c.get(path,headers=customer).status_code==403
    assert c.get('/api/developer/prompts',headers=employee).status_code==403
    assert c.get('/api/metrics',headers=developer).status_code==403
    assert c.post('/api/auth/login',json={'username':'demo-customer','password':'bad','role':'employee'}).status_code==422
    sid=c.post('/api/sessions',json={},headers=customer).json()['id']
    assert c.post('/api/tasks',json={'session':sid,'message':'hi','mode':'deliberative'},headers=customer).status_code==403

def test_customer_data_isolation(client):
    c=client; a=headers(c); b=headers(c,'another-customer','password-long-enough')
    sid=c.post('/api/sessions',json={},headers=a).json()['id']
    assert c.get('/api/sessions/'+sid,headers=b).status_code==404
    assert c.post('/api/tasks',json={'session':sid,'message':'steal'},headers=b).status_code==404
    memory=c.post('/api/memories',json={'text':'喜欢浅烘焙'},headers=a).json()
    assert c.get('/api/memories',headers=b).json()==[]
    assert c.delete('/api/memories/'+memory['id'],headers=b).status_code==404
    list_=c.post('/api/lists',json={'name':'月度计划','items':[{'sku':'COFFEE-LIGHT-10','quantity':3}]},headers=a).json()
    assert c.post('/api/lists/'+list_['id']+'/quote',headers=b).status_code==404
    assert c.post('/api/lists/'+list_['id']+'/quote',headers=a).json()['total']=='267.00'
    assert c.delete('/api/memories/'+memory['id'],headers=a).status_code==200
    assert c.get('/api/memories',headers=a).json()==[]

def test_ticket_lifecycle_and_human_reply(client):
    c=client; a=headers(c); employee=headers(c,'demo-employee'); b=headers(c,'another-customer','password-long-enough')
    ticket=c.post('/api/tickets',json={'summary':'商品破损'},headers=a).json(); tid=ticket['id']
    assert c.get('/api/tickets/'+tid,headers=b).status_code==404
    assert c.patch('/api/tickets/'+tid,json={'status':'in_progress','version':1},headers=a).status_code==403
    assert c.patch('/api/tickets/'+tid,json={'status':'resolved','version':1},headers=employee).status_code==409
    t=c.patch('/api/tickets/'+tid,json={'status':'in_progress','version':1},headers=employee).json()
    assert c.patch('/api/tickets/'+tid,json={'status':'resolved','version':1},headers=employee).status_code==409
    r=c.patch('/api/tickets/'+tid,json={'status':'resolved','version':t['version'],'reply':'已登记，请提供购买凭证。'},headers=employee)
    assert r.status_code==200
    assert c.get('/api/tickets/'+tid,headers=a).json()['data']['replies'][0]['human_confirmed']
    candidate=c.post('/api/candidates',json={'title':'破损登记','content':'由人工核查商品破损证据与购买凭证。','product_code':'coffee-light','source_ticket':tid},headers=employee).json()
    assert candidate['data']['status']=='pending' and not candidate['data']['trusted']
    assert c.post('/api/candidates/'+candidate['id']+'/submit',headers=employee).status_code==409

def test_chat_task_events_and_restart_history(client):
    c=client; h=headers(c); sid=c.post('/api/sessions',json={},headers=h).json()['id']
    t=c.post('/api/tasks',json={'session':sid,'message':'你好'},headers=h).json()
    result=c.get('/api/tasks/'+t['id'],headers=h).json()
    assert result['data']['status']=='completed' and result['data']['test_provider']
    assert '[离线测试模式]' in result['data']['reply']
    events=c.get('/api/tasks/'+t['id']+'/events',headers=h)
    assert '"type": "result"' in events.text
    assert len(c.get('/api/sessions/'+sid,headers=h).json()['messages'])==2
    assert c.delete('/api/sessions/'+sid,headers=h).status_code==200


def test_integrated_no_synthetic_fallback(tmp_path,monkeypatch):
    from app.enterprise.security import Principal,PERMISSIONS
    from app.enterprise.store import DomainError
    from app.enterprise.commerce import IntegratedCommerce
    import httpx
    app=Application(Settings(runtime=tmp_path,mode='integrated')); p=Principal('x','customer',frozenset(PERMISSIONS['customer']),'fake')
    def fail(*args,**kwargs): raise httpx.ConnectError('offline')
    monkeypatch.setattr(httpx,'request',fail)
    with pytest.raises(DomainError,match='shared_api_unavailable'): app.commerce(p).search('咖啡')
    with pytest.raises(DomainError,match='shared_api_unavailable'): app.knowledge(p,'咖啡')
