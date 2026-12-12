"""唯一正式LangGraph Agent：Reactive-first、工具驱动规划、持久化审批恢复。

图节点只保存公开计划、工具消息和证据，不记录或展示模型私有思维链。
每次运行重新绑定认证身份；Checkpoint只存业务状态，不保存Bearer Token。
"""
from typing import TypedDict,Any
from datetime import datetime,timezone
import json,sqlite3,time,hashlib,re
from pydantic import ValidationError
from langgraph.graph import StateGraph,START,END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.types import interrupt,Command
from langsmith import tracing_context
from .tools import Registry
from .store import DomainError,now,encode
from .prompts import PROMPTS,ERROR_GUIDANCE,failure_reply
from ..budget import request_budget,remaining_timeout
from ..context import build_context,bounded_tool_view,bounded_evidence_view
from .. import config
from .evaluation import evidence_facts,message_numbers,parse_decimal,split_amount,reply_currency_amounts,FACT_SOURCES,NUMERIC_CLAIM_KINDS,CLAIM_RECORD_KINDS

def currency_amounts(text):
    """识别货币格式数值（¥89、89.00元、两位小数金额），用于无证据业务回答保护。

    只做数值格式识别，不是业务关键词表；非货币业务声明（如口头'有货'）无法
    确定性识别，记录为已知限制，由评测与人工复核兜底。
    """
    import re
    text=str(text or '')
    return bool(re.search(r'[¥￥$€£]\s*\d|\d+(?:\.\d+)?\s*元|\d+\.\d{2}',text))

# F8：非法业务finish的守卫错误码；与自由文本纠正共享state['corrections']上限，
# 防止两类纠正交替绕过计数烧满LLM预算。审批拒绝与普通工具错误不计入。
FINISH_GUARD_CODES={'business_answer_requires_evidence','business_evidence_requires_business_finish',
 'unknown_evidence','invalid_citation','expired_evidence_requery_required','evidence_permission_revoked',
 'unsupported_fact_claim','unverified_calculation_input','unverified_reply_amount','inconsistent_completion',
 'knowledge_withdrawn_or_changed','knowledge_version_changed','shared_sync_contract_invalid','inventory_unconfirmed'}

PURCHASE_TOOLS={'purchase_quote','purchase_plan'}

def direct_facts_inquiry(message):
    """识别直接询价和库存查询，带数量、总价或预算的请求仍可报价。"""
    return bool(re.search(r'售价|单价|价格|多少钱|库存|有货|\b(price|stock|availability)\b',message,re.I)
        and not re.search(r'报价|总价|总额|合计|预算|采购|买|\d+\s*(件|盒|包|箱|套|units?)|\b(quote|total|budget|buy)\b',message,re.I))


def error_payload(code,detail=None):
    """工具错误反馈：错误码之外必须携带可执行纠正指引与具体细节。

    v4真实失败表明仅返回抽象错误码时模型会原样重试直至预算耗尽；
    detail用于附带具体gaps内容或参数校验字段，帮助模型一次纠正。
    """
    message=ERROR_GUIDANCE.get(code,'请根据错误码检查工具输入、证据与完成状态后重试。')
    # Round5：finish聚合错误一次携带多处问题细节，400字符截断会丢失后续问题；放宽到900。
    if detail: message=message+' '+str(detail)[:900]
    return {'error':{'code':code,'message':message}}

def bounded_view(value,limit=2400):
    """有界结构化视图：Trace展示工具输入输出用；超长截断为预览，防止事件膨胀。"""
    text=encode(value)
    if len(text)<=limit: return value
    return {'truncated':True,'chars':len(text),'preview':text[:limit]}

def evidence_subjects(entry):
    """证据关联的商品主体集合（SKU/product_id），用于事实声明subject绑定。"""
    data=entry.get('data') or {}
    subjects={data.get('sku'),data.get('product_id')}
    for line in data.get('lines') or []:
        if isinstance(line,dict): subjects.add(line.get('sku'))
    for item in data.get('items') or []:
        if isinstance(item,dict): subjects.add(item.get('sku'))
    return {x for x in subjects if x}

class State(TypedDict,total=False):
    task:str
    owner:str
    session:str
    message:str
    mode:str
    route:str
    messages:list[dict]
    pending:list[dict]
    pending_index:int
    evidence:list[dict]
    plan:dict
    reply:str
    status:str
    llm_calls:int
    tool_calls:int
    tokens:int
    elapsed_ms:int
    complete:bool
    citations:list[str]
    gaps:list[str]
    facts:list[dict]
    answer_kind:str
    replay_chain:list[str]
    correction:bool
    corrections:int
    inherited:list[dict]
    inherited_blocked:list[dict]
    tokens_actual:int
    tokens_estimated:int
    tool_cache:dict

