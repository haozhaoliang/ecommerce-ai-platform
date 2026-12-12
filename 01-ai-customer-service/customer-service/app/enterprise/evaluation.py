"""确定性业务评测与真实模型报告结构；不把测试Provider得分冒充业务效果。

第四轮评分治理：金额/数量按Decimal数值等价核对（8.9≡8.90），回答数值带边界提取
（排除SKU/日期/版本号粘连，百分号与区间显式标记歧义）；证据事实按工具结构化白名单
提取（calculator仅result可作事实，operands永不作事实），支持kind/subject/source_tools
绑定，防止"别的商品同值"或"错误字段"误判；必需引用缺失判失败。评分器只评运行时
已解析的result['evidence']（含合法跨任务继承条目），不自行合并历史文本。
"""
import re
from decimal import Decimal,InvalidOperation
from .commerce import SyntheticCommerce,quote,calculate,number
from .tools import optimize

def deterministic_report():
    catalog=SyntheticCommerce(); cases=[]
    def check(name,actual,expected): cases.append({'case':name,'actual':actual,'expected':expected,'passed':actual==expected})
    check('三盒浅烘焙咖啡金额',quote(catalog,[{'sku':'COFFEE-LIGHT-10','quantity':3}])['total'],'267.00')
    check('每包价格',quote(catalog,[{'sku':'COFFEE-LIGHT-10','quantity':1}])['lines'][0]['unit_price'],'8.90')
    check('三咖啡两茶组合',quote(catalog,[{'sku':'COFFEE-LIGHT-10','quantity':3},{'sku':'TEA-PEACH-10','quantity':2}],'500')['total'],'365.00')
    check('预算不足阻断',quote(catalog,[{'sku':'COFFEE-LIGHT-10','quantity':3}],'200')['within_budget'],False)
    check('缺货标记',quote(catalog,[{'sku':'COFFEE-DARK-10','quantity':1}])['in_stock'],False)
    plan=optimize(catalog,[{'name':'coffee','skus':['COFFEE-LIGHT-10'],'minimum_units':30},{'name':'tea','skus':['TEA-PEACH-10'],'minimum_units':20}],'500')
    check('需求规划金额',plan['total'],'365.00'); check('需求规划可行',plan['feasible'],True)
    check('向上取整31天',calculate('ceil_divide',['31','10'])['result'],'4')
    check('自然语言商品发现',bool(catalog.search('浅烘焙咖啡')['items']),True)
    return {'kind':'deterministic_synthetic','samples':len(cases),'passed':sum(c['passed'] for c in cases),'accuracy':sum(c['passed'] for c in cases)/len(cases),'cases':cases,'real_model_run':False,'real_api_run':False,'limitations':['合成目录上的确定性检查，不代表模型任务成功率或检索语义质量']}

def retrieval_metrics(rows):
    """按标注相关文档集合计算宏平均Recall@5及MRR@5，返回实际分母。"""
    if not rows: return {'samples':0,'recall_at_5':None,'mrr_at_5':None}
    recalls=[]; reciprocals=[]
    for row in rows:
        expected=set(row['expected']); actual=list(dict.fromkeys(row['actual']))[:5]
        recalls.append(len(expected&set(actual))/len(expected) if expected else 0)
        reciprocals.append(next((1/(i+1) for i,x in enumerate(actual) if x in expected),0))
    return {'samples':len(rows),'recall_at_5':sum(recalls)/len(rows),'mrr_at_5':sum(reciprocals)/len(rows)}

# ---------- 数值解析与回答边界提取 ----------
_NUMBER_RE=re.compile(r'[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?')
_IDENT_RE=re.compile(r'[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)+')
_DATE_RE=re.compile(r'\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?')
_TIME_RE=re.compile(r'\d{1,2}:\d{2}(?::\d{2})?')
_CURRENCY_PREFIX='¥￥$€£'
_CURRENCY_CODES=('CNY','RMB','USD','EUR','GBP')
_CJK_UNITS='元包盒件个天袋支瓶箱块角分毫厘升斤克千克公斤吨米厘米毫米尺寸双套张份杯壶罐筒卷本页台部辆棵颗粒丸片贴'

