"""第四轮P0评分器回归：Decimal数值等价、回答数值边界、结构化事实白名单、
expected_facts主体/来源绑定、必需引用与多轮指标统计。全部离线确定性检查。"""
from decimal import Decimal
import pytest
from app.enterprise.evaluation import (parse_decimal,reply_numbers,evidence_facts,
                                       score_case,summarize,turn_metrics,case_metrics)

def result(reply='完成',evidence=None,citations=None,complete=True,status='completed',gaps=None):
    return {'status':status,'complete':complete,'reply':reply,'evidence':evidence or [],
            'citations':citations or [],'gaps':gaps or [],'metrics':{'llm_calls':1,'tool_calls':1,'tokens':10,'elapsed_ms':5}}

def calc(result_value,operands,eid='t:c1'):
    return {'id':eid,'tool':'calculator','observed_at':'2026-12-08T00:00:00+00:00',
            'data':{'operation':'multiply','operands':operands,'result':result_value,'source':'decimal'}}

def facts(sku='COFFEE-LIGHT-10',amount='89.00',available=120,eid='t:f1'):
    return {'id':eid,'tool':'product_facts','observed_at':'2026-12-08T00:00:00+00:00',
            'data':{'sku':sku,'product_id':'coffee-light','amount':amount,'available':available,
                    'attributes':{'packs_per_box':10},'observed_at':'2026-12-08T00:00:00+00:00'}}

# ---------- 数值解析与等价 ----------
@pytest.mark.parametrize('raw,expected',[('8.9','8.90'),('267','267.00'),('¥267.00','267.00'),
    ('￥8.90','8.90'),('8.90元','8.90'),('267.00 CNY','267.00'),('1,267.00','1267.00'),('-8.90','-8.90'),('3','3')])
def test_parse_decimal_equivalence(raw,expected):
    assert parse_decimal(raw)==Decimal(expected)

@pytest.mark.parametrize('raw',[True,False,None,'','abc','NaN','Inf','-Infinity','1_000','12%',1.5,'8.9.0','1e3'])
def test_parse_decimal_rejects_invalid(raw):
    assert parse_decimal(raw) is None

def test_reply_numbers_boundaries():
    assert Decimal('8.90') in reply_numbers('平均每包8.90元/包')['values']
    assert Decimal('267.00') in reply_numbers('3 盒合计：89.00 × 3 = **267.00 元**')['values']
    for text in ['18.90元','8.901元','-8.90元','v8.90','SKU：COFFEE-LIGHT-10','2026-12-07 16:22观测']:
        assert Decimal('8.90') not in reply_numbers(text)['values'],text
        assert Decimal('10') not in reply_numbers('SKU：COFFEE-LIGHT-10')['values']
    assert Decimal('2026') not in reply_numbers('2026-12-07')['values']
    ambiguous=reply_numbers('折扣约8.90%')['ambiguous']
    assert any(parse_decimal(a)==Decimal('8.90') for a in ambiguous)
    assert Decimal('8.90') not in reply_numbers('折扣约8.90%')['values']
    range_view=reply_numbers('每包8-10元')
    assert Decimal('8') not in range_view['values'] and Decimal('10') not in range_view['values']

# ---------- v3误判修复：8.9≡8.90 ----------
def test_v3_numeric_equivalence_no_false_failure():
    r=result(reply='3 盒合计 267.00 元，平均每包 8.90 元/包',
             evidence=[calc('267',['89.00','3']),calc('8.9',['267.00','30'],'t:c2')])
    scored=score_case({'id':'S02-03','reference':{'expected_values':['267.00','8.90']}},r)
    assert scored['passed'],scored['reasons']
    assert all(f['in_evidence'] and f['in_reply'] for f in scored['fact_checks'])

def test_wrong_values_still_fail():
    r=result(reply='平均每包18.90元',evidence=[calc('18.9',['567.00','30'])])
    scored=score_case({'id':'x','reference':{'expected_values':['8.90']}},r)
    assert not scored['passed']
    assert 'fact_missing_in_evidence:8.90' in scored['reasons']

def test_ambiguous_reply_not_confirmed():
    r=result(reply='大约8.90%左右',evidence=[calc('8.9',['267.00','30'])])
    scored=score_case({'id':'x','reference':{'expected_values':['8.90']}},r)
    assert not scored['passed']
    assert any(x.startswith('fact_reply_unconfirmed') for x in scored['reasons'])
    assert scored.get('needs_human_review') is True

# ---------- 结构化事实白名单 ----------
def test_calculator_operands_are_not_facts():
    r=result(reply='单价89.00元',evidence=[calc('267',['89.00','3'])])
    scored=score_case({'id':'x','reference':{'expected_values':['89.00']}},r)
    assert 'fact_missing_in_evidence:89.00' in scored['reasons']

