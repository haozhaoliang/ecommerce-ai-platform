"""真实本地MCP连接测试，不调用任何外部模型或付费服务。"""
import os,subprocess,sys,socket,time
import pytest,httpx
from app.enterprise.settings import Settings
from app.enterprise.security import Principal,PERMISSIONS
from app.enterprise.mcp_bridge import call_sync,token_for
from app.enterprise.store import DomainError

def principal(): return Principal('mcp-test','customer',frozenset(PERMISSIONS['customer']))
def test_stdio_real_discovery_call_and_permission(tmp_path):
    settings=Settings(runtime=tmp_path); p=principal()
    found=call_sync(settings,p,operation='discover')
    assert found['tools'][0]['name']=='compare_purchase_options'
    r=call_sync(settings,p,arguments={'options':[{'name':'月度组合','amount':'365'},{'name':'超预算','amount':'530'}],'budget':'500'})
    assert r['data']['recommended']=='月度组合'
    with pytest.raises(DomainError): call_sync(settings,Principal('x','customer'),operation='discover')
    with pytest.raises(DomainError): call_sync(settings,p,arguments={'options':[{'name':'bad','amount':'NaN'}],'budget':'500'})

def test_streamable_http_real_transport(tmp_path,monkeypatch):
    settings=Settings(runtime=tmp_path); p=principal(); token_for(settings,p)
    with socket.socket() as sock: sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    monkeypatch.setenv('CS_MCP_PORT',str(port)); env={**os.environ,'CS_RUNTIME_DIR':str(tmp_path),'CS_MCP_PORT':str(port),'LLM_PROVIDER':'mock','CS_ALLOW_PAID_API':'0'}
    process=subprocess.Popen([sys.executable,'-m','app.enterprise.mcp_server','--http'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(80):
            try:
                r=httpx.get(f'http://127.0.0.1:{port}/mcp',timeout=.3)
                if r.status_code==401: break
            except httpx.HTTPError: pass
            time.sleep(.1)
        else: pytest.fail('MCP HTTP server did not start')
        assert call_sync(settings,p,transport='http',operation='discover')['tools']
        assert call_sync(settings,p,transport='http',arguments={'options':[{'name':'coffee','amount':'267'}],'budget':'500'})['data']['recommended']=='coffee'
    finally:
        process.terminate(); process.wait(timeout=10)