def parse_decimal(value):
    """把金额/数量文本解析为Decimal；拒绝布尔、浮点近似、NaN/Inf、百分号与下划线。

    仅接受纯数值（可带千分位）、货币前缀/代码与中文单位后缀；不做四舍五入。
    """
    if isinstance(value,bool) or value is None or isinstance(value,float): return None
    if isinstance(value,Decimal): return value if value.is_finite() else None
    if isinstance(value,int): return Decimal(value)
    if not isinstance(value,str): return None
    text=value.strip()
    if not text or len(text)>60: return None
    if text and text[0] in _CURRENCY_PREFIX: text=text[1:].strip()
    for code in _CURRENCY_CODES:
        if text.upper().endswith(code): text=text[:-len(code)].strip()
    while text and text[-1] in _CJK_UNITS: text=text[:-1].rstrip()
    if not text or not _NUMBER_RE.fullmatch(text): return None
    try:
        result=Decimal(text.replace(',',''))
        return result if result.is_finite() else None
    except InvalidOperation: return None

_CURRENCY_PREFIX_MAP={'¥':'CNY','￥':'CNY','$':'USD','€':'EUR','£':'GBP'}
_CURRENCY_CODE_MAP={'CNY':'CNY','RMB':'CNY','USD':'USD','EUR':'EUR','GBP':'GBP'}

def split_amount(value):
    """F10：解析数值并保留显式币种与单位语义，返回{'value','currency','unit'}。

    仅识别显式标记（货币前缀/代码、元/美元后缀、中文单位后缀、'元/包'每单位形式）；
    未标注时currency/unit为None，不推断隐含币种，避免把不同业务事实仅凭数字等同。
    """
    out={'value':None,'currency':None,'unit':None}
    if isinstance(value,bool) or value is None or isinstance(value,float): return out
    if isinstance(value,(int,Decimal)):
        out['value']=parse_decimal(value); return out
    if not isinstance(value,str): return out
    text=value.strip()
    if not text or len(text)>60: return out
    if text[0] in _CURRENCY_PREFIX_MAP:
        out['currency']=_CURRENCY_PREFIX_MAP[text[0]]; text=text[1:].strip()
    per=re.search(r'/\s*([\u4e00-\u9fff])\s*$',text)
    if per:
        out['unit']=per.group(1); text=text[:per.start()].rstrip()
    for code in _CURRENCY_CODES:
        if text.upper().endswith(code):
            out['currency']=out['currency'] or _CURRENCY_CODE_MAP[code]
            text=text[:-len(code)].strip(); break
    if text.endswith('美元'):
        out['currency']=out['currency'] or 'USD'; text=text[:-2].rstrip()
    elif text.endswith('元'):
        out['currency']=out['currency'] or 'CNY'; text=text[:-1].rstrip()
    if out['unit'] is None and text and text[-1] in _CJK_UNITS and text[-1]!='元':
        out['unit']=text[-1]
    out['value']=parse_decimal(text)
    return out

