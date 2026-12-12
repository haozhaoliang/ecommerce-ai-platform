"""三个工作台共用的FastAPI入口；每个业务路由执行服务端身份与数据隔离。"""
from contextlib import asynccontextmanager
from pathlib import Path
import asyncio,json,logging,os
from typing import Literal
from fastapi import FastAPI,Depends,Header,HTTPException,BackgroundTasks,Request
from fastapi.responses import FileResponse,StreamingResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from .application import Application
from .tools import Input,Quote,SaveList,SaveMemory,Query,Knowledge,MCPInput,Registry,Plan
from .store import DomainError,now
from .commerce import quote
from .prompts import registry as prompts,failure_reply
from .providers import make_provider
from .external_budget import CumulativeLedger,attach_ledger

class Login(Input):
    username:str=Field(min_length=1,max_length=60)
    password:str=Field(min_length=1,max_length=200)
class SessionInput(Input): title:str=Field(default='新会话',min_length=1,max_length=100)
class ChatInput(Input):
    session:str
    message:str=Field(min_length=1,max_length=4000)
    mode:Literal['hybrid_auto','reactive','deliberative']='hybrid_auto'
class Resume(Input): approved:bool
class TicketInput(Input): summary:str=Field(min_length=1,max_length=3000)
class TicketUpdate(Input):
    status:Literal['open','in_progress','waiting_customer','resolved','closed']
    version:int=Field(ge=1)
    reply:str=Field(default='',max_length=5000)
class Feedback(Input):
    task:str
    rating:int=Field(ge=1,le=5)
    category:Literal['helpful','error','satisfaction']='satisfaction'
    comment:str=Field(default='',max_length=2000)
class Candidate(Input):
    title:str=Field(min_length=1,max_length=200)
    content:str=Field(min_length=10,max_length=20000)
    product_code:str=Field(min_length=1,max_length=100)
    source_ticket:str|None=None
class Playbook(Input):
    title:str=Field(min_length=1,max_length=200)
    content:str=Field(min_length=1,max_length=5000)
    active:bool=False
    version:int|None=None
class ToolTest(Input):
    name:str
    arguments:dict

TRANSITIONS={'open':{'in_progress','closed'},'in_progress':{'waiting_customer','resolved','closed'},'waiting_customer':{'in_progress','resolved','closed'},'resolved':{'in_progress','closed'},'closed':set()}

# SSE轮询上限（900×0.2s≈180s）；耗尽后显式stream_end，测试可monkeypatch。
SSE_MAX_POLLS=900

