"""网关单元契约：只有认证中间件能够确定项目检索与记忆的命名空间。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'07-mcp-agent-platform'))
    from gateway.auth import AuthMiddleware
    from gateway.router import router
    backend=AsyncMock(return_value={'ok':True})
    app=FastAPI()
    app.include_router(router)
    app.state.mcp=SimpleNamespace(call_tool=backend)
    app.add_middleware(AuthMiddleware,projects={
        'customer-service':{'api_key':'local-fixture-a'},
        'writing-assistant':{'api_key':'local-fixture-b'},
    })
    return TestClient(app),backend


@pytest.mark.parametrize('service,tool',[('memory-service','recall_memory'),('rag-service','search_knowledge')])
def test_scope_comes_from_authenticated_project(endpoint,service,tool):
    client,backend=endpoint
    response=client.post('/api/tool/call',headers={'X-API-Key':'local-fixture-a'},
                         json={'service':service,'tool':tool,'arguments':{}})
    assert response.status_code==200
    backend.assert_awaited_once_with(service,tool,{'project_id':'customer-service'})


@pytest.mark.parametrize('service,tool',[('memory-service','recall_memory'),('rag-service','search_knowledge')])
def test_conflicting_scope_stops_before_dispatch(endpoint,service,tool):
    client,backend=endpoint
    response=client.post('/api/tool/call',headers={'X-API-Key':'local-fixture-a'},json={
        'service':service,'tool':tool,'arguments':{'project_id':'writing-assistant'},
    })
    assert response.status_code==403
    backend.assert_not_awaited()


def test_retains_matching_project_and_leaves_unscoped_arguments_alone(endpoint):
    client,backend=endpoint
    headers={'X-API-Key':'local-fixture-b'}
    response=client.post('/api/tool/call',headers=headers,json={
        'service':'memory-service','tool':'recall_memory',
        'arguments':{'project_id':'writing-assistant','session_id':'synthetic'},
    })
    assert response.status_code==200
    backend.assert_awaited_once_with('memory-service','recall_memory',{
        'project_id':'writing-assistant','session_id':'synthetic',
    })
    backend.reset_mock()
    response=client.post('/api/tool/call',headers=headers,json={
        'service':'prompt-hub','tool':'list_prompt_templates','arguments':{},
    })
    assert response.status_code==200
    backend.assert_awaited_once_with('prompt-hub','list_prompt_templates',{})


def test_anonymous_request_cannot_dispatch_tool(endpoint):
    client,backend=endpoint
    assert client.post('/api/tool/call',json={
        'service':'memory-service','tool':'recall_memory','arguments':{},
    }).status_code==401
    backend.assert_not_awaited()