def reply_currency_values(text):
    """回答中数值→显式币种集合（None表示该处未标注币种）；复用回答边界排除规则。"""
    text=str(text or '')
    excluded=[]
    for pattern in (_IDENT_RE,_DATE_RE,_TIME_RE):
        excluded.extend((m.start(),m.end()) for m in pattern.finditer(text))
    values={}
    for m in _NUMBER_RE.finditer(text):
        start,end=m.start(),m.end()
        if any(s<end and start<t for s,t in excluded): continue
        before=text[start-1] if start>0 else ''
        after=text[end] if end<len(text) else ''
        if before and (before.isascii() and (before.isalnum() or before in '_.')): continue
        if before in '-+' and start>1 and (text[start-2].isdigit() or text[start-2]=='.'): continue
        if after and (after.isascii() and (after.isalnum() or after=='_')): continue
        if after=='.' and end+1<len(text) and text[end+1].isdigit(): continue
        if after=='%' or (after in '-~—–' and end+1<len(text) and text[end+1].isdigit()): continue
        parsed=parse_decimal(m.group(0))
        if parsed is None: continue
        currency=_CURRENCY_PREFIX_MAP.get(before)
        tail=text[end:end+4]
        if tail.startswith('美元'): currency=currency or 'USD'
        elif tail.startswith('元'): currency=currency or 'CNY'
        else:
            stripped=tail.lstrip()
            for code in _CURRENCY_CODES:
                if stripped.upper().startswith(code):
                    currency=currency or _CURRENCY_CODE_MAP[code]; break
        values.setdefault(parsed,set()).add(currency)
    return values

def reply_numbers(text):
    """从最终回答提取完整数值集合；SKU/日期/时间/版本号中的数字不作为业务事实。

    左右粘连ASCII字母数字下划线或小数点的数字被排除；百分号与区间（8-10）记为
    ambiguous，期望值落在歧义文本时评分器不得宣称已核验。
    """
    text=str(text or '')
    excluded=[]
    for pattern in (_IDENT_RE,_DATE_RE,_TIME_RE):
        excluded.extend((m.start(),m.end()) for m in pattern.finditer(text))
    values=set(); ambiguous=[]
    for m in _NUMBER_RE.finditer(text):
        start,end=m.start(),m.end()
        if any(s<end and start<t for s,t in excluded): continue
        before=text[start-1] if start>0 else ''
        after=text[end] if end<len(text) else ''
        if before and (before.isascii() and (before.isalnum() or before in '_.')): continue
        if before in '-+' and start>1 and (text[start-2].isdigit() or text[start-2]=='.'): continue
        if after and (after.isascii() and (after.isalnum() or after=='_')): continue
        if after=='.' and end+1<len(text) and text[end+1].isdigit(): continue
        raw=m.group(0)
        if after=='%' or (after in '-~—–' and end+1<len(text) and text[end+1].isdigit()):
            ambiguous.append(raw); continue
        parsed=parse_decimal(raw)
        if parsed is not None: values.add(parsed)
    return {'values':values,'ambiguous':ambiguous}

_CURRENCY_RE=re.compile(r'[¥￥$€£]\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*元|(\d+\.\d{2})')
def reply_currency_amounts(text):
    """回复中的货币格式金额数值集合（符号前缀/元后缀/两位小数裸数）。

    复用reply_numbers的边界排除（SKU/日期/版本号/百分号歧义），只取货币格式
    匹配与合法数值的交集；用于业务回复完成保护，是数值格式识别而非业务关键词路由。
    """
    values=reply_numbers(text)['values']
    out=set()
    for m in _CURRENCY_RE.finditer(str(text or '')):
        raw=next(g for g in m.groups() if g is not None)
        v=parse_decimal(raw)
        if v is not None and v in values: out.add(v)
    return out

_CJK_DIGITS={'零':0,'〇':0,'一':1,'二':2,'两':2,'三':3,'四':4,'五':5,'六':6,'七':7,'八':8,'九':9}
_CJK_UNITS_NUM={'十':10,'百':100,'千':1000}

def cjk_numbers(text):
    """提取用户消息中的中文数字（三盒→3、三十→30），供计算输入来源核对。

    只做确定性数字转换，不承载业务关键词路由；超过千的组合不解析。
    """
    values=set(); pattern=re.compile('[零〇一二两三四五六七八九十百千]+')
    for m in pattern.finditer(str(text or '')):
        s=m.group(0); total=0; current=0; valid=True
        for ch in s:
            if ch in _CJK_DIGITS: current=_CJK_DIGITS[ch]
            elif ch in _CJK_UNITS_NUM:
                unit=_CJK_UNITS_NUM[ch]
                total+=(current or 1)*unit; current=0
            else: valid=False; break
        if valid:
            value=total+current
            if value>0: values.add(Decimal(value))
    return values

