"""协议流、外部预算、LangSmith脱敏及输出截断验证。"""
from types import SimpleNamespace as NS
import pytest
from app.llm.streaming import stream_completion,on_delta
from app.enterprise.external_budget import budget,reserve
from app.enterprise.settings import Settings
from app.enterprise.store import DomainError
from app.enterprise.application import Application
from app.enterprise.rag import HashEmbedding, RAG
from app.enterprise.security import Principal,PERMISSIONS
from app.llm.base import LLMDecision
from tests.enterprise.test_continuation import Scripted, task, tool, who

def test_streaming_native_tools_and_no_private_reasoning():
    chunks=[NS(id='r',usage=None,choices=[NS(finish_reason=None,delta=NS(content='你好',reasoning_content='private secret',tool_calls=None))]),NS(id='r',usage=None,choices=[NS(finish_reason=None,delta=NS(content=None,tool_calls=[NS(index=0,id='c',function=NS(name='calculator',arguments='{"values":'))]))]),NS(id='r',usage=NS(prompt_tokens=10,completion_tokens=5,total_tokens=15),choices=[NS(finish_reason='tool_calls',delta=NS(content=None,tool_calls=[NS(index=0,id=None,function=NS(name=None,arguments='["1","2"]}'))]))])]
    class Stream:
        def __enter__(self): return iter(chunks)
        def __exit__(self,*args): pass
    client=NS(chat=NS(completions=NS(create=lambda **kw:Stream())))
    received=[]; token=on_delta.set(received.append)
    try: r=stream_completion(client,{},1)
    finally: on_delta.reset(token)
    assert received==['你好']
    assert r.choices[0].message.tool_calls[0].function.arguments=='{"values":["1","2"]}'
    assert r.usage.total_tokens==15

def test_nested_external_budget_does_not_reset(tmp_path):
    settings=Settings(runtime=tmp_path,allow_paid=True)
    with budget(2,1000) as usage:
        reserve(settings,'a')
        with budget(100,10000): reserve(settings,'b')
        with pytest.raises(DomainError,match='external_budget_exhausted'): reserve(settings,'c')
        assert usage.calls==2

def test_truncated_model_never_marks_complete(tmp_path):
    class Truncated:
        def chat(self,*args): return LLMDecision(type='final',content='尚未完成',finish_reason='length')
    app=Application(Settings(runtime=tmp_path),Truncated());p=Principal('test','customer',frozenset(PERMISSIONS['customer']))
    sid=app.store.create('session',p.id,{'title':'test'})['id'];task=app.new_task(p,sid,'hello')
    result=app.run(p,task['id']); assert result['status']=='failed' and not result['complete']

def test_knowledge_answer_correction_uses_only_finish_and_keeps_citation(tmp_path):
    def complete_with_citation(messages, tools):
        assert [schema['name'] for schema in tools] == ['finish']
        evidence = next(m['result'] for m in messages if m['role'] == 'tool')
        hit = evidence['data']['items'][0]
        return tool('finish', {
            'answer': '冷藏浸泡四至六小时。',
            'answer_kind': 'business',
            'evidence_ids': [evidence['evidence_id']],
            'citations': [hit['citation']],
            'complete': True,
        }, 'finish-knowledge')

    app = Application(Settings(runtime=tmp_path), Scripted([
        tool('knowledge_search', {'query': '蜜桃冷泡茶需要冷藏浸泡多久？', 'document_id': 'tea-brew'}),
        LLMDecision(type='final', content='冷藏浸泡四至六小时。'),
        complete_with_citation,
    ]))
    principal = who()
    result = app.run(principal, task(app, principal, '蜜桃冷泡茶需要冷藏浸泡多久？'))
    assert result['complete'], result['gaps']
    assert result['metrics']['llm_calls'] == 3
    assert result['citations'] == [result['evidence'][0]['data']['items'][0]['citation']]

def test_knowledge_search_drops_weak_hits_and_scopes_explicit_sku(tmp_path):
    rag = RAG(tmp_path, HashEmbedding())
    entries = [
        ('2', 'tea', 'DEMO-TEA-PEACH', '蜜桃冷泡茶请加冷水冷藏浸泡四小时。'),
        ('3', 'tea', 'DEMO-TEA-PEACH', '蜜桃冷泡茶每包加500毫升冷水冷藏浸泡。'),
        ('11', 'cup', 'DEMO-THERMOS-500ML', '便携保温杯可以盛放冷水。'),
        ('7', None, None, '鞋类售后凭票办理。'),
    ]
    rag.build([{'id': identifier, 'title': identifier, 'version': 1, 'product_id': product,
                'skus': [sku] if sku else [], 'content': body, 'status': 'published',
                'verified': True, 'audience': 'public', 'source': 'synthetic://knowledge'}
               for identifier, product, sku, body in entries])

    def ids(query, **scope):
        return {item['document_id'] for item in rag.search(query, 'customer', **scope)['items']}

    assert ids('蜜桃冷泡茶需要冷藏浸泡多久？') == {'2', '3'}
    assert ids('DEMO-TEA-PEACH 和冷水有关的用法') == {'2', '3'}
    assert ids('用法', product_id='missing') == set()

def test_langsmith_upload_whitelist(tmp_path,monkeypatch):
    import langsmith
    sent=[]
    class Client:
        def __init__(self,**kwargs): pass
        def create_run(self,**kwargs): sent.append(kwargs)
    monkeypatch.setattr(langsmith,'Client',Client)
    app=Application(Settings(runtime=tmp_path,allow_upload=False)); app.publish_metrics('a'*32,{'reply':'private','status':'completed','metrics':{}})
    assert sent==[]
    app.settings.allow_upload=True;app.publish_metrics('a'*32,{'reply':'private','status':'completed','metrics':{'tokens':10},'evidence':[{'secret':'private'}]})
    assert 'private' not in str(sent)
    assert sent[0]['outputs']=={'status':'completed','metrics':{'tokens':10}}
