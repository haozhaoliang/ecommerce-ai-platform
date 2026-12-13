"""统一Tool Registry/Executor：Schema、权限、副作用、审计与Evidence边界。

工具不能提交owner或角色；所有权限由应用绑定的Principal验证。副作用只在本地事务提交。
"""
from dataclasses import dataclass
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
from .commerce import calculate,quote,number,purchasable_facts
from .store import DomainError,now

class Input(BaseModel): model_config=ConfigDict(extra='forbid')
class Query(Input): query:str=Field(min_length=1,max_length=1000)
class Product(Input): sku:str=Field(min_length=1,max_length=100)
class Calculator(Input):
    operation:Literal['add','subtract','multiply','divide','ratio','ceil_divide']
    values:list[str]=Field(min_length=1,max_length=100)
class Item(Input):
    sku:str=Field(min_length=1,max_length=100)
    quantity:int=Field(ge=1,le=10000,strict=True)
class Quote(Input):
    items:list[Item]=Field(min_length=1,max_length=30)
    budget:str|None=None
class SaveList(Quote):
    name:str=Field(min_length=1,max_length=100)
    identifier:str|None=None
    version:int|None=None
class Knowledge(Query):
    sku_code:str|None=Field(default=None,min_length=1,max_length=100,description='用户明确给出的准确SKU。无法确认时留空，不猜测；指定后只允许引用该SKU的知识。')
    enhancement:Literal['none','rewrite','multi_query','hyde']='none'
    document_id:str|None=None
    product_id:str|None=Field(default=None,description='已由商品工具确认的 product_id。已确认目标商品时填入，限制知识检索范围。')
class SaveMemory(Input):
    text:str=Field(min_length=1,max_length=1000)
    category:Literal['preference','profile']='preference'
    identifier:str|None=None
    version:int|None=None
class Identifier(Input):
    identifier:str=Field(min_length=1,max_length=100)
class Ticket(Input):
    summary:str=Field(min_length=1,max_length=3000)
class Plan(Input):
    goal:str=Field(min_length=1,max_length=1000)
    constraints:list[str]=Field(max_length=12)
    steps:list[str]=Field(min_length=1,max_length=12)
class FactClaim(Input):
    """可选结构化事实声明：kind决定可信工具来源，subject绑定商品主体。

    数值类kind必须携带具体value（Decimal文本），服务端与证据记录逐字段核对；
    knowledge/operation可省略value，按来源工具与主体校验。
    """
    kind:Literal['price','stock','pack_spec','amount','calculation','total','unit_price','quantity','knowledge','operation']=Field(description='price/stock/pack_spec绑定直接证据记录；quantity来自quote/plan/清单或calculator派生（如盒数×每盒包数）；total来自quote/plan总额；unit_price来自quote/plan或calculator派生；calculation/amount为calculator派生值；knowledge/operation非数值。')
    subject:str|None=Field(default=None,max_length=100)
    value:str|None=Field(default=None,max_length=60,description='数值事实值（Decimal文本如89.00）；price/stock/pack_spec/amount/calculation/total/unit_price/quantity必填；knowledge/operation可省略。')
    evidence_ids:list[str]=Field(min_length=1,max_length=30)
class Finish(Input):
    answer:str=Field(min_length=1,max_length=12000,description='最终回答正文；免责说明（运费/税费/价格时效等）写在这里。')
    # 模型必须显式声明回答类别：conversation仅限问候/澄清/通用对话；business必须携带有效Evidence。
    answer_kind:Literal['conversation','business']=Field(description='conversation仅问候/澄清/通用对话（含能力介绍，不断言具体事实值）；断言具体价格/库存/金额/商品事实/政策必须business。')
    evidence_ids:list[str]=Field(default_factory=list,max_length=30,description='本答案实际使用的Evidence ID（本任务工具结果或继承证据）。')
    citations:list[str]=Field(default_factory=list,max_length=20,description='只能来自本次引用的knowledge_search证据返回的citation字段；memory/商品等证据ID放evidence_ids，不是citation。')
    complete:bool=Field(default=True,description='complete=true仅当用户当前全部需求已被有效证据满足且gaps为空；存在未满足需求或缺失事实时必须complete=false并在gaps列出。')
    gaps:list[str]=Field(default_factory=list,max_length=20,description='仅列未满足的用户需求或缺失关键事实（此时complete必须false）。运费/税费/价格时效等免责说明写入answer，不是gaps；complete=true时必须为空。')
    facts:list[FactClaim]=Field(default_factory=list,max_length=20,description='业务数值事实声明，服务端逐条与证据核对。')
class Empty(Input): pass
class Group(Input):
    name:str=Field(min_length=1,max_length=100)
    skus:list[str]=Field(min_length=1,max_length=8)
    minimum_units:int=Field(ge=1,le=1000,strict=True)
    units_per_box_field:Literal['packs_per_box']='packs_per_box'