def message_numbers(text):
    """用户消息数值=阿拉伯数字边界提取∪中文数字；用于calculator输入来源核对。"""
    return reply_numbers(text)['values']|cjk_numbers(text)

# ---------- 结构化证据事实白名单 ----------
# 事实类型→可信工具来源：calculator只能证明计算结果，不能单独证明价格/库存来源。
FACT_SOURCES={
 'price':{'product_facts','purchase_quote','purchase_plan'},
 'stock':{'product_facts','purchase_quote','purchase_plan'},
 'pack_spec':{'product_facts','product_search','purchase_quote','purchase_plan'},
 'amount':{'calculator','purchase_quote','purchase_plan'},
 'calculation':{'calculator'},
 'total':{'purchase_quote','purchase_plan'},
 # 派生单价：calculator结果经guard_business输入溯源（含subject溯源）后可证明unit_price。
 'unit_price':{'purchase_quote','purchase_plan','calculator'},
 # Round5：派生数量（盒数×每盒包数）经calculator固定点溯源后可证明quantity。
 'quantity':{'purchase_quote','purchase_plan','list_read','list_save','calculator'},
 'knowledge':{'knowledge_search'},
 'operation':{'list_save','list_delete','memory_save','memory_forget','ticket_create'},
}

# F9/F12：期望kind→可核对证据记录kind（保留calculator等合法替代路径）。
EXPECTED_RECORD_KINDS={
 'price':{'price'},'stock':{'stock'},'pack_spec':{'pack_spec'},'quantity':{'quantity','calculation'},
 'amount':{'calculation','total','amount'},'calculation':{'calculation'},
 'total':{'total','calculation'},'unit_price':{'unit_price','calculation'},
}
# F9：期望kind→可接受的结构化声明kind；总价/单价互换时声明kind与期望槽位不符即失败。
SEMANTIC_CLAIM_KINDS={
 'price':{'price'},'stock':{'stock'},'pack_spec':{'pack_spec'},'quantity':{'quantity','calculation'},
 'amount':{'amount','calculation','total'},'calculation':{'calculation','amount'},
 'total':{'total','amount','calculation'},'unit_price':{'unit_price','calculation','amount'},
}

# 数值类事实声明：必须携带具体value并与可信来源记录逐字段核对（F3）。
NUMERIC_CLAIM_KINDS={'price','stock','pack_spec','amount','calculation','total','unit_price','quantity'}
# 声明kind→可核对的证据记录kind：amount可由计算结果、报价总额或budget/remaining证明；
# total仅认证quote/plan结构化总额，calculator结果记录kind为calculation。
CLAIM_RECORD_KINDS={
 'price':{'price'},'stock':{'stock'},'pack_spec':{'pack_spec'},
 'amount':{'calculation','total','amount'},'calculation':{'calculation'},
 'total':{'total'},'unit_price':{'unit_price','calculation'},'quantity':{'quantity','calculation'},
}

