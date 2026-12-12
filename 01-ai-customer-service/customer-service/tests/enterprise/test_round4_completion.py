"""第四轮P0业务完成保护回归：calculator不得单独支撑已验证业务完成、conversation与
自由文本不得绕过证据、用户给值纯数学可过、纠正上限、结构化facts来源校验。"""
import pytest
from app.enterprise.application import Application
from app.enterprise.settings import Settings
from app.llm.base import LLMDecision
from tests.enterprise.test_continuation import Scripted,who,tool,task,evidence_ids,finish_business,codes

def test_calculator_only_cannot_claim_verified_business(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        lambda m,t: tool('finish',{'answer':'合计267.00元','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':True,'gaps':[]},'bad'),
        lambda m,t: tool('finish',{'answer':'缺少商品来源证据，无法确认金额','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':False,'gaps':['unverified_calculation_input']},'f')]))
    p=who(); tid=task(app,p,'买三盒多少钱？'); result=app.run(p,tid)
    assert 'unverified_calculation_input' in codes(app,tid,p)
    assert result['status']=='completed' and result['complete'] is False

def test_user_given_pure_math_completes(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('calculator',{'operation':'multiply','values':['12.5','4']},'m1'),
        finish_business('12.5乘以4等于50。')]))
    p=who(); tid=task(app,p,'帮我计算 12.5 乘以 4'); result=app.run(p,tid)
    assert result['complete'] and result['answer_kind']=='business',result['gaps']

def test_cjk_user_quantity_completes(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('calculator',{'operation':'add','values':['3','5']},'m1'),
        finish_business('三加五等于8。')]))
    p=who(); tid=task(app,p,'三加五等于多少？'); result=app.run(p,tid)
    assert result['complete'],result['gaps']

def test_conversation_finish_cannot_bypass_currency_answer(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('finish',{'answer':'这款价格89.00元','answer_kind':'conversation','evidence_ids':[],'citations':[],'complete':True,'gaps':[]},'bad'),
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),
        finish_business('当前价格89.00元。')]))
    p=who(); tid=task(app,p,'这款多少钱？'); result=app.run(p,tid)
    assert 'business_answer_requires_evidence' in codes(app,tid,p)
    assert result['complete'] and result['answer_kind']=='business'

def test_free_text_currency_requires_correction_then_evidence(tmp_path):
    seen=[]
    def capture(messages,tools):
        seen.append(messages)
        return finish_business('当前价格89.00元。')(messages,tools)
    app=Application(Settings(runtime=tmp_path),Scripted([
        LLMDecision(type='final',content='这款每盒89.00元。'),
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),capture]))
    p=who(); tid=task(app,p,'这款多少钱？'); result=app.run(p,tid)
    assert result['complete'] and result['answer_kind']=='business'
    assert any(m.get('role')=='system' and 'Evidence' in m.get('content','') for m in seen[0])

def test_correction_limit_fails_without_burning_llm_budget(tmp_path):
    class Stubborn:
        calls=0
        def chat(self,messages,tools):
            self.calls+=1
            return LLMDecision(type='final',content='价格89.00元，库存120。')
    provider=Stubborn(); app=Application(Settings(runtime=tmp_path),provider)
    p=who(); tid=task(app,p,'多少钱？'); result=app.run(p,tid)
    assert result['status']=='failed' and result['complete'] is False
    assert 'correction_limit_exhausted' in result['gaps']
    assert provider.calls<=4

def test_greeting_and_clarification_still_complete(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([LLMDecision(type='final',content='你好！我可以帮你查询商品和知识。')]))
    p=who(); result=app.run(p,task(app,p,'你好'))
    assert result['status']=='completed' and result['complete'] and result['answer_kind']=='conversation'

def test_facts_claim_validates_kind_subject_and_source(tmp_path):
    def finish_with_facts(facts,answer='当前价格89.00元。'):
        def step(messages,tools):
            return tool('finish',{'answer':answer,'answer_kind':'business','evidence_ids':evidence_ids(messages),
                                  'citations':[],'complete':True,'gaps':[],'facts':facts},'f')
        return step
    good=[{'kind':'price','subject':'COFFEE-LIGHT-10','evidence_ids':None}]
    def good_step(messages,tools):
        ids=evidence_ids(messages)
        return tool('finish',{'answer':'当前价格89.00元。','answer_kind':'business','evidence_ids':ids,'citations':[],
                              'complete':True,'gaps':[],'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'89.00','evidence_ids':ids}]},'f')
    def bad_source(messages,tools):
        ids=evidence_ids(messages)
        return tool('finish',{'answer':'当前价格89.00元。','answer_kind':'business','evidence_ids':ids,'citations':[],
                              'complete':True,'gaps':[],'facts':[{'kind':'price','subject':'COFFEE-LIGHT-10','value':'50.00','evidence_ids':ids}]},'f')
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),good_step]))
    p=who(); result=app.run(p,task(app,p,'多少钱？'))
    assert result['complete'],result['gaps']
    # calculator证据不能支撑price类事实声明
    app2=Application(Settings(runtime=tmp_path),Scripted([
        tool('calculator',{'operation':'multiply','values':['12.5','4']},'m1'),bad_source,
        lambda m,t: tool('finish',{'answer':'无法确认','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['unsupported_fact_claim']},'f')]))
    tid2=task(app2,p,'12.5乘以4'); result2=app2.run(p,tid2)
    assert 'unsupported_fact_claim' in codes(app2,tid2,p)
    # subject不匹配同样拒绝
    app3=Application(Settings(runtime=tmp_path),Scripted([
        tool('product_facts',{'sku':'COFFEE-LIGHT-10'}),
        lambda m,t: tool('finish',{'answer':'89.00元','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],
                                   'complete':True,'gaps':[],'facts':[{'kind':'price','subject':'TEA-PEACH-10','value':'89.00','evidence_ids':evidence_ids(m)}]},'f'),
        lambda m,t: tool('finish',{'answer':'无法确认','answer_kind':'conversation','evidence_ids':[],'complete':False,'gaps':['unsupported_fact_claim']},'f')]))
    tid3=task(app3,p,'蜜桃茶多少钱？'); app3.run(p,tid3)
    assert 'unsupported_fact_claim' in codes(app3,tid3,p)

def test_incomplete_finish_not_blocked_by_operand_guard(tmp_path):
    app=Application(Settings(runtime=tmp_path),Scripted([
        tool('calculator',{'operation':'multiply','values':['89.00','3']},'m1'),
        lambda m,t: tool('finish',{'answer':'暂无法确认商品来源','answer_kind':'business','evidence_ids':evidence_ids(m),'citations':[],'complete':False,'gaps':['missing_product_source']},'f')]))
    p=who(); tid=task(app,p,'买三盒多少钱？'); result=app.run(p,tid)
    assert result['status']=='completed' and result['complete'] is False
    assert 'unverified_calculation_input' not in codes(app,tid,p)
