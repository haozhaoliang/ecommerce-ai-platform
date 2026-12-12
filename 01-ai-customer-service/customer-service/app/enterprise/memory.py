"""四层记忆：原始消息、会话整理、用户语义/程序记忆和任务工作状态。

长期偏好只由显式用户编辑或审批后的模型提案写入；从不自动升格为企业公共政策。
召回默认Token重叠；仅在Embedding显式授权且处于外部预算内时叠加语义相似度。
付费通道失败直接抛错，不静默降级；test-hash相似度只作为测试链路标注。
"""
from .rag import tokenize,HashEmbedding
from .store import DomainError
from .external_budget import current as external_budget_current

class Memory:
    def __init__(self,store,embedding=None,settings=None):
        self.store=store; self.embedding=embedding; self.settings=settings
    def _strategy(self):
        """显式声明召回策略；无授权或无预算时不触发付费Embedding。"""
        if self.embedding is None: return 'token_overlap'
        if isinstance(self.embedding,HashEmbedding): return 'token_plus_test_hash'
        if self.settings is not None and self.settings.allow_paid and external_budget_current.get() is not None: return 'token_plus_embedding'
        return 'token_overlap'
    def recall_report(self,owner,query,limit=6):
        """返回入选记忆与召回策略；语义改写场景由授权Embedding相似度补足。"""
        memories=self.store.list('memory',owner); terms=set(tokenize(query)); strategy=self._strategy()
        overlaps=[len(terms&set(tokenize(r['data']['text']))) for r in memories]
        sims=[0.0]*len(memories)
        if strategy!='token_overlap' and memories:
            vectors=self.embedding.embed([query]+[r['data']['text'] for r in memories])
            sims=[float(vectors[0]@vectors[i+1]) for i in range(len(memories))]
        ranked=sorted(range(len(memories)),key=lambda i:-(overlaps[i]+sims[i]))
        items=[]
        for i in ranked:
            if overlaps[i]>0 or sims[i]>=.6:
                items.append({**memories[i],'layer':'semantic','scope':'personal','recall_overlap':overlaps[i],'recall_similarity':round(sims[i],4)})
            if len(items)>=limit: break
        return {'items':items,'recall_strategy':strategy}
    def recall(self,owner,query,limit=6):
        return self.recall_report(owner,query,limit)['items']
    def put(self,owner,text,category='preference',identifier=None,version=None,conn=None):
        if category not in {'preference','profile'} or not 1<=len(text)<=1000: raise DomainError('invalid_personal_memory',422)
        data={'text':text,'category':category,'confirmed':True,'scope':'personal'}
        if identifier:
            old=self.store.get(identifier,owner,'memory',conn=conn)
            return self.store.update(identifier,owner,data,version or old['version'],conn=conn)
        # 同文本同类别的重复提案返回已有记忆，避免重复审批写入产生重复条目。
        if conn is not None:
            existing=[self.store.unpack(r) for r in conn.execute('SELECT * FROM resources WHERE kind=? AND owner=?',('memory',owner))]
        else:
            existing=self.store.list('memory',owner)
        for row in existing:
            if row['data'].get('text')==text and row['data'].get('category')==category: return row
        return self.store.create('memory',owner,data,conn=conn)
    def context(self,owner,session,query):
        summaries=[r for r in self.store.list('summary',owner) if r['data']['session']==session]
        return {'semantic':[{'id':r['id'],'version':r['version'],'text':r['data']['text']} for r in self.recall(owner,query)],'consolidated':[{'text':r['data']['text'][:1500],'source_task':r['data'].get('source_task')} for r in summaries[:1]],'raw_episodic':'recent authorized messages','working':'current task state'}