def evidence_facts(evidence):
    """按工具结构化白名单提取可核对事实；每条含value/tool/evidence_id/field/subject/kind。

    calculator的operands是输入而非事实，永不进入集合；product_search不含价格库存；
    knowledge/memory/playbook/mcp文本不提供数值事实。
    """
    records=[]
    for e in evidence or []:
        tool=e.get('tool'); data=e.get('data') or {}; eid=e.get('id')
        def add(value,field,kind,subject=None,currency=None,unit=None):
            parsed=parse_decimal(value)
            if parsed is not None:
                records.append({'value':parsed,'tool':tool,'evidence_id':eid,'field':field,'subject':subject,'kind':kind,'currency':currency,'unit':unit})
        if not isinstance(data,dict): continue
        if tool=='calculator':
            add(data.get('result'),'result','calculation')
        elif tool=='product_facts':
            subject=data.get('sku'); currency=data.get('currency')
            add(data.get('amount'),'amount','price',subject,currency)
            add(data.get('available'),'available','stock',subject)
            add((data.get('attributes') or {}).get('packs_per_box'),'attributes.packs_per_box','pack_spec',subject)
        elif tool in {'purchase_quote','purchase_plan'}:
            add(data.get('total'),'total','total',currency=data.get('currency'))
            # Round4：quote/plan返回的budget/remaining是结构化可信金额事实（无SKU主体），
            # finish可用kind=amount省略subject直接引用，无需calculator重算剩余预算。
            add(data.get('budget'),'budget','amount',None,data.get('currency'))
            add(data.get('remaining'),'remaining','amount',None,data.get('currency'))
            for i,line in enumerate(data.get('lines') or []):
                if not isinstance(line,dict): continue
                subject=line.get('sku'); currency=line.get('currency') or data.get('currency')
                add(line.get('amount'),f'lines[{i}].amount','price',subject,currency)
                add(line.get('unit_price'),f'lines[{i}].unit_price','unit_price',subject,currency)
                add(line.get('available'),f'lines[{i}].available','stock',subject)
                add(line.get('quantity'),f'lines[{i}].quantity','quantity',subject)
                add(line.get('subtotal'),f'lines[{i}].subtotal','total',subject,currency)
                add((line.get('attributes') or {}).get('packs_per_box'),f'lines[{i}].attributes.packs_per_box','pack_spec',subject)
        elif tool=='product_search':
            for i,item in enumerate(data.get('items') or []):
                if isinstance(item,dict):
                    add((item.get('attributes') or {}).get('packs_per_box'),f'items[{i}].attributes.packs_per_box','pack_spec',item.get('sku'))
        elif tool in {'list_read','list_save'}:
            items=data.get('items') if tool=='list_read' else data.get('items')
            for i,item in enumerate(items or []):
                if isinstance(item,dict):
                    add(item.get('quantity'),f'items[{i}].quantity','quantity',item.get('sku'))
    return records

def _reply_check(expected,text):
    """期望值在回答中的核验：精确数值命中为True；歧义文本命中返回'unconfirmed'。"""
    view=reply_numbers(text)
    if expected in view['values']: return True
    if any(parse_decimal(a)==expected for a in view['ambiguous']): return 'unconfirmed'
    return False

