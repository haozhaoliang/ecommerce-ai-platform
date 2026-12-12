"""保留改造前有效Provider计费隔离回归；不维护Legacy Agent对照。"""

from types import SimpleNamespace

import pytest

class _FakeOpenAI:
    """只记录客户端构造参数，不建立网络连接。"""

    calls = []

    def __init__(self, **kwargs):
        self.calls.append(kwargs)

def test_token_plan_uses_only_dedicated_key_and_fixed_endpoint(monkeypatch):
    from app import config
    from app.llm import openai_compatible_provider as provider_module
    monkeypatch.setattr(provider_module, "OpenAI", _FakeOpenAI)
    monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "")
    monkeypatch.setattr(config, "LLM_API_KEY", "generic-key-must-not-be-used")
    monkeypatch.setattr(config, "DASHSCOPE_STANDARD_API_KEY", "standard-key-must-not-be-used")
    with pytest.raises(RuntimeError, match="DASHSCOPE_API_KEY"):
        provider_module.TokenPlanProvider()

    _FakeOpenAI.calls.clear()
    monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "token-plan-key")
    provider_module.TokenPlanProvider()
    assert _FakeOpenAI.calls[-1]["api_key"] == "token-plan-key"
    assert _FakeOpenAI.calls[-1]["base_url"] == config.TOKEN_PLAN_BASE_URL
    assert "default_headers" not in _FakeOpenAI.calls[-1]

def test_openai_compatible_requires_explicit_key_and_base_url(monkeypatch):
    from app import config
    from app.llm import openai_compatible_provider as provider_module
    monkeypatch.setattr(provider_module, "OpenAI", _FakeOpenAI)
    monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "token-plan-key-must-not-be-used")
    monkeypatch.setattr(config, "DASHSCOPE_STANDARD_API_KEY", "standard-key-must-not-be-used")
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://explicit.example/v1")
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        provider_module.OpenAICompatibleProvider()

    monkeypatch.setattr(config, "LLM_API_KEY", "generic-key")
    monkeypatch.setattr(config, "LLM_BASE_URL", "")
    with pytest.raises(RuntimeError, match="LLM_BASE_URL"):
        provider_module.OpenAICompatibleProvider()

    _FakeOpenAI.calls.clear()
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://explicit.example/v1")
    provider_module.OpenAICompatibleProvider()
    assert _FakeOpenAI.calls[-1]["api_key"] == "generic-key"
    assert _FakeOpenAI.calls[-1]["base_url"] == "https://explicit.example/v1"

def test_dashscope_standard_uses_only_standard_key_and_optional_workspace(monkeypatch):
    from app import config
    from app.llm import openai_compatible_provider as provider_module
    monkeypatch.setattr(provider_module, "OpenAI", _FakeOpenAI)
    monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "token-plan-key-must-not-be-used")
    monkeypatch.setattr(config, "LLM_API_KEY", "generic-key-must-not-be-used")
    monkeypatch.setattr(config, "DASHSCOPE_STANDARD_API_KEY", "")
    monkeypatch.setattr(config, "DASHSCOPE_WORKSPACE_ID", "workspace-id")
    with pytest.raises(RuntimeError, match="DASHSCOPE_STANDARD_API_KEY"):
        provider_module.DashScopeStandardProvider()

    _FakeOpenAI.calls.clear()
    monkeypatch.setattr(config, "DASHSCOPE_STANDARD_API_KEY", "standard-key")
    provider_module.DashScopeStandardProvider()
    assert _FakeOpenAI.calls[-1]["api_key"] == "standard-key"
    assert _FakeOpenAI.calls[-1]["base_url"] == config.DASHSCOPE_STANDARD_BASE_URL
    assert _FakeOpenAI.calls[-1]["default_headers"] == {
        "X-DashScope-WorkSpace": "workspace-id"
    }

def test_real_provider_error_propagates_without_mock_fallback(monkeypatch):
    from app.llm import openai_compatible_provider as provider_module
    monkeypatch.setattr(provider_module, "OpenAI", _FakeOpenAI)
    provider = provider_module.CompatibleLLMProvider(
        api_key="test-key",
        base_url="https://explicit.example/v1",
        model="test-model",
        provider_name="test-provider",
    )

    class _FailingCompletions:
        def create(self, **kwargs):
            raise ConnectionError("offline-test")

    provider.client = SimpleNamespace(
        chat=SimpleNamespace(completions=_FailingCompletions())
    )
    with pytest.raises(ConnectionError, match="offline-test"):
        provider.chat([{"role": "user", "content": "hello"}], [])


# ---- 真实API接入修复轮（第三轮）：显式HTTPX客户端、生命周期与共享Provider缓存 ----

def test_token_plan_uses_explicit_direct_httpx_client(monkeypatch):
    """Token Plan直连采用已验证可用的显式httpx客户端：trust_env=False、有限超时、max_retries=0、保留SSL验证。"""
    import httpx
    from app import config
    from app.llm import openai_compatible_provider as provider_module
    monkeypatch.setattr(provider_module, "OpenAI", _FakeOpenAI)
    monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "token-plan-key")
    monkeypatch.setattr(config, "LLM_HTTP_TRUST_ENV", "")
    _FakeOpenAI.calls.clear()
    provider = provider_module.TokenPlanProvider()
    kwargs = _FakeOpenAI.calls[-1]
    http_client = kwargs["http_client"]
    assert isinstance(http_client, httpx.Client)
    assert http_client.trust_env is False
    assert kwargs["max_retries"] == 0
    assert kwargs["timeout"] == config.LLM_TIMEOUT_SECONDS
    # 未显式关闭SSL验证（httpx默认verify=True）
    assert "verify" not in kwargs or kwargs.get("verify") is not False
    # 生命周期：close()释放连接池，不泄漏
    assert http_client.is_closed is False
    provider.close()
    assert http_client.is_closed is True

