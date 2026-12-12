"""可选流式回调；由请求上下文绑定，不记录私有reasoning字段。"""
from contextvars import ContextVar
on_delta=ContextVar('llm_public_delta',default=None)

def stream_completion(client,kwargs,timeout):
    """消费原生兼容协议流并组装普通completion结构，保持旧Provider接口。"""
    from types import SimpleNamespace as NS
    callback=on_delta.get(); content=[]; calls={}; usage=None; request_id=None; finish=None
    with client.chat.completions.create(**kwargs,stream=True,stream_options={'include_usage':True},timeout=timeout) as stream:
        for chunk in stream:
            request_id=chunk.id or request_id
            if chunk.usage: usage=chunk.usage
            if not chunk.choices: continue
            choice=chunk.choices[0]; finish=choice.finish_reason or finish; delta=choice.delta
            if delta.content:
                content.append(delta.content)
                if callback: callback(delta.content)
            for part in delta.tool_calls or []:
                target=calls.setdefault(part.index,{'id':'','name':'','arguments':''})
                if part.id: target['id']+=part.id
                if part.function:
                    if part.function.name: target['name']+=part.function.name
                    if part.function.arguments: target['arguments']+=part.function.arguments
    tool_calls=[NS(id=v['id'],function=NS(name=v['name'],arguments=v['arguments'])) for _,v in sorted(calls.items())]
    return NS(id=request_id,usage=usage,choices=[NS(finish_reason=finish,message=NS(content=''.join(content),tool_calls=tool_calls))])