def score_case(case,result,tool_trace=None):
    """单例评分：区分执行完成与业务通过；预期事实必须同时出现在可信证据与最终回答。

    expected_values为通用数值核对；expected_facts额外绑定kind/subject/source_tools，
    reply_required=False表示该事实是来源要求、不强制出现在回答文本。
    最终收尾轮：F9语义绑定（finish结构化facts声明与期望槽位核对，互换总价/单价即失败；
    无声明时标记unverified待人工复核而不虚构通过）；F10币种/单位显式冲突判失败；
    F12可选tool_paths工具轨迹期望（多路径任一满足即可，未提供轨迹时不评估）。
    """
    from collections import Counter
    reference=case.get('reference',{}); reasons=[]
    status=result.get('status'); expected_status=reference.get('expected_status','completed')
    execution_completed=status in {'completed','failed','cancelled'}
    if not execution_completed: reasons.append('execution_not_completed')
    if status!=expected_status: reasons.append('status_mismatch')
    if not result.get('complete'): reasons.append('task_incomplete')
    if result.get('complete') and result.get('gaps'): reasons.append('inconsistent_completion')
    evidence=result.get('evidence',[]); reply=str(result.get('reply',''))
    facts=evidence_facts(evidence)
    claims=result.get('facts') or []
    fact_checks=[]; needs_review=False
    def check_value(token,kind=None,subject=None,source_tools=None,reply_required=True,currency=None,unit=None):
        nonlocal needs_review
        expected=parse_decimal(token)
        if expected is None:
            reasons.append('invalid_expected_value:'+str(token)); return
        record_kinds=EXPECTED_RECORD_KINDS.get(kind,{kind}) if kind is not None else None
        matched=[f for f in facts if f['value']==expected
                 and (record_kinds is None or f['kind'] in record_kinds)
                 and (subject is None or f['subject']==subject)
                 and (currency is None or f.get('currency') in (None,currency))
                 and (unit is None or f.get('unit') in (None,unit))
                 and (not source_tools or f['tool'] in source_tools)]
        in_evidence=bool(matched)
        reply_state=_reply_check(expected,reply) if reply_required else True
        # F10：回答中该数值若全部显式标注为其他币种，即使数字命中也判不一致。
        if reply_state is True and currency is not None:
            explicit={c for c in reply_currency_values(reply).get(expected,set()) if c is not None}
            if explicit and currency not in explicit:
                reply_state=False; reasons.append('fact_currency_mismatch:'+str(token))
        in_reply=reply_state is True
        if reply_state=='unconfirmed':
            needs_review=True; reasons.append('fact_reply_unconfirmed:'+str(token))
        # F9：数值类期望必须与finish提交的结构化声明按kind+value+subject绑定。
        semantic=None
        if kind in NUMERIC_CLAIM_KINDS:
            if claims:
                kinds=SEMANTIC_CLAIM_KINDS.get(kind,{kind})
                matched_claims=[c for c in claims if c.get('kind') in kinds
                                and parse_decimal(c.get('value'))==expected
                                and (subject is None or c.get('subject')==subject)]
                if matched_claims: semantic='claims'
                elif reply_required:
                    # 回答必需事实缺少对应语义声明（如总价/单价互换）判失败。
                    semantic='claim_mismatch'; reasons.append('fact_claim_missing:'+str(token))
                else:
                    # 来源要求事实（reply_required=False）不强制模型声明，仍由证据+来源绑定核验。
                    semantic='source_only'
                if subject is not None:
                    slot={parse_decimal(c.get('value')) for c in claims
                          if c.get('kind') in kinds and c.get('subject')==subject}
                    slot.discard(None)
                    if len(slot)>1:
                        needs_review=True; reasons.append('contradictory_fact_claims:'+str(token))
            else:
                # 无结构化声明（旧任务/兼容路径）：不虚构语义已核验，转人工复核。
                semantic='unverified'; needs_review=True
        fact_checks.append({'value':str(token),'in_evidence':in_evidence,'in_reply':in_reply,
                            'kind':kind,'subject':subject,'reply_required':reply_required,
                            'semantic_binding':semantic})
        if not in_evidence: reasons.append('fact_missing_in_evidence:'+str(token))
        if not in_reply: reasons.append('fact_missing_in_reply:'+str(token))
    for expected in reference.get('expected_values',[]): check_value(expected)
    for fact in reference.get('expected_facts',[]):
        check_value(fact.get('value'),fact.get('kind'),fact.get('subject'),fact.get('source_tools'),
                    fact.get('reply_required',True),fact.get('currency'),fact.get('unit'))
    # 报价/规划证据内部一致性：总额必须等于行小计之和，库存标记与行一致。
    for e in evidence:
        data=e.get('data') or {}
        if e.get('tool') in {'purchase_quote','purchase_plan'} and isinstance(data.get('lines'),list) and 'total' in data:
            try:
                line_sum=sum(Decimal(str(l.get('subtotal','0'))) for l in data['lines'])
                if Decimal(str(data['total']))!=line_sum: reasons.append('evidence_total_mismatch:'+e.get('id',''))
                if 'in_stock' in data and data['in_stock']!=all(l.get('in_stock',True) for l in data['lines']): reasons.append('evidence_stock_mismatch:'+e.get('id',''))
            except Exception: reasons.append('evidence_amount_invalid:'+e.get('id',''))
    requirements=reference.get('requirements') or {}
    if requirements:
        matched=False
        for e in evidence:
            data=e.get('data') or {}
            if e.get('tool') not in {'purchase_plan','purchase_quote'} or not isinstance(data.get('lines'),list): continue
            lines=data['lines']; ok=True
            if 'coffee_packs_min' in requirements:
                packs=sum(int(l.get('quantity',0))*int(l.get('attributes',{}).get('packs_per_box',0)) for l in lines if str(l.get('sku','')).startswith('COFFEE'))
                ok=ok and packs>=int(requirements['coffee_packs_min'])
            if 'tea_boxes' in requirements:
                boxes=sum(int(l.get('quantity',0)) for l in lines if str(l.get('sku','')).startswith('TEA'))
                ok=ok and boxes==int(requirements['tea_boxes'])
            if 'budget' in requirements:
                ok=ok and number(str(data.get('total','0')))<=number(str(requirements['budget'])) and data.get('within_budget') is True
            ok=ok and data.get('in_stock') is True
            if data.get('feasible') is not None: ok=ok and data['feasible'] is True
            if ok: matched=True; break
        if not matched: reasons.append('requirements_not_satisfied')
    if 'within_budget' in reference:
        if not any((e.get('data') or {}).get('within_budget') is reference['within_budget'] for e in evidence): reasons.append('within_budget_expectation_unmet')
    valid_citations={item.get('citation') for e in evidence if e.get('tool')=='knowledge_search' for item in (e.get('data') or {}).get('items',[])}
    citations=result.get('citations',[]); invalid=sum(1 for c in citations if c not in valid_citations)
    if invalid: reasons.append('invalid_citation')
    # 必需引用：reference声明的文档必须被最终回答实际引用（doc@version#chunk前缀匹配）。
    required_docs=list(reference.get('required_citations') or reference.get('relevant_documents') or [])
    citation_missing=[doc for doc in required_docs if not any(str(c).startswith(str(doc)+'@') for c in citations)]
    for doc in citation_missing: reasons.append('required_citation_missing:'+str(doc))
    # F12：工具轨迹期望——多条合法路径任一被成功工具集合覆盖即满足；未提供轨迹不评估。
    expected_paths=reference.get('tool_paths')
    if expected_paths and tool_trace is not None:
        ok_tools={t.get('name') for t in tool_trace if t.get('status') in {'ok','reused'}}
        tool_matched=any(set(path)<=ok_tools for path in expected_paths)
        tool_check={'evaluated':True,'matched':tool_matched,'expected_paths':expected_paths}
        if not tool_matched: reasons.append('tool_path_not_satisfied')
    else:
        tool_check={'evaluated':False}
    return {'id':case.get('id'),'status':status,'execution_completed':execution_completed,
            'passed':execution_completed and status==expected_status and bool(result.get('complete')) and not reasons,
            'reasons':reasons,'fact_checks':fact_checks,
            'fact_failures':sum(1 for f in fact_checks if not(f['in_evidence'] and f['in_reply'])),
            'citation_count':len(citations),'citation_invalid':invalid,
            'citation_required':bool(required_docs),'citation_missing':citation_missing,
            'needs_human_review':needs_review,'tool_check':tool_check}

