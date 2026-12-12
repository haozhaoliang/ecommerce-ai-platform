"""共享的 OpenAI-compatible LLM Provider。

三种计费模式复用本文件的协议适配和客户端调用逻辑，但凭据与服务地址由
各自子类严格选择，禁止 Token Plan、普通百炼和通用接口之间自动切换。
失败会向 Agent 抛出异常，不静默切换 Mock。
"""
from __future__ import annotations

import json
import time
from typing import Any

import httpx
from openai import OpenAI

from .base import LLMDecision, LLMProvider, ModelOutputError, ToolCall
from .. import config
from ..budget import remaining_timeout


class CompatibleLLMProvider(LLMProvider):
    """OpenAI-compatible 协议适配基类；不自行发现或回退凭据。"""

    def __init__(self, *, api_key: str, base_url: str, model: str,
                 provider_name: str, workspace_id: str = "",
                 trust_env: bool = True) -> None:
        if not api_key:
            raise RuntimeError(f"{provider_name} 未配置专用 API Key")
        if not base_url:
            raise RuntimeError(f"{provider_name} 未配置服务地址")
        if not model:
            raise RuntimeError(f"{provider_name} 未配置模型")
        self.provider_name = provider_name
        self.model = model
        # 项目级网络策略可显式覆盖Provider默认；Token Plan默认直连（trust_env=False），
        # 该配置已由用户真实调用验证可用，其余Provider默认信任环境代理以免破坏合法代理场景。
        self.trust_env = {"0": False, "1": True}.get(config.LLM_HTTP_TRUST_ENV, trust_env)
        # 显式httpx客户端随Provider创建一次并在close()释放；保留SSL证书验证，禁止SDK自动重试。
        self._http_client = httpx.Client(trust_env=self.trust_env, timeout=config.LLM_TIMEOUT_SECONDS)
        client_kwargs: dict[str, Any] = {
            "api_key": api_key,
            "base_url": base_url,
            "timeout": config.LLM_TIMEOUT_SECONDS,
            "max_retries": 0,
            "http_client": self._http_client,
        }
        # 普通百炼业务空间按接口约定通过请求头传递；未配置时不发送该头。
        if workspace_id:
            client_kwargs["default_headers"] = {"X-DashScope-WorkSpace": workspace_id}
        self.client = OpenAI(
            **client_kwargs,
        )

    def close(self) -> None:
        """显式释放HTTP连接池，避免每任务创建客户端后的连接泄漏。

        OpenAI客户端close()会连带关闭注入的httpx客户端；此处再按is_closed双保险，
        并兼容测试中替换掉的无close方法的假客户端。
        """
        close = getattr(self.client, "close", None)
        if close is not None:
            try:
                close()
            except Exception:
                pass
        if not self._http_client.is_closed:
            self._http_client.close()

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMDecision:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": _to_openai_messages(messages),
            "temperature": 0.2,
            "max_tokens": config.LLM_MAX_OUTPUT_TOKENS,
        }
        if tools:
            kwargs["tools"] = _to_openai_tools(tools)
            kwargs["tool_choice"] = "auto"
        started = time.monotonic()
        from .streaming import on_delta, stream_completion
        if on_delta.get() is not None:
            response = stream_completion(self.client, kwargs, remaining_timeout(config.LLM_TIMEOUT_SECONDS))
        else:
            response = self.client.chat.completions.create(
                **kwargs, timeout=remaining_timeout(config.LLM_TIMEOUT_SECONDS)
            )
        latency_ms = round((time.monotonic() - started) * 1000)
        message = response.choices[0].message
        finish_reason = getattr(response.choices[0], "finish_reason", None)
        usage = _usage(response)
        request_id = getattr(response, "id", None)
        if message.tool_calls:
            calls = []
            for call in message.tool_calls:
                try:
                    arguments = json.loads(call.function.arguments or "{}")
                except (TypeError, json.JSONDecodeError) as exc:
                    # 输出预算截断（finish_reason=length）会导致参数JSON不完整：
                    # 保留length语义交由Agent按model_output_truncated处理，不伪装成API故障。
                    if finish_reason == "length":
                        return LLMDecision(type="tool_call", tool_calls=[], request_id=request_id,
                                           finish_reason="length", usage=usage, latency_ms=latency_ms)
                    raise ModelOutputError(f"模型工具参数JSON无效: {type(exc).__name__}") from exc
                if not isinstance(arguments, dict):
                    if finish_reason == "length":
                        return LLMDecision(type="tool_call", tool_calls=[], request_id=request_id,
                                           finish_reason="length", usage=usage, latency_ms=latency_ms)
                    raise ModelOutputError("模型工具参数必须是JSON对象")
                calls.append(ToolCall(call.id, call.function.name, arguments))
            return LLMDecision(
                type="tool_call", tool_calls=calls, thought="选择结构化工具调用。",
                request_id=request_id, finish_reason=finish_reason,
                usage=usage, latency_ms=latency_ms,
            )
        return LLMDecision(type="final", content=message.content or "",
                           request_id=request_id, finish_reason=finish_reason,
                           usage=usage, latency_ms=latency_ms)