def test_search_items_cannot_prove_price():
    search={'id':'t:s1','tool':'product_search','observed_at':'2026-12-08T00:00:00+00:00',
            'data':{'items':[{'sku':'COFFEE-LIGHT-10','amount':'89.00','attributes':{'packs_per_box':10}}]}}
    records=evidence_facts([search])
    assert not any(x['kind']=='price' for x in records)
    assert any(x['kind']=='pack_spec' and x['value']==Decimal(10) for x in records)

def test_expected_facts_subject_binding():
    r=result(reply='89.00元',evidence=[facts(sku='TEA-PEACH-10',amount='89.00')])
    ref={'expected_facts':[{'value':'89.00','kind':'price','subject':'COFFEE-LIGHT-10'}]}
    scored=score_case({'id':'x','reference':ref},r)
    assert not scored['passed']
    assert 'fact_missing_in_evidence:89.00' in scored['reasons']

def test_expected_facts_source_tools_and_reply_optional():
    r=result(reply='合计267.00元，每包8.90元',evidence=[facts(),calc('267',['89.00','3'],'t:c1'),calc('8.9',['267.00','30'],'t:c2')])
    ref={'expected_facts':[
        {'value':'89.00','kind':'price','subject':'COFFEE-LIGHT-10','source_tools':['product_facts','purchase_quote','purchase_plan'],'reply_required':False},
        {'value':'267.00','source_tools':['calculator','purchase_quote','purchase_plan']},
        {'value':'8.90','source_tools':['calculator','purchase_quote','purchase_plan']}]}
    scored=score_case({'id':'S02-03','reference':ref},r)
    assert scored['passed'],scored['reasons']
    # 缺少可信商品来源时，仅calculator不得通过来源绑定校验。
    only_calc=result(reply='合计267.00元，每包8.90元',evidence=[calc('267',['89.00','3']),calc('8.9',['267.00','30'],'t:c2')])
    scored2=score_case({'id':'S02-03','reference':ref},only_calc)
    assert not scored2['passed']
    assert 'fact_missing_in_evidence:89.00' in scored2['reasons']

def test_wrong_field_kind_not_matched():
    r=result(reply='89.00',evidence=[facts()])
    ref={'expected_facts':[{'value':'89.00','kind':'stock','subject':'COFFEE-LIGHT-10'}]}
    assert not score_case({'id':'x','reference':ref},r)['passed']

# ---------- 必需引用 ----------
def knowledge(citation='coffee-brew@1#c1',eid='t:k1'):
    return {'id':eid,'tool':'knowledge_search','observed_at':'2026-12-08T00:00:00+00:00',
            'data':{'items':[{'document_id':'coffee-brew','version':1,'chunk_id':'c1','citation':citation,'text':'挂耳咖啡用热水冲泡。'}],
                    'trace':{'snapshot':'snap'}}}

def test_required_citation_missing_fails():
    r=result(reply='用热水冲泡。',evidence=[knowledge()],citations=[])
    scored=score_case({'id':'S05-01','reference':{'relevant_documents':['coffee-brew']}},r)
    assert not scored['passed']
    assert any(x.startswith('required_citation_missing') for x in scored['reasons'])
    assert scored['citation_required'] is True and scored['citation_missing']==['coffee-brew']
    ok=result(reply='用热水冲泡。',evidence=[knowledge()],citations=['coffee-brew@1#c1'])
    assert score_case({'id':'S05-01','reference':{'relevant_documents':['coffee-brew']}},ok)['passed']

def test_citation_coverage_denominator_not_fabricated():
    entries=[score_case({'id':'a','reference':{}},result()),
             score_case({'id':'b','reference':{'relevant_documents':['coffee-brew']}},result(evidence=[knowledge()],citations=[]))]
    summary=summarize(entries)
    assert summary['citation_coverage']=={'numerator':0,'denominator':1,'value':0.0}
    assert summarize([score_case({'id':'a','reference':{}},result())])['citation_coverage']['value'] is None

# ---------- 多轮指标 ----------
def test_turn_and_case_metrics():
    events=[{'type':'tool','name':'product_facts','status':'ok'},{'type':'tool','name':'calculator','status':'ok'},
            {'type':'tool','name':'finish','status':'ok'},{'type':'tool','name':'finish','status':'error','code':'x'}]
    t1=turn_metrics(result(),events)
    assert t1['business_tool_calls']==2 and t1['control_tool_calls']==2
    assert t1['tool_success']==3 and t1['tool_failure']==1
    t2=turn_metrics(result(status='failed',complete=False))
    totals=case_metrics([t2,t1])
    assert totals['llm_calls']==2 and totals['tokens']==20 and totals['elapsed_ms']==10
    assert totals['prior_turn_failures']==1
    assert totals['turns']==2 and totals['last_turn_status']=='completed'
    assert case_metrics([])['prior_turn_failures']==0