def test_other_providers_keep_env_proxy_by_default_and_support_project_override(monkeypatch):
    """trust_env=False只是Token Plan直连默认；其他Provider保留合法代理场景，且项目级配置可显式覆盖。"""
    from app import config
    from app.llm import openai_compatible_provider as provider_module
    monkeypatch.setattr(provider_module, "OpenAI", _FakeOpenAI)
    monkeypatch.setattr(config, "DASHSCOPE_STANDARD_API_KEY", "standard-key")
    monkeypatch.setattr(config, "LLM_API_KEY", "generic-key")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://explicit.example/v1")
    monkeypatch.setattr(config, "DASHSCOPE_API_KEY", "token-plan-key")
    monkeypatch.setattr(config, "LLM_HTTP_TRUST_ENV", "")
    providers = []
    _FakeOpenAI.calls.clear()
    providers.append(provider_module.DashScopeStandardProvider())
    assert _FakeOpenAI.calls[-1]["http_client"].trust_env is True
    providers.append(provider_module.OpenAICompatibleProvider())
    assert _FakeOpenAI.calls[-1]["http_client"].trust_env is True
    # CS_LLM_HTTP_TRUST_ENV=1：Token Plan也可显式恢复环境变量信任
    monkeypatch.setattr(config, "LLM_HTTP_TRUST_ENV", "1")
    providers.append(provider_module.TokenPlanProvider())
    assert _FakeOpenAI.calls[-1]["http_client"].trust_env is True
    # CS_LLM_HTTP_TRUST_ENV=0：其他Provider也可显式直连
    monkeypatch.setattr(config, "LLM_HTTP_TRUST_ENV", "0")
    providers.append(provider_module.DashScopeStandardProvider())
    assert _FakeOpenAI.calls[-1]["http_client"].trust_env is False
    for provider in providers:
        provider.close()
    assert all(p._http_client.is_closed for p in providers)

def test_trust_env_flag_validation():
    """项目级网络配置只接受空/0/1，防止无效值静默生效。"""
    from app import config
    assert config._trust_env_flag("") == ""
    assert config._trust_env_flag("0") == "0"
    assert config._trust_env_flag("1") == "1"
    with pytest.raises(ValueError):
        config._trust_env_flag("yes")

def test_remote_embedding_uses_explicit_httpx_client_and_closes_it(tmp_path, monkeypatch):
    """Embedding客户端同样注入显式httpx客户端（默认信任环境代理，可用项目级配置改为直连），调用后关闭。"""
    import httpx
    from app import config
    from app.enterprise.settings import Settings
    from app.enterprise import rag as rag_module
    created = []
    class _FakeEmbeddingOpenAI:
        def __init__(self, **kwargs):
            created.append(kwargs)
            self.closed = False
        def close(self):
            self.closed = True
        @property
        def embeddings(self):
            outer = self
            class _E:
                def create(self, **kwargs):
                    from types import SimpleNamespace as NS
                    return NS(data=[NS(index=0, embedding=[0.1] + [0.0] * 1023)])
            return _E()
    monkeypatch.setattr("openai.OpenAI", _FakeEmbeddingOpenAI)
    monkeypatch.setattr(config, "LLM_HTTP_TRUST_ENV", "0")
    monkeypatch.setenv("CS_EMBEDDING_API_KEY", "embedding-key")
    settings = Settings(runtime=tmp_path, allow_paid=True, embedding_provider="dashscope")
    from app.enterprise.external_budget import budget
    with budget(10, 100000):
        rag_module.RemoteEmbedding(settings).embed(["测试文本"])
    assert isinstance(created[-1]["http_client"], httpx.Client)
    assert created[-1]["http_client"].trust_env is False
    assert created[-1]["max_retries"] == 0

def test_application_reuses_and_closes_shared_provider(tmp_path):
    """Application缓存共享Provider避免每次任务重复创建HTTP客户端；close()显式释放。"""
    from app.enterprise.application import Application
    from app.enterprise.settings import Settings
    from app.enterprise.security import Principal, PERMISSIONS
    app = Application(Settings(runtime=tmp_path))
    assert app._provider is None
    p = Principal("u-cache", "customer", frozenset(PERMISSIONS["customer"]))
    sid = app.store.create("session", p.id, {"title": "t1"})["id"]
    app.run(p, app.new_task(p, sid, "hello")["id"])
    first = app._provider
    assert first is not None
    app.run(p, app.new_task(p, sid, "hello again")["id"])
    assert app._provider is first
    closed = []
    first.close = lambda: closed.append(True)
    app.close()
    assert closed == [True]
    # provider_override由调用方持有，Application.close不得关闭
    class _Owned:
        def close(self): raise AssertionError("must not close override")
    app2 = Application(Settings(runtime=tmp_path / "b"), _Owned())
    app2.close()