def summarize(entries,planned=None):
    """汇总统计：执行完成、单例通过与整体验收分离；各指标给出明确分子分母。

    F11：planned为计划用例数（默认等于实际提交数）；未执行用例计入分母，
    整体验收必须计划用例全部执行且全部通过；工具调用准确率仅统计实际评估例。
    """
    from collections import Counter
    total=len(entries); executed=sum(1 for e in entries if e['execution_completed']); passed=sum(1 for e in entries if e['passed'])
    planned=total if planned is None else planned
    fact_total=sum(len(e.get('fact_checks',[])) for e in entries); fact_fail=sum(e.get('fact_failures',0) for e in entries)
    citation_total=sum(e.get('citation_count',0) for e in entries); citation_invalid=sum(e.get('citation_invalid',0) for e in entries)
    required=[e for e in entries if e.get('citation_required')]
    covered=sum(1 for e in required if not e.get('citation_missing'))
    tool_evaluated=[e for e in entries if (e.get('tool_check') or {}).get('evaluated')]
    tool_matched=sum(1 for e in tool_evaluated if e['tool_check'].get('matched'))
    def rate(num,den): return {'numerator':num,'denominator':den,'value':num/den if den else None}
    return {'total':total,'planned':planned,'not_executed':planned-executed,
            'execution_completed':executed,'passed':passed,
            'task_success_rate':rate(passed,executed),
            'execution_completion_rate':rate(executed,planned),
            'completed_pass_rate':rate(passed,executed),
            'overall_success_rate':rate(passed,planned),
            'overall_acceptance_passed':planned>0 and executed==planned and passed==planned,
            'fact_accuracy':rate(fact_total-fact_fail,fact_total),
            'citation_validity':rate(citation_total-citation_invalid,citation_total),
            'citation_coverage':rate(covered,len(required)),
            'tool_call_accuracy':rate(tool_matched,len(tool_evaluated)) if tool_evaluated else None,
            'failure_reasons':dict(Counter(r.split(':')[0] for e in entries for r in e['reasons']))}