class PurchasePlan(Input):
    groups:list[Group]=Field(min_length=1,max_length=8)
    budget:str
class MCPInput(Input):
    operation:Literal['discover','call']='call'
    transport:Literal['stdio','http']='stdio'
    tool:Literal['compare_purchase_options']='compare_purchase_options'
    arguments:dict=Field(default_factory=dict)


def _compact_schema(node):
    """递归去除JSON Schema中的title字段（纯展示噪声），保留描述与校验约束。"""
    if isinstance(node,dict): return {k:_compact_schema(v) for k,v in node.items() if k!='title'}
    if isinstance(node,list): return [_compact_schema(v) for v in node]
    return node

@dataclass
class ToolSpec:
    name:str
    description:str
    model:type[BaseModel]
    permission:str
    effect:str='read'
    approval:bool=False

SPECS=[
 ToolSpec('product_search','按商品名称、类别、属性或需求发现商品，不需要客户提供SKU。',Query,'catalog.read'),
 ToolSpec('product_facts','读取SKU当前详情、价格、可售库存和观测时间。',Product,'catalog.read'),
 ToolSpec('calculator','Decimal计算金额、数量、比例、单位价格及向上取整数量。',Calculator,'chat'),
 ToolSpec('purchase_quote','重新读取每个SKU当前价格库存，核算商品总额和预算。',Quote,'catalog.read'),
 ToolSpec('purchase_plan','按模型提出的商品分组、候选SKU和最低包数求最低成本可行组合。',PurchasePlan,'catalog.read'),
 ToolSpec('knowledge_search','统一混合检索已发布授权知识，可按需改写、多查询或HyDE。',Knowledge,'knowledge.public'),
 ToolSpec('playbook_recall','召回员工已人工启用的客服程序流程，不作为价格或公共政策证据。',Query,'knowledge.internal'),
 ToolSpec('memory_recall','检索当前用户已确认的跨会话偏好。',Query,'memory.own'),
 ToolSpec('memory_save','用户明确要求长期记忆时提出保存/更新审批，不保存一次性约束。',SaveMemory,'memory.own','local_write',True),
 ToolSpec('memory_forget','遗忘当前用户明确要求删除的个人记忆。先召回确认对应ID。',Identifier,'memory.own','local_write'),
 ToolSpec('list_delete','删除当前用户指定的虚拟清单，不操作任何订单。',Identifier,'list.own','local_write'),
 ToolSpec('list_read','读取当前用户虚拟购买清单。',Empty,'list.own'),
 ToolSpec('list_save','保存或更新虚拟清单，不产生订单，不保存价格为可信动态事实。',SaveList,'list.own','local_write'),
 ToolSpec('ticket_create','主动转人工，登记当前用户问题，后续查看人工回复。',Ticket,'ticket.own','local_write'),
 ToolSpec('ticket_read','查询本人问题工单与人工回复。',Empty,'ticket.own'),
 ToolSpec('request_plan','复杂任务按需升级，记录目标、约束和公开待办，不输出私有推理。',Plan,'chat'),
 ToolSpec('finish','提交最终回答、证据ID、知识引用与完成状态。gaps仅记录未满足需求或缺失事实；免责说明写入answer；complete=true时gaps必须为空。',Finish,'chat'),
 ToolSpec('mcp_business','通过真实MCP服务发现/调用购买组合比较工具。',MCPInput,'catalog.read')]

