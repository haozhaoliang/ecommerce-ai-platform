"""Round6降耗回归：消息内工具结果字段级投影 + 回复范围Prompt契约。

基线长规划任务104856 Token中约45%消耗在"模型自加备选方案→finish金额守卫拒绝→
calculator纠正轮"，其余为每轮重发的完整工具JSON（description/category/source等
冗余散文）与用户未询问的knowledge_search正文。本文件锁定：
1) 投影只保留业务字段，完整Evidence仍由Agent状态保存（守卫不放松）；
2) bounded_tool_view按call_id→工具名映射投影，error反馈与未知工具正文不动；
3) 超预算omit兜底与最后一组保护仍然生效；
4) Prompt明确"只回答用户明确询问"，deliberative不附加未询问备选方案。
"""
from app.context import bounded_tool_view, project_tool_result
from app.enterprise.prompts import PROMPTS


def _facts_payload():
    return {'evidence_id': 't:c1', 'data': {
        'sku': 'COFFEE-LIGHT-10', 'product_id': 'p1', 'name': '浅烘焙挂耳咖啡',
        'amount': '89.00', 'available': 120, 'currency': 'CNY',
        'attributes': {'每盒包数': 10}, 'observed_at': '2026-12-09T00:00:00Z',
        'description': '产地埃塞俄比亚，风味柑橘与茉莉花，建议90度水温冲泡……' * 20,
        'category': '咖啡', 'source': 'synthetic', 'synthetic': True,
    }}


def test_projection_keeps_business_fields_only():
    """product_facts投影保留价格/库存/规格等业务字段，剔除description等散文。"""
    projected = project_tool_result('product_facts', _facts_payload()['data'])
    assert projected['amount'] == '89.00' and projected['available'] == 120
    assert projected['attributes'] == {'每盒包数': 10} and projected['sku'] == 'COFFEE-LIGHT-10'
    for key in ('description', 'category', 'source', 'synthetic'):
        assert key not in projected


def test_projection_plan_calculator_search():
    """quote/plan保留total/remaining/budget与行级unit_price/subtotal；calculator与search只留结构字段。"""
    plan = {'total': '592.00', 'remaining': '8.00', 'budget': '600.00', 'within_budget': True,
            'currency': 'CNY', 'narrative': '本方案综合考虑了办公室人群口味偏好……' * 30,
            'lines': [{'sku': 'COFFEE-LIGHT-10', 'name': '浅烘焙挂耳咖啡', 'quantity': 5,
                       'unit_price': '89.00', 'subtotal': '445.00', 'available': 120,
                       'description': '长文案' * 50}]}
    body = project_tool_result('purchase_plan', plan)
    assert body['total'] == '592.00' and body['remaining'] == '8.00' and body['budget'] == '600.00'
    assert body['lines'][0]['subtotal'] == '445.00' and 'description' not in body['lines'][0]
    assert 'narrative' not in body
    calc = project_tool_result('calculator', {'operation': 'multiply', 'operands': ['5', '89.00'], 'result': '445.00', 'explanation': '……'})
    assert calc == {'operation': 'multiply', 'operands': ['5', '89.00'], 'result': '445.00'}
    items = [{'sku': f'S{i}', 'name': f'n{i}', 'amount': '1.00', 'description': 'x' * 100} for i in range(9)]
    search = project_tool_result('product_search', {'items': items})
    assert len(search['items']) == 5 and 'amount' not in search['items'][0]
    assert project_tool_result('knowledge_search', {'items': [{'citation': 'k1', 'text': '正文'}]}) is None
    assert project_tool_result(None, {'x': 1}) is None


def test_bounded_view_projects_by_call_id_and_preserves_errors():
    """按assistant.tool_calls映射投影成功结果；error反馈与knowledge正文原样保留，不改原消息。"""
    messages = [
        {'role': 'system', 'content': 's'},
        {'role': 'user', 'content': 'u'},
        {'role': 'assistant', 'content': '', 'tool_calls': [
            {'id': 'c1', 'name': 'product_facts', 'input': {'sku': 'COFFEE-LIGHT-10'}},
            {'id': 'c2', 'name': 'product_facts', 'input': {'sku': 'BAD'}},
            {'id': 'c3', 'name': 'knowledge_search', 'input': {'query': '冲泡'}},
        ]},
        {'role': 'tool', 'tool_call_id': 'c1', 'result': _facts_payload()},
        {'role': 'tool', 'tool_call_id': 'c2', 'result': {'error': {'code': 'product_not_found', 'detail': '请核对SKU'}}},
        {'role': 'tool', 'tool_call_id': 'c3', 'result': {'evidence_id': 't:c3', 'data': {'items': [{'citation': 'k1', 'text': '冲泡知识正文' * 100}]}}},
    ]
    view = bounded_tool_view(messages)
    assert 'description' not in view[3]['result']['data']
    assert view[3]['result']['evidence_id'] == 't:c1'
    assert view[4]['result'] == messages[4]['result']  # error原样
    assert view[5]['result'] == messages[5]['result']  # 未知工具正文原样
    assert 'description' in messages[3]['result']['data']  # 原消息未被修改，完整数据仍在


def test_omit_fallback_and_last_group_protection():
    """投影后仍超预算时，最旧成功结果整条omit保留Evidence ID；最后一组工具结果保护。"""
    old = {'role': 'tool', 'tool_call_id': 'c0', 'result': {'evidence_id': 't:c0', 'data': {'blob': 'x' * 30000}}}
    messages = [
        {'role': 'system', 'content': 's'},
        {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'c0', 'name': 'custom_tool', 'input': {}}]},
        old,
        {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'c1', 'name': 'product_facts', 'input': {}}]},
        {'role': 'tool', 'tool_call_id': 'c1', 'result': _facts_payload()},
    ]
    view = bounded_tool_view(messages, max_chars=5000)
    assert view[2]['result'] == {'evidence_id': 't:c0', 'omitted': 'bounded_context'}
    assert view[4]['result']['data']['amount'] == '89.00'  # 最后一组保留投影业务字段


def test_prompt_scope_contract():
    """Prompt契约：只回答用户明确询问；deliberative不附加未询问的备选方案或扩展知识。"""
    assert '只回答用户明确询问' in PROMPTS['agent']
    assert '未核算的备选金额一律不写' in PROMPTS['agent']
    assert '只报告用户所问的方案与结论' in PROMPTS['deliberative']
