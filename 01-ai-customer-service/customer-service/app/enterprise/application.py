"""应用服务组合根；所有入口共享业务、记忆、检索和Agent核心。"""
import json,threading
from .settings import Settings
from .store import Store,DomainError,encode
from .security import Security
from .memory import Memory
from .commerce import SyntheticCommerce,IntegratedCommerce
from .rag import RAG,HashEmbedding,RemoteEmbedding,Reranker,DEFAULT_DOCS,digest
from .providers import make_provider

class Application:
    def __init__(self,settings=None,provider=None):
        self.settings=settings or Settings(); self.store=Store(self.settings.runtime/'business.sqlite')
        self.security=Security(self.settings,self.store)
        self.provider_override=provider; self._rag_lock=threading.RLock()
        # 共享Provider缓存：真实LLM客户端（含httpx连接池）每Application只创建一次，close()显式释放。
        self._provider=None; self._provider_lock=threading.Lock()
        embedding=HashEmbedding() if self.settings.embedding_provider=='test-hash' else RemoteEmbedding(self.settings)
        # Memory与RAG复用同一Embedding端口；付费语义召回仍需显式授权与外部预算。
        self.memory=Memory(self.store,embedding,self.settings)
        self.rag=RAG(self.settings.runtime/'index',embedding,Reranker(self.settings))
        # 启动不触发付费Embedding；首次授权知识调用时才创建正式索引。
        if self.settings.mode=='standalone' and self.settings.embedding_provider=='test-hash' and not (self.rag.root/'CURRENT').exists(): self.rag.build(DEFAULT_DOCS)
    def commerce(self,principal):
        return SyntheticCommerce() if self.settings.mode=='standalone' else IntegratedCommerce(self.settings,principal.token)
    def rag_for(self,principal):
        if self.settings.mode=='standalone': return self.rag
        # Integrated按身份快照隔离；每次检索前拉取权威完整状态，接口缺失即失败关闭。
        return RAG(self.settings.runtime/'indexes'/digest(principal.id.encode())[:24],self.rag.embedding,self.rag.reranker)
    def _embedding_changed(self,rag):
        """Embedding模型变更后旧快照不可混用，触发隔离重建；快照损坏仍由_load失败关闭。"""
        try:
            current=(rag.root/'CURRENT').read_text()
            manifest=json.loads((rag.root/current/'manifest.json').read_text())
            return manifest.get('embedding')!=rag.embedding.model
        except (OSError,ValueError):
            return False
    def knowledge(self,principal,query,enhancement='none',document_id=None,enhance=None,product_id=None,sku_code=None):
        from .external_budget import budget
        from ..budget import request_budget
        with self._rag_lock,budget(),request_budget(self.settings.timeout):
            rag=self.rag_for(principal)
            if self.settings.mode=='integrated':
                data=self.commerce(principal).request('/api/commerce-flow/knowledge/snapshot')
                if data.get('complete') is not True or not isinstance(data.get('documents'),list): raise DomainError('shared_sync_contract_invalid',503)
                if not (rag.root/'CURRENT').exists() or self._embedding_changed(rag) or encode(rag._load()[2])!=encode(data['documents']): rag.build(data['documents'])
            elif not (rag.root/'CURRENT').exists() or self._embedding_changed(rag): rag.build(DEFAULT_DOCS)
            return rag.search(query,'employee' if 'knowledge.internal' in principal.permissions else 'customer',enhancement=enhancement,document_id=document_id,enhance=enhance,product_id=product_id,sku_code=sku_code)
    def new_task(self,principal,session,message,mode='hybrid_auto',replay_chain=None,deadline_seconds=None):
        principal.require('chat'); self.store.get(session,principal.id,'session')
        if mode not in {'hybrid_auto','reactive','deliberative'}: raise DomainError('invalid_mode',422)
        if mode!='hybrid_auto': principal.require('developer')
        if not 1<=len(message)<=4000: raise DomainError('invalid_message',422)
        if deadline_seconds is not None and not 1<=deadline_seconds<=300: raise DomainError('invalid_deadline',422)
        # 同一会话禁止并发运行/待审批，防止历史顺序和副作用失序。
        with self.store.lease('session:'+session,5):
            active=[t for t in self.store.list('task',principal.id) if t['data']['session']==session and t['data'].get('status') in {'queued','running','awaiting_approval'}]
            if active: raise DomainError('session_has_active_task')
            # replay_chain记录重新生成的前序任务，副作用幂等回放不依赖Prompt。
            task=self.store.create('task',principal.id,{'session':session,'message':message,'mode':mode,'status':'queued','cancel_requested':False,'replay_chain':list(replay_chain or []),**({'deadline_seconds':deadline_seconds} if deadline_seconds is not None else {})})
            self.store.message(session,principal.id,'user',message,task['id']); return task
    def _shared_provider(self):
        """返回调用方注入的Provider或惰性创建的共享Provider；未授权时每次调用都失败关闭，不缓存。"""
        if self.provider_override is not None: return self.provider_override
        with self._provider_lock:
            if self._provider is None: self._provider=make_provider(self.settings)
            return self._provider
    def close(self):
        """释放共享Provider的HTTP连接池；provider_override由调用方持有，不在此关闭。"""
        with self._provider_lock:
            provider=self._provider; self._provider=None
        close=getattr(provider,'close',None)
        if close is not None: close()
    def run(self,principal,task_id,resume=None):
        from .agent import Agent
        agent=Agent(self,principal,self._shared_provider())
        try:
            from .external_budget import budget
            # 单次运行外部预算独立；任务级llm_calls/tokens在Checkpoint状态中跨恢复累计。
            # Round5：外部调用数上限按合法最坏情形校准——每次knowledge_search最多
            # 4个Embedding批次（1原查询+3增强子查询）+1次Rerank，memory_recall等1次；
            # 旧值(max_tool+max_llm=36)把子调用计入后误杀RAG密集任务（冲突复核真实失败）。
            # Token上限与外层累计硬台账不变，失控仍由LLM/工具/纠正上限多层兜底。
            with budget(max_calls=self.settings.max_llm_calls+self.settings.max_tool_calls*5+4,max_tokens=self.settings.max_tokens*2):
                return agent.run(task_id,resume)
        finally: agent.close()
    def publish_metrics(self,task_id,result,owner=None):
        """LangSmith只上传白名单指标；本地数据不通过自动tracing泄露。

        owner给出时追加节点/工具级子run，仅含结构化名称、状态、耗时与Token计数，
        不上传客户聊天、私人Memory、工具原始输入、完整Checkpoint或模型私有思维链。
        """
        if not self.settings.allow_upload: return
        import uuid
        from langsmith import Client
        client=Client(timeout_ms=3000,auto_batch_tracing=False)
        client.create_run(name='customer-service',run_type='chain',id=uuid.UUID(task_id),inputs={'mode':self.settings.mode},outputs={'status':result['status'],'metrics':result['metrics']},project_name='customer-service-redacted')
        if owner is None: return
        for e in self.store.events(task_id,owner):
            if e['type']=='tool': outputs={k:e[k] for k in ('name','status','latency_ms','code') if k in e}
            elif e['type']=='llm': outputs={k:e[k] for k in ('call','latency_ms','tokens','tool_names') if k in e}
            else: continue
            client.create_run(name='customer-service-'+e['type'],run_type='tool' if e['type']=='tool' else 'llm',id=uuid.uuid5(uuid.UUID(task_id),str(e['id'])),parent_run_id=uuid.UUID(task_id),inputs={},outputs=outputs,project_name='customer-service-redacted')