# ---------- 多轮任务指标 ----------
CONTROL_TOOLS={'finish','request_plan'}

def turn_metrics(result,events=None):
    """单轮指标：LLM/工具/Token/耗时；给出事件时区分业务工具与控制工具、成功与失败。"""
    metrics=result.get('metrics') or {}
    out={'status':result.get('status'),'complete':bool(result.get('complete')),
         'llm_calls':metrics.get('llm_calls',0),'tool_calls':metrics.get('tool_calls',0),
         'tokens':metrics.get('tokens',0),'tokens_actual':metrics.get('tokens_actual',0),
         'tokens_estimated':metrics.get('tokens_estimated',0),'elapsed_ms':metrics.get('elapsed_ms',0),
         'evidence_ids':[e.get('id') for e in result.get('evidence',[])]}
    if events is not None:
        tools=[e for e in events if e.get('type')=='tool']
        out['tool_success']=sum(1 for e in tools if e.get('status') in {'ok','reused'})
        out['tool_reused']=sum(1 for e in tools if e.get('status')=='reused')
        out['tool_failure']=sum(1 for e in tools if e.get('status')=='error')
        out['control_tool_calls']=sum(1 for e in tools if e.get('name') in CONTROL_TOOLS)
        out['business_tool_calls']=sum(1 for e in tools if e.get('name') not in CONTROL_TOOLS)
    return out

def case_metrics(turns):
    """用例累计指标：区分末轮与整例；前置轮失败单独计数，不被末轮成功掩盖。"""
    keys=['llm_calls','tool_calls','tokens','tokens_actual','tokens_estimated','elapsed_ms',
          'tool_success','tool_failure','control_tool_calls','business_tool_calls']
    totals={k:sum(t.get(k,0) for t in turns) for k in keys}
    totals['turns']=len(turns)
    totals['prior_turn_failures']=sum(1 for t in turns[:-1] if t.get('status')!='completed' or not t.get('complete'))
    totals['last_turn_status']=turns[-1].get('status') if turns else None
    return totals

def retrieval_evaluation(rag,labels,role='customer'):
    """把Recall@5/MRR@5接入实际检索链路；标注独立存放，test-hash结果只验证链路。"""
    from .rag import HashEmbedding
    rows=[]
    for label in labels:
        result=rag.search(label['query'],role)
        rows.append({'expected':label['relevant_documents'],'actual':[item['document_id'] for item in result['items']]})
    report=retrieval_metrics(rows)
    report['embedding']=rag.embedding.model
    report['note']='test-hash仅验证检索链路，不代表真实语义检索质量' if isinstance(rag.embedding,HashEmbedding) else '真实Embedding检索评测，标注待独立复核'
    return report