class Registry:
    def __init__(self,app,principal): self.app,self.principal=app,principal; self.specs={s.name:s for s in SPECS}
    def schemas(self):
        # 权限过滤先于暴露；去除Pydantic自动title噪声，降低每轮工具Schema的Token开销。
        return [{'name':s.name,'description':s.description,'parameters':_compact_schema(s.model.model_json_schema())} for s in SPECS if s.permission in self.principal.permissions]
    def validate(self,name,args):
        spec=self.specs.get(name)
        if spec is None: raise DomainError('unknown_tool',422)
        self.principal.require(spec.permission)
        return spec,spec.model.model_validate(args).model_dump()
    def invoke(self,name,args,task,call_id,enhance=None,replay_chain=()):
        spec,args=self.validate(name,args); owner=self.principal.id
        def execute(conn=None):
            store=self.app.store; commerce=self.app.commerce(self.principal)
            if name=='product_search': return commerce.search(args['query'])
            if name=='product_facts': return commerce.facts(args['sku'])
            if name=='calculator': return calculate(**args)
            if name=='purchase_quote': return quote(commerce,**args)
            if name=='purchase_plan': return optimize(commerce,**args)
            if name=='knowledge_search': return self.app.knowledge(self.principal,**args,enhance=enhance)
            if name=='playbook_recall':
                from .rag import tokenize
                q=set(tokenize(args['query']))
                rows=[r for r in store.list('playbook',owner,staff=True) if r['data'].get('active')]
                rows.sort(key=lambda r:len(q&set(tokenize(r['data']['title']+' '+r['data']['content']))),reverse=True)
                return {'items':rows[:5],'scope':'employee_procedural','not_public_knowledge':True}
            if name=='memory_recall': return self.app.memory.recall_report(owner,args['query'])
            if name=='memory_save': return self.app.memory.put(owner,**args,conn=conn)
            if name in {'memory_forget','list_delete'}:
                kind='memory' if name=='memory_forget' else 'list'
                store.get(args['identifier'],owner,kind,conn=conn)
                conn.execute('DELETE FROM resources WHERE id=? AND owner=?',(args['identifier'],owner))
                return {'deleted':True,'kind':kind,'identifier':args['identifier']}
            if name=='list_read': return {'items':store.list('list',owner)}
            if name=='list_save':
                identifier=args.pop('identifier'); version=args.pop('version'); args.pop('budget',None)
                if identifier:
                    store.get(identifier,owner,'list',conn=conn)
                    if version is None: raise DomainError('version_required',422)
                    return store.update(identifier,owner,args,version,conn=conn)
                return store.create('list',owner,args,conn=conn)
            if name=='ticket_create': return store.create('ticket',owner,{'summary':args['summary'],'status':'open','replies':[],'transitions':[{'status':'open','at':now()}]},conn=conn)
            if name=='ticket_read': return {'items':store.list('ticket',owner)}
            if name in {'request_plan','finish'}: return args
            if name=='mcp_business':
                from .mcp_bridge import call_sync
                return call_sync(self.app.settings,self.principal,**args)
            raise DomainError('unknown_tool',422)
        if spec.effect=='local_write': result=self.app.store.once(owner,task+':'+call_id,name,args,execute,chain=replay_chain)
        else: result=execute()
        self._observe(task,owner,name,result)
        return result
    def _observe(self,task,owner,name,result):
        """把RAG检索与Memory读写过程写入本地执行事件，供Trace执行树展示；不上传外部。"""
        if task=='debug' or not isinstance(result,dict): return
        if name=='knowledge_search' and isinstance(result.get('trace'),dict):
            t=result['trace']
            self.app.store.event(task,owner,{'type':'rag','stage':'search','snapshot':t.get('snapshot'),'enhancement':t.get('enhancement'),'query_count':t.get('query_count'),'eligible_chunks':t.get('eligible_chunks'),'fusion':t.get('fusion'),'rerank':t.get('rerank'),'hits':len(result.get('items') or [])})
        elif name=='memory_recall':
            self.app.store.event(task,owner,{'type':'memory','action':'recall','strategy':result.get('recall_strategy'),'matches':len(result.get('items') or [])})
        elif name=='memory_save':
            self.app.store.event(task,owner,{'type':'memory','action':'save','identifier':result.get('id'),'version':result.get('version')})
        elif name=='memory_forget':
            self.app.store.event(task,owner,{'type':'memory','action':'forget','identifier':result.get('identifier')})

def optimize(commerce,groups,budget):
    """对模型给定的候选分组做有界整数DP；实际价格/包装/库存重新读取。"""
    from decimal import Decimal
    combined={}; facts={}; allocated={}; details=[]
    if number(budget)<0: raise DomainError('invalid_budget',422)
    for group in groups:
        target=group['minimum_units']; dp={0:(Decimal(0),{})}
        for sku in dict.fromkeys(group['skus']):
            if sku not in facts:
                facts[sku]=purchasable_facts(commerce,sku)
            fact=facts[sku]; raw_pack=number(fact['attributes'].get('packs_per_box',0))
            if raw_pack!=raw_pack.to_integral_value(): raise DomainError('invalid_pack_count',422)
            pack=int(raw_pack)
            if pack<=0: raise DomainError('pack_count_missing',422)
            available=min(fact['available']-allocated.get(sku,0),(target+pack-1)//pack)
            for _ in range(max(0,available)):
                updated=dict(dp)
                for units,(cost,items) in dp.items():
                    next_units=min(target,units+pack); next_cost=cost+number(fact['amount'])
                    if next_units not in updated or next_cost<updated[next_units][0]: updated[next_units]=(next_cost,{**items,sku:items.get(sku,0)+1})
                dp=updated
        if target not in dp: return {'feasible':False,'gap':'insufficient_stock','group':group['name']}
        _,items=dp[target]
        for sku,q in items.items(): combined[sku]=combined.get(sku,0)+q; allocated[sku]=allocated.get(sku,0)+q
        details.append({'group':group['name'],'minimum_units':target,'items':items})
    result=quote(commerce,[{'sku':s,'quantity':q} for s,q in combined.items()],budget)
    return {**result,'feasible':result['within_budget'] and result['in_stock'],'groups':details,'optimization_scope':'各组独立求最低成本；共享SKU按组顺序扣减库存，不保证重叠分组全局最优'}
