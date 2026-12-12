"""产品改进回归：同任务工具去重、失败可读回复、Trace输入输出、RAG/Memory事件、离线链路自检。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.enterprise.application import Application
from app.enterprise.commerce import IntegratedCommerce, quote
from app.enterprise.settings import Settings
from app.enterprise.prompts import failure_reply,FAILURE_TEXT
from app.enterprise.providers import make_provider
from app.enterprise.selfcheck import run_selfcheck
from app.enterprise.store import DomainError
from tests.enterprise.test_agent import Scripted,tool,finish_business,who,task


def test_interview_provider_uses_only_returned_knowledge(monkeypatch, tmp_path):
    monkeypatch.setenv('CS_INTERVIEW_OFFLINE', '1')
    provider = make_provider(Settings(runtime=tmp_path, provider='mock', allow_paid=False))
    user = {'role': 'user', 'content': '请根据已发布知识说明 OFFLINE-THERMOS-500ML 的容量。'}
    tools = [{'name': 'knowledge_search'}, {'name': 'finish'}]
    lookup, = provider.chat([user], tools).tool_calls
    assert lookup.name == 'knowledge_search'
    snippet = {'content': '这款合成演示保温杯的标注容量是 500 毫升。', 'citation': 'test@2#chunk',
               'skus': ['OFFLINE-THERMOS-500ML']}
    evidence = {'role': 'tool', 'tool_call_id': lookup.id,
                'result': {'evidence_id': 'task:evidence', 'data': {'items': [snippet]}}}
    finish, = provider.chat([user, evidence], tools).tool_calls
    assert finish.name == 'finish' and finish.input['citations'] == ['test@2#chunk']
    assert snippet['content'] in finish.input['answer']
    evidence['result']['data']['items'] = []
    missing, = provider.chat([user, evidence], tools).tool_calls
    assert missing.input['complete'] is False and missing.input['citations'] == []

def test_read_dedup_reuses_within_ttl(tmp_path):
    """相同只读调用复用缓存：事件标记reused，底层只执行一次，证据观测时间保留。"""
    provider=Scripted([tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'c1'),tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'c2'),finish_business('完成')])
    app=Application(Settings(runtime=tmp_path),provider); p=who(); tid=task(app,p)
    result=app.run(p,tid)
    assert result['status']=='completed'
    events=[e for e in app.store.events(tid,p.id) if e['type']=='tool']
    assert [e['status'] for e in events]==['ok','reused','ok']
    assert events[1]['reused_call_id']=='c1'
    e1,e2=[e for e in result['evidence'] if e['tool']=='product_facts']
    assert e1['data']==e2['data'] and e1['observed_at']==e2['observed_at']

def test_write_dedup_no_duplicate_side_effect(tmp_path):
    """相同local_write不同call_id不重复执行：只登记一张工单，第二次标记duplicate_suppressed。"""
    provider=Scripted([tool('ticket_create',{'summary':'重复登记测试'},'c1'),tool('ticket_create',{'summary':'重复登记测试'},'c2'),finish_business('已登记')])
    app=Application(Settings(runtime=tmp_path),provider); p=who(); tid=task(app,p)
    result=app.run(p,tid)
    assert result['status']=='completed'
    assert len(app.store.list('ticket',p.id))==1
    events=[e for e in app.store.events(tid,p.id) if e['type']=='tool' and e['name']=='ticket_create']
    assert events[1]['status']=='reused' and events[1]['output']['duplicate_suppressed'] is True

def test_failure_reply_is_human_readable(tmp_path):
    """失败任务回复为中文解释+错误码，不再是裸码拼接。"""
    app=Application(Settings(runtime=tmp_path),Scripted([])); p=who()
    result=app.run(p,task(app,p))
    assert result['status']=='failed' and result['gaps']==['model_api_failed']
    assert result['reply']==failure_reply('model_api_failed')
    assert '模型服务调用失败' in result['reply'] and 'model_api_failed' in result['reply']
    for code in FAILURE_TEXT: assert '（错误码：'+code+'）' in failure_reply(code)

def test_tool_events_carry_bounded_input_output(tmp_path):
    """工具事件携带输入输出供Trace执行树展示；超长输出截断为预览。"""
    provider=Scripted([tool('product_search',{'query':'咖啡'},'c1'),finish_business('完成')])
    app=Application(Settings(runtime=tmp_path),provider); p=who(); tid=task(app,p)
    app.run(p,tid)
    ev=[e for e in app.store.events(tid,p.id) if e['type']=='tool' and e['name']=='product_search'][0]
    assert ev['input']=={'query':'咖啡'} and ev['output']['items'] and ev['evidence_id']==tid+':c1'
    finish=[e for e in app.store.events(tid,p.id) if e['type']=='tool' and e['name']=='finish'][0]
    assert finish['input']['answer_kind']=='business'

def test_rag_and_memory_process_events(tmp_path):
    """knowledge_search/memory_recall写入rag/memory过程事件。"""
    provider=Scripted([tool('knowledge_search',{'query':'挂耳咖啡 冲泡'},'c1'),tool('memory_recall',{'query':'咖啡偏好'},'c2'),finish_business('完成')])
    app=Application(Settings(runtime=tmp_path),provider); p=who(); tid=task(app,p)
    app.run(p,tid)
    events=app.store.events(tid,p.id)
    rag=[e for e in events if e['type']=='rag'][0]
    assert rag['stage']=='search' and rag['query_count']==1 and rag['fusion']=='rrf' and 'hits' in rag
    mem=[e for e in events if e['type']=='memory'][0]
    assert mem['action']=='recall' and mem['strategy'] and mem['matches']==0

def test_llm_events_carry_purpose(tmp_path):
    provider=Scripted([finish_business('完成')])
    app=Application(Settings(runtime=tmp_path),provider); p=who(); tid=task(app,p)
    app.run(p,tid)
    llm=[e for e in app.store.events(tid,p.id) if e['type']=='llm'][0]
    assert llm['purpose']=='main'

def test_offline_selfcheck_full_chain(tmp_path):
    """链路自检：真实Agent图走完整脚本，含去重、RAG、守卫纠正与合法业务finish。"""
    app=Application(Settings(runtime=tmp_path)); p=who('dev','developer')
    tid=task(app,p,'离线链路自检：按用户给定数量3计算小计')
    result=run_selfcheck(app,p,tid)
    assert result['status']=='completed' and result['complete'] and result['answer_kind']=='business'
    events=app.store.events(tid,p.id)
    assert any(e['type']=='tool' and e['status']=='reused' for e in events)
    assert any(e['type']=='rag' for e in events)
    guard=[e for e in events if e['type']=='tool' and e['status']=='error']
    assert guard and guard[0]['code']=='business_answer_requires_evidence' and guard[0]['message']
    assert result['metrics']['tool_calls']==7
    assert '267' in result['reply'] and result['citations']

def test_paid_lifespan_attaches_cumulative_ledger(tmp_path,monkeypatch):
    """真实付费通道启动即挂载跨进程累计台账：落盘、env收紧上限、关闭时恢复挂载。"""
    from fastapi.testclient import TestClient
    from app.enterprise import api as api_module
    from app.enterprise import external_budget
    monkeypatch.setenv('LLM_PROVIDER','token-plan')
    monkeypatch.setenv('CS_ALLOW_PAID_API','1')
    monkeypatch.setenv('CS_RUNTIME_DIR',str(tmp_path))
    monkeypatch.setenv('CS_EXTERNAL_MAX_REQUESTS','7')
    monkeypatch.setenv('CS_EXTERNAL_MAX_ESTIMATED_TOKENS','50000')
    # 离线哑凭据：Provider实例化不发网络请求，仅验证启动挂载路径。
    monkeypatch.setattr('app.config.DASHSCOPE_API_KEY','offline-dummy-key')
    app=api_module.create_app()
    with TestClient(app) as client:
        assert client.get('/health').json()['provider']=='token-plan'
        ledger=external_budget._ledger
        assert ledger is not None
        snap=ledger.snapshot()
        assert snap['max_requests']==7 and snap['max_estimated_tokens']==50000
        assert (tmp_path/'external_budget.json').exists()
    assert external_budget._ledger is None

def test_mock_lifespan_has_no_ledger(tmp_path,monkeypatch):
    """离线mock通道不创建台账文件，也不挂载累计预算。"""
    from fastapi.testclient import TestClient
    from app.enterprise import api as api_module
    from app.enterprise import external_budget
    monkeypatch.setenv('LLM_PROVIDER','mock')
    monkeypatch.setenv('CS_ALLOW_PAID_API','0')
    monkeypatch.setenv('CS_RUNTIME_DIR',str(tmp_path))
    app=api_module.create_app()
    with TestClient(app) as client:
        assert client.get('/health').json()['provider']=='mock'
        assert external_budget._ledger is None
    assert not (tmp_path/'external_budget.json').exists()

def tea_catalog(settings, *, stock_age, price_age=0):
    """按共享端实际响应形状离线重放蜜桃茶售价和仓库观测。"""
    sku = 'DEMO-TEA-PEACH'
    catalog = IntegratedCommerce(settings, '')
    calls = []
    now = datetime.now(timezone.utc)

    def request(path):
        calls.append(path)
        if path.endswith('/effective-price'):
            return {'amount': '49.00', 'currency': 'CNY',
                    'observed_at': (now - timedelta(seconds=price_age)).isoformat()}
        if path.endswith('/availability'):
            return {'available': 55, 'locations': [{'available': 55, 'version': 1,
                    'observed_at': (now - timedelta(seconds=stock_age)).isoformat()}]}
        return {'sku_code': sku, 'name': '蜜桃味 12 包', 'attributes': {'packs_per_box': 12},
                'product': {'id': 'tea', 'description': '冷泡茶'}}

    catalog.request = request
    return sku, catalog, calls


def test_tea_facts_keep_fresh_price_and_hide_stale_stock(tmp_path):
    settings = Settings(runtime=tmp_path)
    sku, catalog, _ = tea_catalog(settings, stock_age=61)
    facts = catalog.facts(sku)
    assert facts['amount'] == '49.00'
    assert facts['available'] is None
    assert facts['inventory_error'] == 'stale_business_evidence'
    with pytest.raises(DomainError, match='stale_business_evidence'):
        quote(catalog, [{'sku': sku, 'quantity': 2}])


def test_tea_facts_still_enforce_price_and_stock_freshness(tmp_path):
    settings = Settings(runtime=tmp_path)
    sku, fresh, _ = tea_catalog(settings, stock_age=59)
    assert fresh.facts(sku)['available'] == 55
    sku, expired_price, _ = tea_catalog(settings, stock_age=0, price_age=61)
    with pytest.raises(DomainError, match='stale_business_evidence'):
        expired_price.facts(sku)


def test_tea_inquiry_retains_price_evidence_and_blocks_same_sku_retry(tmp_path):
    settings = Settings(runtime=tmp_path, mode='integrated', demo=False)
    sku, catalog, calls = tea_catalog(settings, stock_age=61)

    def finish(messages, tools):
        assert 'purchase_quote' not in {schema['name'] for schema in tools}
        evidence = next(m['result'] for m in messages if m['role'] == 'tool')['data']
        assert evidence['available'] is None
        assert evidence['inventory_error'] == 'stale_business_evidence'
        errors = [m['result']['error']['code'] for m in messages
                  if m['role'] == 'tool' and m['result'].get('error')]
        assert errors == ['inventory_unconfirmed', 'quote_not_requested']
        return finish_business('当前售价 ¥49.00，库存暂无法确认。', complete=False,
                               gaps=['inventory_unconfirmed'])(messages, tools)

    provider = Scripted([
        tool('product_facts', {'sku': sku}, 'first'),
        tool('product_facts', {'sku': sku}, 'retry'),
        tool('purchase_quote', {'items': [{'sku': sku, 'quantity': 2}]}, 'quote'),
        finish,
    ])
    app = Application(settings, provider)
    app.commerce = lambda principal: catalog
    p = who()
    tid = task(app, p, f'请查 SKU {sku} 当前的售价和可售库存。')
    result = app.run(p, tid)
    assert result['status'] == 'completed' and not result['complete'], result['gaps']
    assert '¥49.00，库存暂无法确认' in result['reply']
    assert len(calls) == 3
    assert [e['tool'] for e in result['evidence']] == ['product_facts']