def create_app(application=None):
    runtime=application
    @asynccontextmanager
    async def lifespan(app):
        nonlocal runtime
        owned=None
        if runtime is None: runtime=Application(); owned=runtime
        prev_ledger=None
        if owned is not None and owned.settings.provider!='mock' and owned.settings.allow_paid:
            # 启动即校验凭据/服务地址：缺失时拒绝启动，避免退化为每任务无日志的execution_failed。
            probe=make_provider(owned.settings); probe.close()
            # 真实付费通道必须挂跨进程累计台账：运行目录落盘、上限只能收紧；
            # 环境变量可收紧上限，重启进程不会重置已消耗额度。
            ledger=CumulativeLedger(owned.settings.runtime/'external_budget.json',
                max_requests=int(os.getenv('CS_EXTERNAL_MAX_REQUESTS','60')),
                max_estimated_tokens=int(os.getenv('CS_EXTERNAL_MAX_ESTIMATED_TOKENS','300000')))
            prev_ledger=attach_ledger(ledger)
        app.state.runtime=runtime
        try:
            yield
        finally:
            # 关闭时恢复台账挂载并释放自建Application的Provider连接池；注入实例由注入方管理。
            attach_ledger(prev_ledger)
            if owned is not None: owned.close()
    api=FastAPI(title='Enterprise E-commerce AI Customer Service Agent',lifespan=lifespan)
    if runtime is not None: api.state.runtime=runtime
    @api.exception_handler(DomainError)
    async def domain_error(request,exc): return JSONResponse({'error':exc.code},status_code=exc.status)
    def core(request:Request): return request.app.state.runtime
    def auth(authorization:str=Header(default=''),app=Depends(core)):
        if not authorization.startswith('Bearer '): raise DomainError('unauthorized',401)
        return app.security.authenticate(authorization[7:])
    def guard(permission):
        """路由级功能权限依赖：在请求体校验之前拒绝越权（403优先于422），处理函数内保留二次校验。"""
        def check(p=Depends(auth)): p.require(permission); return p
        return check
    def background_run(app,p,tid,resume=None):
        try: app.run(p,tid,resume)
        except Exception as exc:
            code=exc.code if isinstance(exc,DomainError) else 'execution_failed'
            if code=='task_busy': return
            if isinstance(exc,DomainError): logging.getLogger('cs.enterprise').warning('任务域错误 task=%s code=%s',tid,exc.code)
            else: logging.getLogger('cs.enterprise').exception('后台任务执行异常 task=%s',tid)
            row=app.store.get(tid,p.id,'task')
            # 失败任务同样给出用户可读回复并入聊天历史，不再让界面空白只显示裸错误码。
            reply=failure_reply(code)
            app.store.update(tid,p.id,{**row['data'],'status':'cancelled' if code=='cancelled' else 'failed','gaps':[code],'reply':reply},row['version'])
            app.store.message(row['data']['session'],p.id,'assistant',reply,tid)
            app.store.event(tid,p.id,{'type':'error','code':code})
    @api.get('/health')
    def health(app=Depends(core)):
        return {'status':'ok','mode':app.settings.mode,'provider':app.settings.provider,'test_provider':app.settings.provider=='mock','paid_api_authorized':app.settings.allow_paid,'embedding':app.settings.embedding_provider,'integrated_verified':False,'demo_identities':app.settings.demo}
    @api.post('/api/auth/login')
    def login(body:Login,app=Depends(core)):
        return {'access_token':app.security.login(body.username,body.password),'token_type':'bearer'}
    @api.get('/api/auth/me')
    def me(p=Depends(auth)):
        return {'id':p.id,'role':p.role,'permissions':sorted(p.permissions)}
    @api.get('/api/sessions')
    def sessions(p=Depends(auth),app=Depends(core)): p.require('chat'); return app.store.list('session',p.id)
    @api.post('/api/sessions',dependencies=[Depends(guard('chat'))])
    def new_session(body:SessionInput,p=Depends(auth),app=Depends(core)): p.require('chat'); return app.store.create('session',p.id,body.model_dump())
    @api.get('/api/sessions/{sid}')
    def session(sid:str,p=Depends(auth),app=Depends(core)):
        p.require('chat'); return {'session':app.store.get(sid,p.id,'session'),'messages':app.store.history(sid,p.id),'tasks':[t for t in app.store.list('task',p.id) if t['data']['session']==sid]}
    @api.patch('/api/sessions/{sid}')
    def rename_session(sid:str,body:SessionInput,p=Depends(auth),app=Depends(core)):
        p.require('chat'); row=app.store.get(sid,p.id,'session'); return app.store.update(sid,p.id,body.model_dump(),row['version'])
    @api.delete('/api/sessions/{sid}')
    def delete_session(sid:str,p=Depends(auth),app=Depends(core)):
        p.require('chat'); app.store.get(sid,p.id,'session')
        tasks=[t for t in app.store.list('task',p.id) if t['data']['session']==sid]
        if any(t['data'].get('status') in {'queued','running','awaiting_approval'} for t in tasks): raise DomainError('active_session_cannot_delete')
        from langgraph.checkpoint.sqlite import SqliteSaver
        with SqliteSaver.from_conn_string(str(app.settings.runtime/'checkpoints.sqlite')) as saver:
            for t in tasks: saver.delete_thread(t['id'])
        with app.store.connect() as c:
            c.execute('DELETE FROM messages WHERE session=? AND owner=?',(sid,p.id))
            for t in tasks:
                c.execute('DELETE FROM resources WHERE id=? AND owner=?',(t['id'],p.id)); c.execute('DELETE FROM events WHERE task=? AND owner=?',(t['id'],p.id))
        for s in app.store.list('summary',p.id):
            if s['data']['session']==sid: app.store.delete(s['id'],p.id)
        app.store.delete(sid,p.id); return {'deleted':True}
    @api.post('/api/tasks',dependencies=[Depends(guard('chat'))])
    def new_task(body:ChatInput,background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        p.require('chat'); task=app.new_task(p,body.session,body.message,body.mode); background.add_task(background_run,app,p,task['id']); return task
    @api.get('/api/tasks')
    def tasks(p=Depends(auth),app=Depends(core)): p.require('chat'); return app.store.list('task',p.id)
    @api.get('/api/tasks/{tid}')
    def task(tid:str,p=Depends(auth),app=Depends(core)): p.require('chat'); return app.store.get(tid,p.id,'task')
    @api.post('/api/tasks/{tid}/cancel')
    def cancel(tid:str,p=Depends(auth),app=Depends(core)):
        p.require('chat'); row=app.store.get(tid,p.id,'task')
        data={**row['data'],'cancel_requested':True}
        if data.get('status')=='awaiting_approval': data['status']='cancelled'
        return app.store.update(tid,p.id,data,row['version'])
    @api.post('/api/tasks/{tid}/resume',dependencies=[Depends(guard('chat'))])
    def resume(tid:str,body:Resume,background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        p.require('chat'); row=app.store.get(tid,p.id,'task')
        if row['data'].get('status')!='awaiting_approval' or row['data'].get('cancel_requested'): raise DomainError('not_awaiting_approval')
        # Round4：先同步置running再排后台续跑；否则前端events流首轮读到陈旧awaiting_approval终态，
        # 立即收到过期result关流，UI冻结在“等待确认”。后台run会重新读取最新version，无竞态。
        app.store.update(tid,p.id,{**row['data'],'status':'running'},row['version'])
        background.add_task(background_run,app,p,tid,body.model_dump()); return {'status':'resuming','id':tid}
    @api.post('/api/tasks/{tid}/recover')
    def recover(tid:str,background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        p.require('chat'); row=app.store.get(tid,p.id,'task')
        if row['data'].get('cancel_requested'): raise DomainError('cancelled')
        # Round5d：终态任务的Checkpoint无后续节点，恢复只会原样落盘（静默无操作），
        # 却提示"已请求恢复"误导用户；改为明确拒绝并指引重新生成。中断态(running/queued)仍可恢复。
        if row['data'].get('status') in {'completed','failed','cancelled'}: raise DomainError('task_already_finished',409)
        background.add_task(background_run,app,p,tid); return {'id':tid,'status':'recovering'}
    @api.post('/api/tasks/{tid}/regenerate')
    def regenerate(tid:str,background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        p.require('chat'); row=app.store.get(tid,p.id,'task')
        if row['data'].get('status') not in {'completed','failed','cancelled'}: raise DomainError('task_not_finished')
        # 重新生成作为新任务留痕，不删除旧回答；模型看到历史，明确不重复已完成的副作用。
        message=row['data']['message']+'\n请重新回答；已完成的保存/登记操作不要重复执行。'
        new=app.new_task(p,row['data']['session'],message,row['data']['mode'],replay_chain=row['data'].get('replay_chain',[])+[tid]); background.add_task(background_run,app,p,new['id']); return new
    @api.get('/api/tasks/{tid}/events')
    def events(tid:str,after:int=0,p=Depends(auth),app=Depends(core)):
        p.require('chat'); app.store.get(tid,p.id,'task')
        async def stream():
            cursor=after
            for _ in range(SSE_MAX_POLLS):
                records=app.store.events(tid,p.id,cursor)
                for event in records:
                    cursor=event['id']; yield 'data: '+json.dumps(event,ensure_ascii=False)+'\n\n'
                row=app.store.get(tid,p.id,'task')
                if row['data'].get('status') in {'completed','failed','cancelled','awaiting_approval'}:
                    # final=True标记经过服务端验证的最终结果；前端据此移除暂定内容。
                    yield 'data: '+json.dumps({'type':'result','task':row,'final':True},ensure_ascii=False)+'\n\n'; return
                yield ': heartbeat\n\n'; await asyncio.sleep(.2)
            # 轮询耗尽仍无终态：显式告知流结束，暂定文本不得被当作最终答案。
            yield 'data: '+json.dumps({'type':'stream_end','reason':'timeout'},ensure_ascii=False)+'\n\n'
        return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})
    @api.get('/api/catalog/search')
    def search(query:str,p=Depends(auth),app=Depends(core)):
        p.require('catalog.read')
        if not 1<=len(query)<=1000: raise DomainError('invalid_query',422)
        return app.commerce(p).search(query)
    @api.get('/api/catalog/{sku}')
    def facts(sku:str,p=Depends(auth),app=Depends(core)):
        p.require('catalog.read'); return app.commerce(p).facts(sku)
    @api.post('/api/quote',dependencies=[Depends(guard('catalog.read'))])
    def price_quote(body:Quote,p=Depends(auth),app=Depends(core)):
        p.require('catalog.read'); return quote(app.commerce(p),**body.model_dump())
    @api.get('/api/lists')
    def lists(p=Depends(auth),app=Depends(core)): p.require('list.own'); return app.store.list('list',p.id)
    @api.post('/api/lists',dependencies=[Depends(guard('list.own'))])
    def save_list(body:SaveList,p=Depends(auth),app=Depends(core)):
        p.require('list.own'); data=body.model_dump(); identifier=data.pop('identifier'); version=data.pop('version')
        if identifier:
            app.store.get(identifier,p.id,'list')
            if version is None: raise DomainError('version_required',422)
            return app.store.update(identifier,p.id,data,version)
        return app.store.create('list',p.id,data)
    @api.delete('/api/lists/{lid}')
    def delete_list(lid:str,p=Depends(auth),app=Depends(core)):
        p.require('list.own'); app.store.get(lid,p.id,'list'); app.store.delete(lid,p.id); return {'deleted':True}
    @api.post('/api/lists/{lid}/quote')
    def list_quote(lid:str,p=Depends(auth),app=Depends(core)):
        p.require('list.own'); p.require('catalog.read'); row=app.store.get(lid,p.id,'list'); return quote(app.commerce(p),row['data']['items'],row['data'].get('budget'))
    @api.get('/api/memories')
    def memories(p=Depends(auth),app=Depends(core)): p.require('memory.own'); return app.store.list('memory',p.id)
    @api.post('/api/memories',dependencies=[Depends(guard('memory.own'))])
    def save_memory(body:SaveMemory,p=Depends(auth),app=Depends(core)):
        p.require('memory.own'); return app.memory.put(p.id,**body.model_dump())
    @api.delete('/api/memories/{mid}')
    def forget(mid:str,p=Depends(auth),app=Depends(core)):
        p.require('memory.own'); app.store.get(mid,p.id,'memory'); app.store.delete(mid,p.id); return {'forgotten':True,'scope':'long_term_memory','history_retained':True}
    @api.post('/api/feedback',dependencies=[Depends(guard('chat'))])
    def feedback(body:Feedback,p=Depends(auth),app=Depends(core)):
        p.require('chat'); app.store.get(body.task,p.id,'task'); return app.store.create('feedback',p.id,body.model_dump())
    @api.get('/api/tickets')
    def tickets(p=Depends(auth),app=Depends(core)):
        p.require('ticket.own'); return app.store.list('ticket',p.id,staff='ticket.manage' in p.permissions)
    @api.post('/api/tickets',dependencies=[Depends(guard('ticket.own'))])
    def new_ticket(body:TicketInput,p=Depends(auth),app=Depends(core)):
        p.require('ticket.own'); return app.store.create('ticket',p.id,{'summary':body.summary,'status':'open','replies':[],'transitions':[{'status':'open','at':now()}]})
    @api.get('/api/tickets/{tid}')
    def ticket(tid:str,p=Depends(auth),app=Depends(core)):
        p.require('ticket.own'); return app.store.get(tid,p.id,'ticket',staff='ticket.manage' in p.permissions)
    @api.patch('/api/tickets/{tid}',dependencies=[Depends(guard('ticket.manage'))])
    def update_ticket(tid:str,body:TicketUpdate,p=Depends(auth),app=Depends(core)):
        p.require('ticket.manage'); row=app.store.get(tid,p.id,'ticket',staff=True); data=row['data']
        if body.status!=data['status'] and body.status not in TRANSITIONS[data['status']]: raise DomainError('invalid_ticket_transition')
        if data['status']=='closed': raise DomainError('ticket_closed')
        data={**data,'status':body.status,'assigned_to':p.id,'transitions':data['transitions']+[{'status':body.status,'by':p.id,'at':now()}]}
        if body.reply: data['replies']=data['replies']+[{'text':body.reply,'by':p.id,'at':now(),'human_confirmed':True}]
        return app.store.update(tid,p.id,data,body.version,staff=True)
    @api.post('/api/tickets/{tid}/assist')
    def ticket_assist(tid:str,background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        p.require('ticket.manage'); row=app.store.get(tid,p.id,'ticket',staff=True)
        session=app.store.create('session',p.id,{'title':'工单回复草稿'})
        task=app.new_task(p,session['id'],'请总结客户问题和关键需求，生成待人工确认的回复草稿。不得发送。工单数据：'+json.dumps(row['data'],ensure_ascii=False)[:3000]); background.add_task(background_run,app,p,task['id']); return task
    @api.post('/api/sessions/{sid}/consolidate')
    def consolidate(sid:str,background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        # 摘要整理需通读长会话并多轮归纳，60s总时限不足（真实复测75s超时）；放宽到120s。
        task=app.new_task(p,sid,'请整理本会话客户问题、关键需求、已核实结果与待办。不要升格长期记忆。',deadline_seconds=120)
        def work():
            background_run(app,p,task['id']); row=app.store.get(task['id'],p.id,'task')
            if row['data'].get('status')=='completed': app.store.create('summary',p.id,{'session':sid,'text':row['data']['reply'],'source_task':task['id']})
        background.add_task(work); return task
    @api.get('/api/candidates')
    def candidates(p=Depends(auth),app=Depends(core)):
        p.require('knowledge.candidate'); return app.store.list('candidate',p.id,staff=True)
    @api.post('/api/candidates',dependencies=[Depends(guard('knowledge.candidate'))])
    def candidate(body:Candidate,p=Depends(auth),app=Depends(core)):
        p.require('knowledge.candidate')
        if body.source_ticket: app.store.get(body.source_ticket,p.id,'ticket',staff=True)
        return app.store.create('candidate',p.id,{**body.model_dump(),'status':'pending','trusted':False})
    @api.post('/api/candidates/{cid}/submit')
    def submit_candidate(cid:str,p=Depends(auth),app=Depends(core)):
        p.require('knowledge.candidate'); row=app.store.get(cid,p.id,'candidate',staff=True)
        if app.settings.mode!='integrated': raise DomainError('standalone_does_not_write_shared',409)
        # 共享写入幂等与权限契约未授权补齐前，不冒险重试现有无鉴权导入接口。
        raise DomainError('shared_candidate_submission_contract_pending',503)
    @api.get('/api/playbooks')
    def playbooks(p=Depends(auth),app=Depends(core)):
        p.require('playbook.manage'); return app.store.list('playbook',p.id,staff=True)
    @api.post('/api/playbooks',dependencies=[Depends(guard('playbook.manage'))])
    def new_playbook(body:Playbook,p=Depends(auth),app=Depends(core)):
        p.require('playbook.manage'); return app.store.create('playbook',p.id,body.model_dump())
    @api.put('/api/playbooks/{pid}',dependencies=[Depends(guard('playbook.manage'))])
    def update_playbook(pid:str,body:Playbook,p=Depends(auth),app=Depends(core)):
        p.require('playbook.manage'); app.store.get(pid,p.id,'playbook',staff=True)
        if body.version is None: raise DomainError('version_required',422)
        return app.store.update(pid,p.id,body.model_dump(),body.version,staff=True)
    @api.delete('/api/playbooks/{pid}')
    def delete_playbook(pid:str,p=Depends(auth),app=Depends(core)):
        p.require('playbook.manage'); row=app.store.get(pid,p.id,'playbook',staff=True); app.store.delete(pid,row['owner']); return {'deleted':True}
    @api.get('/api/metrics')
    def metrics(p=Depends(auth),app=Depends(core)):
        p.require('metrics.read'); tickets=app.store.list('ticket',p.id,staff=True,limit=10000); feedback=app.store.list('feedback',p.id,staff=True,limit=10000)
        from collections import Counter
        return {'tickets':len(tickets),'status_counts':dict(Counter(t['data']['status'] for t in tickets)),'frequent_questions':Counter(t['data']['summary'] for t in tickets).most_common(10),'feedback_samples':len(feedback),'mean_rating':sum(f['data']['rating'] for f in feedback)/len(feedback) if feedback else None,'scope':'local_records_max_10000'}
    @api.get('/api/knowledge/health')
    def knowledge_health(p=Depends(auth),app=Depends(core)):
        if not {'playbook.manage','developer'}&p.permissions: raise DomainError('forbidden',403)
        role='employee' if 'knowledge.internal' in p.permissions else 'customer'
        return app.rag_for(p).health(role=role)
    @api.post('/api/knowledge/conflicts/assist')
    def conflict_assist(background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        p.require('knowledge.internal')
        _,_,documents,_=app.rag_for(p)._load()
        # 仅授权员工可见的已发布文档，最多12份短摘录；输出是待人工审核的冲突候选。
        docs=[{'id':d['id'],'title':d['title'],'content':d['content'][:500]} for d in documents if d.get('status')=='published' and d.get('verified')][:12]
        sid=app.store.create('session',p.id,{'title':'知识冲突人工复核'})['id']
        task=app.new_task(p,sid,'请检查这些知识是否有重复、潜在冲突或需要澄清的版本关系。列出文档ID与依据，结果只供人工复核，不自动修改知识：'+json.dumps(docs,ensure_ascii=False)[:3500])
        background.add_task(background_run,app,p,task['id']); return task
    @api.get('/api/tickets/{tid}/history')
    def service_history(tid:str,p=Depends(auth),app=Depends(core)):
        p.require('ticket.manage'); current=app.store.get(tid,p.id,'ticket',staff=True)
        # 员工服务历史限定同客户的工单记录，不开放私人聊天与Memory。
        return app.store.list('ticket',current['owner'])
    @api.post('/api/developer/rag',dependencies=[Depends(guard('developer'))])
    def debug_rag(body:Knowledge,p=Depends(auth),app=Depends(core)):
        p.require('developer'); return app.knowledge(p,**body.model_dump())
    @api.get('/api/developer/prompts')
    def get_prompts(p=Depends(auth)):
        p.require('developer'); return prompts()
    @api.get('/api/developer/tools')
    def get_tools(p=Depends(auth),app=Depends(core)):
        p.require('developer'); return Registry(app,p).schemas()
    @api.post('/api/developer/tools/test',dependencies=[Depends(guard('developer'))])
    def test_tool(body:ToolTest,p=Depends(auth),app=Depends(core)):
        p.require('developer'); registry=Registry(app,p); spec,args=registry.validate(body.name,body.arguments)
        if spec.effect!='read' or body.name in {'finish','request_plan'}: raise DomainError('debug_write_forbidden',403)
        return registry.invoke(body.name,args,'debug','read')
    @api.post('/api/developer/mcp',dependencies=[Depends(guard('developer'))])
    def mcp(body:MCPInput,p=Depends(auth),app=Depends(core)):
        p.require('developer'); from .mcp_bridge import call_sync
        return call_sync(app.settings,p,**body.model_dump())
    @api.post('/api/developer/selfcheck',dependencies=[Depends(guard('developer'))])
    def selfcheck(background:BackgroundTasks,p=Depends(auth),app=Depends(core)):
        """离线链路自检：固定脚本驱动真实Agent状态机，验证取证/去重/守卫/RAG/finish工程链路。

        不调用任何模型API；脚本步骤是确定性工程夹具，不代表模型智能。
        """
        p.require('developer')
        from .selfcheck import run_selfcheck
        session=app.store.create('session',p.id,{'title':'链路自检（离线工程验证）'})
        task=app.new_task(p,session['id'],'离线链路自检：查询咖啡商品，按用户给定数量3计算小计，验证重复调用去重、守卫纠正与知识检索。本任务由固定脚本驱动，不调用模型。')
        def work():
            try: run_selfcheck(app,p,task['id'])
            except Exception as exc:
                code=exc.code if isinstance(exc,DomainError) else 'execution_failed'
                if isinstance(exc,DomainError): logging.getLogger('cs.enterprise').warning('自检域错误 task=%s code=%s',task['id'],exc.code)
                else: logging.getLogger('cs.enterprise').exception('自检执行异常 task=%s',task['id'])
                row=app.store.get(task['id'],p.id,'task'); reply=failure_reply(code)
                app.store.update(task['id'],p.id,{**row['data'],'status':'failed','gaps':[code],'reply':reply},row['version'])
                app.store.message(row['data']['session'],p.id,'assistant',reply,task['id'])
                app.store.event(task['id'],p.id,{'type':'error','code':code})
        background.add_task(work); return task
    @api.get('/api/developer/tasks/{tid}/trace')
    def trace(tid:str,p=Depends(auth),app=Depends(core)):
        p.require('developer'); return [e for e in app.store.events(tid,p.id) if e['type']!='delta']
    @api.get('/api/developer/memory')
    def debug_memory(query:str='',p=Depends(auth),app=Depends(core)):
        p.require('developer'); return {'semantic':app.memory.recall(p.id,query),'summaries':app.store.list('summary',p.id),'layers':['raw_messages','consolidated_episodes','semantic_personal_and_employee_procedures','task_working_state']}
    @api.get('/api/developer/evaluations')
    def evaluations(p=Depends(auth),app=Depends(core)):
        p.require('developer'); return app.store.list('evaluation',p.id)
    @api.post('/api/developer/evaluations')
    def run_evaluation(p=Depends(auth),app=Depends(core)):
        p.require('developer'); from .evaluation import deterministic_report
        return app.store.create('evaluation',p.id,deterministic_report())
    static=Path(__file__).resolve().parents[2]/'static'
    @api.get('/')
    def index(): return FileResponse(static/'index.html')
    api.mount('/static',StaticFiles(directory=static),name='static')
    return api