class TokenPlanProvider(CompatibleLLMProvider):
    """阿里云 Token Plan；只读取 Token Plan 专用密钥并使用固定端点。"""

    def __init__(self) -> None:
        if not config.DASHSCOPE_API_KEY:
            raise RuntimeError("token-plan 未配置 DASHSCOPE_API_KEY")
        super().__init__(
            api_key=config.DASHSCOPE_API_KEY,
            base_url=config.TOKEN_PLAN_BASE_URL,
            model=config.LLM_MODEL,
            provider_name="token-plan",
            trust_env=False,
        )


class OpenAICompatibleProvider(CompatibleLLMProvider):
    """显式通用兼容接口；只读取 LLM_API_KEY 与 LLM_BASE_URL。"""

    def __init__(self) -> None:
        if not config.LLM_API_KEY:
            raise RuntimeError("openai_compatible 未配置 LLM_API_KEY；当前LLM_PROVIDER=openai_compatible。Token Plan应配置DASHSCOPE_API_KEY并显式设置LLM_PROVIDER=token-plan；不发生自动回退")
        if not config.LLM_BASE_URL:
            raise RuntimeError("openai_compatible 未配置 LLM_BASE_URL")
        super().__init__(
            api_key=config.LLM_API_KEY,
            base_url=config.LLM_BASE_URL,
            model=config.LLM_MODEL,
            provider_name="openai_compatible",
        )


class DashScopeStandardProvider(CompatibleLLMProvider):
    """普通百炼接口；只读取普通百炼密钥，可选传递业务空间。"""

    def __init__(self) -> None:
        if not config.DASHSCOPE_STANDARD_API_KEY:
            raise RuntimeError("dashscope_standard 未配置 DASHSCOPE_STANDARD_API_KEY")
        super().__init__(
            api_key=config.DASHSCOPE_STANDARD_API_KEY,
            base_url=config.DASHSCOPE_STANDARD_BASE_URL,
            model=config.LLM_MODEL,
            provider_name="dashscope_standard",
            workspace_id=config.DASHSCOPE_WORKSPACE_ID,
        )


def _usage(response: Any) -> dict[str, int | None]:
    usage = getattr(response, "usage", None)
    return {
        "input_tokens": getattr(usage, "prompt_tokens", None),
        "output_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
    }


def _to_openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"type": "function", "function": {
        "name": tool["name"],
        "description": tool.get("description", ""),
        "parameters": tool.get("parameters", {"type": "object", "properties": {}}),
    }} for tool in tools]


def _to_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output = []
    for message in messages:
        role = message.get("role")
        if role in ("system", "user"):
            output.append({"role": role, "content": message.get("content") or ""})
        elif role == "assistant":
            item = {"role": "assistant", "content": message.get("content") or ""}
            if message.get("tool_calls"):
                item["tool_calls"] = [{"id": call["id"], "type": "function",
                                       "function": {"name": call["name"],
                                                    "arguments": json.dumps(call.get("input") or {}, ensure_ascii=False)}}
                                      for call in message["tool_calls"]]
            output.append(item)
        elif role == "tool":
            output.append({"role": "tool", "tool_call_id": message.get("tool_call_id"),
                           "content": json.dumps(message.get("result"), ensure_ascii=False)})
    return output