class Agent:
    def __init__(self,app,principal,provider):
        self.app,self.principal,self.provider=app,principal,provider
        self.registry=Registry(app,principal)
        self.connection=sqlite3.connect(app.settings.runtime/'checkpoints.sqlite',check_same_thread=False)
        saver=SqliteSaver(self.connection,serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
        graph=StateGraph(State)
        graph.add_node('model',self.model); graph.add_node('execute',self.execute)
        graph.add_edge(START,'model')
        # correction自环：有证据却自由文本结束时注入纠正提示，由LLM预算兜底防止无限循环。
        graph.add_conditional_edges('model',lambda s: END if s.get('status')!='running' else ('execute' if s.get('pending') else ('model' if s.get('correction') else END)),{'execute':'execute','model':'model',END:END})
        graph.add_conditional_edges('execute',lambda s: END if s.get('status')!='running' else ('execute' if s.get('pending_index',0)<len(s.get('pending',[])) else 'model'),{'execute':'execute','model':'model',END:END})
        self.graph=graph.compile(checkpointer=saver)
    def close(self): self.connection.close()
    def event(self,state,event):
        # 仅允许结构化安全事件：工具输入输出为本地业务数据，写入本地Trace供执行树展示
        # （LangSmith上传仍走publish_metrics白名单，不含输入输出）；对话全文与模型thought不写Trace。
        self.app.store.event(state['task'],self.principal.id,event)
    def check(self,state):
        if state['owner']!=self.principal.id: raise DomainError('forbidden',403)
        task=self.app.store.get(state['task'],self.principal.id,'task')
        if task['data'].get('cancel_requested'): raise DomainError('cancelled')
        remaining_timeout(self.app.settings.timeout)
        # Round5c：任务累计Token上限与外部每任务预算同源(max_tokens*2)；旧值max_tokens把
        # 历史输入重复累计与下一次输出预留混在同一上限，误杀合法多工具任务（离线自检7步、45天采购规划）。
        if state.get('tokens',0)>self.app.settings.max_tokens*2: raise DomainError('budget_exhausted')
    def call(self,state,messages,tools,purpose='main'):
        self.check(state)
        if state.get('llm_calls',0)>=self.app.settings.max_llm_calls: raise DomainError('llm_budget_exhausted')
        # Usage缺失时使用保守字符估计；每次请求都预留输出预算。
        # 输出预留与外部预算同源（config.LLM_MAX_OUTPUT_TOKENS），避免内外层不一致。
        estimate=(sum(len(encode(m).encode()) for m in messages)+len(encode(tools).encode()))//2+config.LLM_MAX_OUTPUT_TOKENS
        # Round5c：预检上限同样取max_tokens*2，与外部每任务Token预算一致；失控仍由
        # max_llm_calls/max_tool_calls/纠正上限/超时与外层累计硬台账多层兜底。
        if state.get('tokens',0)+estimate>self.app.settings.max_tokens*2: raise DomainError('context_token_budget_exhausted')
        started=time.monotonic(); state['llm_calls']=state.get('llm_calls',0)+1
        from ..llm.streaming import on_delta
        def emit(text):
            self.check(state)
            self.event(state,{'type':'delta','text':text})
        token=on_delta.set(emit)
        try: result=self.provider.chat(messages,tools)
        finally: on_delta.reset(token)
        usage=result.usage or {}; consumed=usage.get('total_tokens')
        actual=consumed if isinstance(consumed,int) and consumed>0 else None
        state['tokens']=state.get('tokens',0)+(actual if actual is not None else estimate)
        if actual is not None: state['tokens_actual']=state.get('tokens_actual',0)+actual
        else: state['tokens_estimated']=state.get('tokens_estimated',0)+estimate
        self.event(state,{'type':'llm','purpose':purpose,'call':state['llm_calls'],'latency_ms':round((time.monotonic()-started)*1000),'tokens':consumed,'estimated_tokens':estimate,'usage_estimated':not bool(consumed),'tool_names':[c.name if c.name in self.registry.specs else 'unknown_tool' for c in result.tool_calls]})
        if result.finish_reason=='length': raise DomainError('model_output_truncated')
        return result
    def model(self,state):
        try:
            self.check(state)
            # 有界上下文：超预算压缩最旧成功工具结果，完整Evidence仍由状态单独保存。
            base=bounded_tool_view(state['messages'])
            messages=list(base)
            # 工作状态是公开结构化数据，不以完整历史重复注入。
            extra={'route':state['route'],'plan':state.get('plan',{}),'evidence_ids':[e['id'] for e in state.get('evidence',[])]}
            inherited_view=bounded_evidence_view(state.get('inherited',[]))
            if inherited_view: extra['inherited_evidence']=inherited_view
            # F5：被过滤的继承证据只提示tool与失效原因，要求重查；不注入过期事实值。
            stale=[{'tool':h['tool'],'reason':h['reason']} for h in state.get('inherited_blocked',[])]
            if stale: extra['stale_evidence']=stale
            messages[0]={**messages[0],'content':messages[0]['content']+'\n工作状态：'+encode(extra)}
            if state['route']=='deliberative': messages[0]['content']+='\n'+PROMPTS['deliberative']
            evidence=state.get('evidence') or []
            knowledge_only=bool(evidence) and all(
                entry['tool']=='knowledge_search' and entry['data'].get('items') for entry in evidence
            )
            schemas=self.registry.schemas()
            if self.app.settings.mode=='integrated' and direct_facts_inquiry(state['message']):
                schemas=[schema for schema in schemas if schema['name'] not in PURCHASE_TOOLS]
            if knowledge_only and state.get('correction'):
                # 模型已给出知识答案，纠正轮只需提交结构化回答和引用，缩小工具参数上下文。
                schemas=[schema for schema in schemas if schema['name']=='finish']
            decision=self.call(state,messages,schemas)
            if decision.type=='tool_call' and decision.tool_calls:
                if len(decision.tool_calls)>8: raise DomainError('too_many_parallel_calls')
                pending=[{'id':c.id,'name':c.name,'input':c.input} for c in decision.tool_calls]
                if len({c['id'] for c in pending})!=len(pending): raise DomainError('duplicate_tool_call_id')
                return {**state,'messages':base+[{'role':'assistant','content':'','tool_calls':pending}],'pending':pending,'pending_index':0,'status':'running','correction':False}
            reply=(decision.content or '').strip()
            if not reply: raise DomainError('empty_model_response')
            if state.get('evidence') or currency_amounts(reply):
                # 已获取业务证据、或自由文本含货币格式数值时不允许直接结束；
                # 注入纠正提示要求先取证再finish。显式纠正上限防止烧满LLM预算。
                if state.get('corrections',0)>=2: return self.failure(state,'correction_limit_exhausted')
                prompt=PROMPTS['finish_required'] if state.get('evidence') else PROMPTS['evidence_required']
                if knowledge_only:
                    prompt+='此轮只调用一次finish。答案限一到两句，只引用能直接支持答案的知识片段。'
                return {**state,'messages':base+[{'role':'system','content':prompt}],'status':'running','correction':True,'corrections':state.get('corrections',0)+1,'pending':[]}
            return {**state,'messages':base,'reply':reply,'status':'completed','complete':True,'answer_kind':'conversation','pending':[],'gaps':[],'correction':False}
        except (DomainError,TimeoutError) as e:
            return self.failure(state,e.code if isinstance(e,DomainError) else 'deadline_exhausted')
        except Exception as e:
            # 记录异常类别供诊断（如APITimeoutError）；RuntimeError为本项目Provider
            # 受控安全消息（不含凭据/底层响应体），一并保留便于定位。
            from ..llm.base import ModelOutputError
            detail=type(e).__name__
            if isinstance(e,ModelOutputError): detail+=': '+str(e)[:120]
            return self.failure(state,'model_api_failed',detail=detail)
    def failure(self,state,code,detail=None):
        event={'type':'error','code':code}
        if detail: event['exception']=detail
        self.event(state,event)
        return {**state,'status':'cancelled' if code=='cancelled' else 'failed','complete':False,'reply':failure_reply(code),'gaps':[code],'correction':False,'pending':[]}
    def execute(self,state):
        call=state['pending'][state['pending_index']]
        try:
            self.check(state)
            if state.get('tool_calls',0)>=self.app.settings.max_tool_calls: return self.failure(state,'tool_budget_exhausted')
            spec,args=self.registry.validate(call['name'],call['input'])
            if call['name'] in PURCHASE_TOOLS:
                if self.app.settings.mode=='integrated' and direct_facts_inquiry(state['message']):
                    raise DomainError('quote_not_requested',422)
            if call['name'] in PURCHASE_TOOLS|{'product_facts'}:
                skus=[args['sku']] if call['name']=='product_facts' else (
                    [item['sku'] for item in args['items']] if call['name']=='purchase_quote'
                    else [sku for group in args['groups'] for sku in group['skus']])
                stale_skus={
                    e['data']['sku'].casefold() for e in state.get('evidence',[])
                    if e['tool']=='product_facts' and e['data'].get('inventory_error')
                }
                if any(sku.casefold() in stale_skus for sku in skus):
                    raise DomainError('inventory_unconfirmed',503)
            # Reactive独立调试模式不允许升级规划；Hybrid Auto保留模型自主升级。
            if call['name']=='request_plan' and state.get('mode')=='reactive': raise DomainError('plan_upgrade_not_allowed_in_reactive',422)
        except TimeoutError:
            # Round4：时间预算耗尽是任务级终态，不是工具输入错误；直接失败，避免误导模型重试。
            return self.failure(state,'deadline_exhausted')
        except (DomainError,ValidationError) as e:
            if isinstance(e,DomainError) and e.code=='cancelled': return self.failure(state,'cancelled')
            code=e.code if isinstance(e,DomainError) else 'invalid_tool_input'
            self.event(state,{'type':'tool','name':call['name'],'status':'error','code':code,'input':bounded_view(call['input'],1200),'message':ERROR_GUIDANCE.get(code,'请检查工具输入、证据与完成状态后重试。')})
            detail=str(e) if isinstance(e,ValidationError) else None
            return self.tool_result(state,call,error_payload(code,detail),error=True)
        # 同任务工具去重：相同(name,规范化args)的只读调用在时效内直接复用结果；
        # 相同local_write回放首次结果，不重复副作用、不重复审批。动态价格库存受live_ttl约束。
        cache=dict(state.get('tool_cache') or {}); fingerprint=None
        if call['name'] not in {'finish','request_plan','mcp_business'}:
            fingerprint=hashlib.sha256(encode([call['name'],args]).encode()).hexdigest()
            entry=cache.get(fingerprint)
            dynamic=call['name'] in {'product_facts','purchase_quote','purchase_plan'}
            if entry and (not dynamic or time.time()-entry['at']<=self.app.settings.live_ttl):
                result=entry['result']
                if spec.effect=='local_write': result={**result,'duplicate_suppressed':True}
                self.event(state,{'type':'tool','name':call['name'],'status':'reused','effect':spec.effect,'latency_ms':0,'input':bounded_view(args,1200),'output':bounded_view(result),'reused_call_id':entry['call_id']})
                updated=self.tool_result(state,call,result)
                # 复用结果保留原始观测时间，避免缓存变相延长动态证据时效。
                if updated['evidence'] and updated['evidence'][-1]['id']==state['task']+':'+call['id']:
                    updated['evidence'][-1]['observed_at']=entry['observed_at']
                return updated
        # interrupt不能被普通异常捕获；恢复时重新验证当前权限与输入。
        if spec.approval:
            decision=interrupt({'kind':'personal_memory_approval','tool':spec.name,'proposal':args,'message':'确认将此内容保存为你个人的跨会话记忆？'})
            if not isinstance(decision,dict) or decision.get('approved') is not True:
                return self.tool_result(state,call,error_payload('approval_rejected','用户未批准本次记忆保存，不得宣称已保存。'),error=True)
        started=time.monotonic()
        try:
            self.check(state)
            def enhance(mode,query):
                result=self.call(state,[{'role':'system','content':PROMPTS[mode]},{'role':'user','content':query}],[],purpose=mode)
                return json.loads(result.content or '')
            result=self.registry.invoke(call['name'],call['input'],state['task'],call['id'],enhance=enhance,replay_chain=state.get('replay_chain',[]))
            if call['name']=='finish':
                # 业务回答必须携带有效证据；有证据时不得以conversation类别声称完成。
                if result['answer_kind']=='business' and not result['evidence_ids']: raise DomainError('business_answer_requires_evidence',422)
                if result['answer_kind']=='conversation' and result['complete'] and state.get('evidence'): raise DomainError('business_evidence_requires_business_finish',422)
                if result['answer_kind']=='conversation' and result['complete'] and currency_amounts(result['answer']): raise DomainError('business_answer_requires_evidence',422)
                # Round5：finish校验一次聚合全部问题（引用/时效+事实声明+计算溯源+金额），
                # 避免逐个报错耗尽2次纠正机会；安全类错误（forbidden等）仍立即抛出。
                problems=[]
                try:
                    self.verify(state,result)
                except DomainError as e:
                    if e.code not in FINISH_GUARD_CODES: raise
                    problems.append((e.code,e.detail))
                partial_price=any(
                    e['id'] in result['evidence_ids'] and e['tool']=='product_facts'
                    and e['data'].get('inventory_error') for e in self.resolved_evidence(state).values()
                )
                if partial_price and result['complete'] and direct_facts_inquiry(state['message']) and re.search(
                    r'库存|有货|\b(stock|availability)\b',state['message'],re.I
                ):
                    problems.append(('inventory_unconfirmed',None))
                if result['answer_kind']=='business' and (result['complete'] or partial_price):
                    try:
                        self.guard_business(state,result)
                    except DomainError as e:
                        if e.code not in FINISH_GUARD_CODES: raise
                        problems.append((e.code,e.detail))
                if problems:
                    if len(problems)==1: raise DomainError(problems[0][0],422,detail=problems[0][1])
                    detail='共%d处问题，请一次性全部修正：'%len(problems)+'；'.join(d or ERROR_GUIDANCE.get(c,'') for c,d in problems)
                    raise DomainError(problems[0][0],422,detail=detail)
            updated=self.tool_result(state,call,result)
            if fingerprint:
                entry={'result':result,'at':time.time(),'observed_at':updated['evidence'][-1]['observed_at'],'call_id':call['id']}
                # 本地写成功后清空只读缓存，保证后续读取看到最新状态；写指纹保留防重复副作用。
                cache={fingerprint:entry} if spec.effect=='local_write' else {**cache,fingerprint:entry}
                if len(cache)>32:
                    for key in sorted(cache,key=lambda k:cache[k]['at'])[:len(cache)-32]: cache.pop(key)
                updated['tool_cache']=cache
            if call['name']=='request_plan':
                updated['plan']=result; updated['route']='deliberative'; self.event(state,{'type':'route','route':'deliberative','reason':'model_requested_plan'})
            if call['name']=='finish':
                updated.update(reply=result['answer'],status='completed',complete=result['complete'],citations=result['citations'],gaps=result['gaps'],facts=result.get('facts') or [],answer_kind=result['answer_kind'],correction=False)
                # 被引用的继承证据并入最终Evidence：保留原id/观测时间，标注来源与复用方式。
                inherited={e['id']:e for e in state.get('inherited',[])}
                present={e['id'] for e in updated.get('evidence',[])}
                for identifier in result['evidence_ids']:
                    if identifier in inherited and identifier not in present:
                        entry=inherited[identifier]
                        updated['evidence'].append({**entry,'inherited_from':entry.get('source_task'),'reuse':'cross_task_reference'})
                        present.add(identifier)
            self.event(state,{'type':'tool','name':call['name'],'status':'ok','effect':spec.effect,'latency_ms':round((time.monotonic()-started)*1000),'input':bounded_view(args,1200),'output':bounded_view(result),'evidence_id':updated['messages'][-1]['result'].get('evidence_id')})
            return updated
        except TimeoutError:
            return self.failure(state,'deadline_exhausted')
        except (DomainError,ValidationError,ValueError) as e:
            if isinstance(e,DomainError) and e.code=='cancelled': return self.failure(state,'cancelled')
            code=e.code if isinstance(e,DomainError) else 'tool_validation_or_timeout'
            self.event(state,{'type':'tool','name':call['name'],'status':'error','code':code,'input':bounded_view(call['input'],1200),'message':ERROR_GUIDANCE.get(code,'请检查工具输入、证据与完成状态后重试。')})
            # F8：非法业务finish与自由文本纠正共享同一纠正上限（跨恢复由Checkpoint保持）。
            detail=getattr(e,'detail',None)
            if code=='inconsistent_completion': detail='当前gaps：'+encode(call['input'].get('gaps') or [])
            if call['name']=='finish' and code in FINISH_GUARD_CODES:
                corrections=state.get('corrections',0)
                if corrections>=2: return self.failure(state,'correction_limit_exhausted')
                updated=self.tool_result(state,call,error_payload(code,detail),error=True)
                updated['corrections']=corrections+1
                return updated
            return self.tool_result(state,call,error_payload(code,detail),error=True)
        except Exception:
            self.event(state,{'type':'tool','name':call['name'],'status':'error','code':'tool_failed','input':bounded_view(call['input'],1200)})
            return self.tool_result(state,call,error_payload('tool_failed'),error=True)
    def tool_result(self,state,call,result,error=False):
        evidence=list(state.get('evidence',[])); identifier=state['task']+':'+call['id']
        # 只有真实记录进Evidence的工具结果才携带evidence_id；finish/request_plan与错误结果不产生证据。
        recorded=not error and call['name'] not in {'finish','request_plan'}
        if recorded:
            evidence=[e for e in evidence if e['id']!=identifier]
            evidence.append({'id':identifier,'tool':call['name'],'observed_at':now(),'data':result})
        # 错误结果把error暴露在消息顶层：有界上下文据此保护纠错反馈不被压缩，
        # 模型可直接读取可执行纠正指引；成功结果仍携带data与evidence_id。
        payload={'evidence_id':None,'error':(result or {}).get('error')} if error else {'evidence_id':identifier if recorded else None,'data':result}
        return {**state,'messages':state['messages']+[{'role':'tool','tool_call_id':call['id'],'result':payload}],'evidence':evidence,'pending_index':state['pending_index']+1,'tool_calls':state.get('tool_calls',0)+1}
    def resolved_evidence(self,state):
        """本任务证据∪合法继承证据（本任务优先）；继承条目保留原始id与观测时间。"""
        inherited={e['id']:e for e in state.get('inherited',[])}
        own={e['id']:e for e in state.get('evidence',[])}
        return {**inherited,**own}
    def guard_business(self,state,result):
        """业务完成保护：calculator输入溯源采用固定点，原始证据事实/用户消息数值
        为起点，仅当某计算的全部operand已可信时其结果才加入可信集合，禁止自证与
        循环证明；同时追踪每个可信数值的商品主体集合，派生值继承输入主体，供
        calculation/amount/unit_price声明的subject溯源校验。仅calculator证据不得
        单独宣称已验证的价格/库存业务完成。"""
        resolved=self.resolved_evidence(state)
        top=set(result['evidence_ids'])
        referenced=[resolved[i] for i in result['evidence_ids'] if i in resolved]
        # 原始输入集合：非calculator证据的结构化事实∪用户消息明确给值（无SKU主体）。
        origin={}
        for f in evidence_facts([e for e in referenced if e['tool']!='calculator']):
            origin.setdefault(f['value'],set()).add(f['subject'])
        for v in message_numbers(state.get('message','')):
            origin.setdefault(v,set())
        # Round4：用户已确认的个人记忆（memory_recall证据文本）中的数值视为用户给值，
        # 可作为calculator的operand（如记忆中的月预算）；记忆仍不得作为价格/库存等
        # 动态业务事实来源，且对应memory_recall证据必须列入顶层evidence_ids。
        for e in referenced:
            if e['tool']!='memory_recall': continue
            for item in (e.get('data') or {}).get('items') or []:
                text=((item.get('data') or {}).get('text') or '')
                for v in message_numbers(text):
                    origin.setdefault(v,set())
        trusted=set(origin)
        calcs=[e for e in referenced if e['tool']=='calculator']
        verified=set(); calc_subjects={}; progress=True
        while progress:
            progress=False
            for e in calcs:
                if e['id'] in verified: continue
                operands=[parse_decimal(o) for o in (e.get('data') or {}).get('operands',[])]
                if operands and all(v is not None and v in trusted for v in operands):
                    verified.add(e['id'])
                    # 派生值主体=各operand主体集合的交集（用户给值无主体，视为通用）；
                    # 避免多商品同规格值（如多款每盒10包）把计算结果错误归属到他品。
                    nonempty=[origin.get(v,set())-{None} for v in operands]
                    nonempty=[x for x in nonempty if x]
                    subjects=set.intersection(*nonempty) if nonempty else set()
                    calc_subjects[e['id']]=subjects
                    derived=parse_decimal((e.get('data') or {}).get('result'))
                    if derived is not None:
                        trusted.add(derived); origin.setdefault(derived,set()).update(subjects)
                    progress=True
        # Round5：聚合全部业务完成问题（逐条声明+计算溯源+回复金额）一次反馈，
        # 避免逐个报错耗尽2次纠正机会；错误码取首个问题，detail列出全部待修正项。
        problems=[]
        for claim in result.get('facts') or []:
            try:
                self.check_fact_claim(claim,top,resolved,calc_subjects)
            except DomainError as e:
                problems.append((e.code,e.detail))
        unverified=[e for e in calcs if e['id'] not in verified]
        if unverified:
            # 定位具体失败计算与不可信operand，模型才能一次纠正而不是盲目重试耗尽预算。
            parts=[]
            for e in unverified[:3]:
                ops=(e.get('data') or {}).get('operands',[])
                bad=[o for o in ops if parse_decimal(o) not in trusted]
                parts.append(e['id'].split(':')[-1]+' operands='+str(ops)+' 不可信输入='+str(bad))
            problems.append(('unverified_calculation_input','以下calculator证据的输入未全部溯源：'+'；'.join(parts)+'。operands必须来自原始证据事实或用户给值，且这些原始证据须同时列入顶层evidence_ids；请补充引用或移除该计算。'))
        # 回复货币金额完成保护：回复中出现的金额必须可溯源到证据事实、用户给值或
        # 已验证calculator结果；未声明facts的自由文本金额（备选合计、剩余预算等）
        # 同样不得无支撑完成（S03-01 v7真实失败：¥365.00口算无证据）。
        unsupported=sorted(v for v in reply_currency_amounts(result['answer']) if v not in trusted)
        if unsupported:
            problems.append(('unverified_reply_amount','回复中无证据支撑的金额：'+', '.join(str(v) for v in unsupported)+'。请先用calculator计算（operands来自证据事实或用户给值）并在evidence_ids引用计算证据，或从回复中移除这些金额。'))
        if problems:
            detail='共%d处问题，请一次性全部修正：'%len(problems)+'；'.join(d or ERROR_GUIDANCE.get(c,'') for c,d in problems)
            raise DomainError(problems[0][0],422,detail=detail)
    # calculator记录无SKU主体：仅派生类声明可携带subject，且必须溯源到计算输入主体。
    # Round5：派生包数（3盒×10包=30包）等quantity声明同样可溯源calculator输入主体。
    DERIVED_SUBJECT_KINDS={'calculation','amount','unit_price','quantity'}
    def check_fact_claim(self,claim,top,resolved,calc_subjects=None):
        """单条事实声明校验：引用必须⊆顶层evidence_ids且可解析；数值类kind必须
        携带具体value，与可信来源记录按value+subject+tool逐字段一致（Decimal数值
        等价，8.9≡8.90）；他品同值或无subject声明不得借用他品证据。calculator
        派生声明的subject按固定点输入主体溯源校验。失败时detail定位具体声明。"""
        kind=claim['kind']; ids=claim['evidence_ids']
        label=f"声明[{kind} subject={claim.get('subject') or '-'} value={claim.get('value') or '-'}]"
        if any(i not in top or i not in resolved for i in ids):
            raise DomainError('unsupported_fact_claim',422,detail=label+'：引用的Evidence ID未列入顶层evidence_ids或不存在。')
        entries=[resolved[i] for i in ids]
        allowed=FACT_SOURCES.get(kind,set())
        if kind in NUMERIC_CLAIM_KINDS:
            amount=split_amount(claim.get('value'))
            value=amount['value']
            if value is None:
                raise DomainError('unsupported_fact_claim',422,detail=label+'：数值类kind必须携带具体value（Decimal文本）。')
            records=[r for r in evidence_facts(entries) if r['kind'] in CLAIM_RECORD_KINDS[kind]]
            def subject_ok(r):
                if r['subject']==claim.get('subject'): return True
                return (r['subject'] is None and r['tool']=='calculator' and kind in self.DERIVED_SUBJECT_KINDS
                        and claim.get('subject') in (calc_subjects or {}).get(r['evidence_id'],set()))
            # F10：声明显式携带币种/单位时不得与证据记录冲突（证据未标注不视为冲突）。
            ok=any(r['value']==value and subject_ok(r) and r['tool'] in allowed
                   and (amount['currency'] is None or r.get('currency') in (None,amount['currency']))
                   and (amount['unit'] is None or r.get('unit') in (None,amount['unit'])) for r in records)
            if not ok:
                available=sorted({(r['kind'],r['subject'] or '-') for r in evidence_facts(entries)})[:8]
                raise DomainError('unsupported_fact_claim',422,detail=(
                    label+'与证据记录不匹配。引用证据可提供事实(kind/subject)：'+str(available)+'。'
                    '价格/库存/规格直接值来自product_facts/purchase_quote/purchase_plan；'
                    'calculator派生值（如每包单价=价格÷每盒包数、总包数=盒数×每盒包数）请先调用calculator，再用kind=calculation/amount/unit_price/quantity引用计算证据，subject须可溯源到计算输入的商品。'))
        else:
            ok=any(e['tool'] in allowed and (not claim.get('subject') or claim['subject'] in evidence_subjects(e)) for e in entries)
            if not ok:
                subjects=sorted(set().union(*(evidence_subjects(e) for e in entries)) if entries else set())
                # Round4：全部引用来源都不符时明确指出合法来源工具，避免模型误以为省略subject即可通过。
                if entries and all(e['tool'] not in allowed for e in entries):
                    raise DomainError('unsupported_fact_claim',422,detail=(
                        label+'：来源工具不符。kind='+kind+'只能来自'+str(sorted(allowed))+'，当前引用'
                        +str(sorted({e['tool'] for e in entries}))+'。个人记忆（memory_recall）不是公共知识证据：'
                        '企业政策请先knowledge_search再声明kind=knowledge；描述用户已确认偏好可直接写入answer'
                        '（引用memory_recall证据即可），不要为其声明knowledge事实。'))
                raise DomainError('unsupported_fact_claim',422,detail=(
                    label+'：subject不在证据主体'+str(subjects)+'中。'
                    'operation/knowledge声明可省略subject，或改用证据中实际存在的主体。'))
    def check_inherited_origin(self,e,ctx):
        """继承证据来源边界：会话与所有权必须与当前任务上下文一致。"""
        if e.get('source_session')!=ctx.get('session') or e.get('source_owner')!=ctx.get('owner'): raise DomainError('forbidden',403)
    def check_evidence_permission(self,e):
        """当前身份仍须具备该证据工具的功能权限；身份认证不替代具体功能授权。"""
        spec=self.registry.specs.get(e['tool'])
        if spec is None or spec.permission not in self.principal.permissions: raise DomainError('evidence_permission_revoked')
    def check_evidence_validity(self,e,window=None):
        """时效与知识版本校验；返回该证据提供的合法citation集合。

        Round5语义：window=None（默认）按live_ttl严格把关，用于继承证据入任务前
        过滤（sanitize_inherited）；verify收尾时传window=live_ttl+timeout——
        证据入任务时须新鲜，任务执行期间持续有效（受任务deadline约束）。
        真实模型每调用7-9s，多工具任务收尾时证据必然超过60s，旧语义导致
        "finish→过期→重查→再过期"死循环直至纠正耗尽。"""
        limit=self.app.settings.live_ttl if window is None else window
        citations=set()
        if e['tool'] in {'product_facts','purchase_quote','purchase_plan'}:
            facts=e['data'].get('lines',[e['data']])
            timestamps=[e['observed_at']]+[f['observed_at'] for f in facts if f.get('observed_at')]
            for stamp in timestamps:
                dt=datetime.fromisoformat(stamp); dt=dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
                age=(datetime.now(timezone.utc)-dt).total_seconds()
                if not -5<=age<=limit: raise DomainError('expired_evidence_requery_required')
        if e['tool']=='knowledge_search':
            if self.app.settings.mode=='integrated':
                authoritative=self.app.commerce(self.principal).request('/api/commerce-flow/knowledge/snapshot')
                if authoritative.get('complete') is not True: raise DomainError('shared_sync_contract_invalid')
                current_docs={d['id']:d for d in authoritative.get('documents',[]) if d.get('status')=='published' and d.get('verified') is True}
                if any(r['document_id'] not in current_docs or r['version']!=current_docs[r['document_id']]['version'] for r in e['data']['items']): raise DomainError('knowledge_withdrawn_or_changed')
            current=self.app.rag_for(self.principal)._load()[0]['id']
            if current!=e['data']['trace']['snapshot']: raise DomainError('knowledge_version_changed')
            citations.update(r['citation'] for r in e['data']['items'])
        return citations
    def sanitize_inherited(self,entries,ctx):
        """F5：继承Evidence注入模型上下文前的安全过滤，与verify共用同一套校验。

        失效条目降级为只含id/tool/reason的提示（不含事实值），有效条目原样保留；
        新任务注入前与审批恢复时各执行一次，不永久信任存档状态。"""
        valid=[]; blocked=[]
        for e in entries:
            try:
                self.check_inherited_origin(e,ctx)
                self.check_evidence_permission(e)
                self.check_evidence_validity(e)
                valid.append(e)
            except DomainError as err:
                blocked.append({'id':e.get('id'),'tool':e.get('tool'),'reason':err.code})
        return valid,blocked
    def verify(self,state,report):
        """只验证可确定的来源/时效/引用；自由文本语义由真实评测另行验证。

        注入前已被过滤的继承证据按具体失效原因拒绝（先于unknown_evidence），
        保证模型引用失效证据时得到可操作的错误语义。"""
        evidence=self.resolved_evidence(state)
        blocked={h['id']:h['reason'] for h in state.get('inherited_blocked',[])}
        for identifier in report['evidence_ids']:
            if identifier in blocked:
                reason=blocked[identifier]
                raise DomainError(reason,403 if reason=='forbidden' else 409)
        if any(i not in evidence for i in report['evidence_ids']): raise DomainError('unknown_evidence')
        own={e['id'] for e in state.get('evidence',[])}
        citations=set()
        for identifier in report['evidence_ids']:
            e=evidence[identifier]
            if identifier not in own:
                self.check_inherited_origin(e,state)
                self.check_evidence_permission(e)
            citations|=self.check_evidence_validity(e,window=self.app.settings.live_ttl+self.app.settings.timeout)
        bad=[c for c in report['citations'] if c not in citations]
        if bad:
            raise DomainError('invalid_citation',422,detail='非法citation：'+str(bad[:5])+'。citation只能来自本次引用的knowledge_search证据返回的citation字段（当前合法：'+str(sorted(citations)[:8])+'）；memory_recall等证据ID不是citation，请放入evidence_ids。')
        if report['complete'] and report['gaps']: raise DomainError('inconsistent_completion')
    def run(self,task_id,resume=None):
        store=self.app.store; task=store.get(task_id,self.principal.id,'task'); data=task['data']
        # 已请求取消的任务不得被恢复或重新运行覆盖；不触发Provider与副作用。
        if data.get('cancel_requested'):
            return self.persist(task_id,{**data,'task':task_id,'status':'cancelled','complete':False,'reply':'本次执行未完成：cancelled','gaps':['cancelled'],'messages':[],'evidence':[]})
        cfg={'configurable':{'thread_id':task_id},'recursion_limit':100}
        # 任务级时限：默认settings.timeout（120s）；服务端可为特定任务设置更长总时限（≤300s）；
        # 单次调用剩余时间同样受settings.timeout上限约束。
        deadline=self.app.settings.timeout
        try: override=float(data.get('deadline_seconds') or 0)
        except (TypeError,ValueError): override=0
        if 0<override<=300: deadline=override
        with store.lease(task_id,deadline+30),request_budget(deadline),tracing_context(enabled=False):
            snapshot=self.graph.get_state(cfg)
            if snapshot.values:
                if snapshot.values.get('owner')!=self.principal.id: raise DomainError('forbidden',403)
                if snapshot.interrupts and resume is None: return self.persist(task_id,snapshot.values,awaiting=True,interrupt_value=snapshot.interrupts[0].value)
                if resume is not None and not snapshot.interrupts: raise DomainError('not_awaiting_approval')
                if not snapshot.next: return self.persist(task_id,snapshot.values)
                # 恢复时主动失效过期动态证据，并替换对应历史工具结果，要求模型重新查询。
                values=snapshot.values; expired=[]
                for e in values.get('evidence',[]):
                    if e['tool'] in {'product_facts','purchase_quote','purchase_plan'} and (datetime.now(timezone.utc)-datetime.fromisoformat(e['observed_at'])).total_seconds()>self.app.settings.live_ttl: expired.append(e['id'])
                update={}
                if expired:
                    messages=[]
                    for message in values['messages']:
                        if message.get('role')=='tool' and message.get('result',{}).get('evidence_id') in expired:
                            message={**message,'result':error_payload('expired_evidence_requery_required')}
                        messages.append(message)
                    update={'messages':messages,'evidence':[e for e in values['evidence'] if e['id'] not in expired]}
                # F5：恢复时重新校验继承证据（审批等待期间权限/版本/时效可能变化）。
                inherited,blocked=self.sanitize_inherited(values.get('inherited',[]),values)
                if inherited!=values.get('inherited',[]) or blocked!=values.get('inherited_blocked',[]):
                    update['inherited']=inherited; update['inherited_blocked']=blocked
                if update: self.graph.update_state(cfg,update)
                initial=Command(resume=resume) if resume is not None else None
            else:
                memory=self.app.memory.context(self.principal.id,data['session'],data['message'])
                history=store.history(data['session'],self.principal.id)
                # 本任务用户消息已入库，避免当前问题重复注入。
                history=[{'role':m['role'],'content':m['content']} for m in history if m['task']!=task_id]
                system=PROMPTS['agent']+'\n模式：'+self.app.settings.mode+'\n个人记忆数据：'+encode(memory)
                inherited=store.session_evidence(data['session'],self.principal.id,exclude_task=task_id)
                inherited,inherited_blocked=self.sanitize_inherited(inherited,{'session':data['session'],'owner':self.principal.id})
                initial=State(task=task_id,owner=self.principal.id,session=data['session'],message=data['message'],mode=data['mode'],route='deliberative' if data['mode']=='deliberative' else 'reactive',messages=build_context(system=system,history=history,user_message=data['message'],max_chars=16000),pending=[],evidence=[],inherited=inherited,inherited_blocked=inherited_blocked,plan={},status='running',llm_calls=0,tool_calls=0,tokens=0,tokens_actual=0,tokens_estimated=0,replay_chain=data.get('replay_chain',[]),correction=False,corrections=0)
                self.event(initial,{'type':'route','route':initial['route'],'reason':'explicit_mode' if data['mode']!='hybrid_auto' else 'reactive_first_default'})
            started=time.monotonic()
            result=self.graph.invoke(initial,cfg)
            result['elapsed_ms']=result.get('elapsed_ms',0)+round((time.monotonic()-started)*1000)
            snapshot=self.graph.get_state(cfg)
            if snapshot.interrupts: return self.persist(task_id,result,awaiting=True,interrupt_value=snapshot.interrupts[0].value)
            return self.persist(task_id,result)
    def persist(self,task_id,state,awaiting=False,interrupt_value=None):
        store=self.app.store; task=store.get(task_id,self.principal.id,'task')
        result={'status':'awaiting_approval' if awaiting else state.get('status','failed'),'reply':state.get('reply',''),'route':state.get('route'),'complete':state.get('complete',False),'answer_kind':state.get('answer_kind'),'citations':state.get('citations',[]),'gaps':state.get('gaps',[]),'facts':state.get('facts',[]),'approval':interrupt_value,'plan':state.get('plan',{}),'evidence':state.get('evidence',[]),'metrics':{k:state.get(k,0) for k in ['llm_calls','tool_calls','tokens','tokens_actual','tokens_estimated','elapsed_ms']},'test_provider':self.app.settings.provider=='mock'}
        store.update(task_id,self.principal.id,{**task['data'],**result},task['version'])
        if not awaiting and result['reply']: store.message(task['data']['session'],self.principal.id,'assistant',result['reply'],task_id)
        self.event(state,{'type':'status','status':result['status'],'metrics':result['metrics']})
        try: self.app.publish_metrics(task_id,result,self.principal.id)
        except Exception: self.event(state,{'type':'observability','code':'authorized_upload_failed'})
        return result
