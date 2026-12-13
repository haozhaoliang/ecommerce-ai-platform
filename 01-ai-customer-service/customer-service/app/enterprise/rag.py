"""统一检索索引：语义父子分块、FAISS/BM25Plus/RRF及权限和版本核验。

JSON和FAISS快照经摘要校验后原子切换；本索引不是独立的权威知识库。
"""
from pathlib import Path
import hashlib,json,os,re,uuid,fcntl
import numpy as np
import faiss
from rank_bm25 import BM25Plus
import httpx
from .store import DomainError,encode
from ..budget import remaining_timeout

def tokenize(text):
    words=re.findall(r'[a-z0-9]+|[\u4e00-\u9fff]',text.lower())
    chinese=''.join(re.findall(r'[\u4e00-\u9fff]',text))
    return words+[chinese[i:i+2] for i in range(len(chinese)-1)]
def digest(value): return hashlib.sha256(value).hexdigest()
def normalize(vectors,count):
    data=np.asarray(vectors,dtype='float32')
    if data.shape!=(count,1024) or not np.isfinite(data).all(): raise DomainError('embedding_shape_invalid',503)
    norms=np.linalg.norm(data,axis=1,keepdims=True)
    if (norms<=0).any(): raise DomainError('embedding_zero_vector',503)
    return data/norms

class HashEmbedding:
    """仅用于离线测试，禁止冒充真实Embedding效果。"""
    model='test-hash-1024'; dimension=1024
    def embed(self,texts):
        a=np.zeros((len(texts),1024),dtype='float32')
        for i,text in enumerate(texts):
            for token in tokenize(text) or ['empty']: a[i,int(digest(token.encode())[:8],16)%1024]+=1
        return normalize(a,len(texts))

class RemoteEmbedding:
    """只使用Embedding专用凭据；验证返回数量、维度、有限值。"""
    dimension=1024
    def __init__(self,settings): self.settings=settings; self.model=settings.embedding_model
    def embed(self,texts):
        if not self.settings.allow_paid: raise DomainError('paid_api_not_authorized',403)
        key=os.getenv('CS_EMBEDDING_API_KEY','')
        if not key: raise DomainError('embedding_credentials_missing',503)
        from openai import OpenAI
        from .. import config as app_config
        # 与LLM Provider一致的显式httpx客户端策略：默认信任环境代理，CS_LLM_HTTP_TRUST_ENV可显式改为直连；
        # client.close()在finally中连带释放注入的连接池，保留SSL验证与max_retries=0。
        trust_env={'0':False,'1':True}.get(app_config.LLM_HTTP_TRUST_ENV,True)
        http_client=httpx.Client(trust_env=trust_env,timeout=remaining_timeout(10))
        client=OpenAI(api_key=key,base_url=self.settings.embedding_url,max_retries=0,timeout=remaining_timeout(10),http_client=http_client)
        rows=[]
        try:
            for start in range(0,len(texts),10):
                batch=texts[start:start+10]
                from .external_budget import reserve
                reserve(self.settings,batch)
                r=client.embeddings.create(model=self.model,input=batch,dimensions=1024,timeout=remaining_timeout(10))
                if len(r.data)!=len(batch) or sorted(x.index for x in r.data)!=list(range(len(batch))): raise DomainError('embedding_count_invalid',503)
                rows.extend(x.embedding for x in sorted(r.data,key=lambda x:x.index))
            return normalize(rows,len(texts))
        except DomainError: raise
        except Exception: raise DomainError('embedding_api_failed',503) from None
        finally: client.close()

class Reranker:
    """远程失败不回退；测试排序在诊断中明确标注。"""
    def __init__(self,settings=None): self.settings=settings
    def rank(self,query,texts):
        if not texts: return []
        if self.settings is None or self.settings.embedding_provider=='test-hash':
            q=set(tokenize(query)); return sorted([(i,len(q&set(tokenize(t)))/max(1,len(q))) for i,t in enumerate(texts)],key=lambda p:-p[1])
        if not self.settings.allow_paid: raise DomainError('paid_api_not_authorized',403)
        key=os.getenv('CS_RERANK_API_KEY','')
        if not key: raise DomainError('rerank_credentials_missing',503)
        try:
            from .external_budget import reserve
            reserve(self.settings,[query,texts])
            r=httpx.post(self.settings.rerank_url,headers={'Authorization':'Bearer '+key},json={'model':self.settings.rerank_model,'input':{'query':query,'documents':texts},'parameters':{'top_n':len(texts),'return_documents':False}},timeout=remaining_timeout(10))
            r.raise_for_status(); ranked=[(x['index'],float(x['relevance_score'])) for x in r.json()['output']['results']]
            if sorted(i for i,_ in ranked)!=list(range(len(texts))) or not all(np.isfinite(s) for _,s in ranked): raise ValueError()
            return ranked
        except DomainError: raise
        except Exception: raise DomainError('rerank_api_failed',503) from None

DEFAULT_DOCS=[
 {'id':'coffee-brew','version':1,'title':'挂耳咖啡冲泡指南','content':'合成示例知识。挂耳咖啡撕开包装，挂在杯沿，用90至94摄氏度热水分段注水。\n\n浅烘焙咖啡通常呈现花果香。可按个人口味调节水量与浸泡时间。','product_id':'coffee-light','audience':'public','status':'published','verified':True,'source':'synthetic://coffee-brew'},
 {'id':'tea-brew','version':1,'title':'蜜桃冷泡茶使用指南','content':'合成示例知识。将蜜桃冷泡茶茶包放入冷水，冷藏浸泡4至6小时。开封后尽快饮用。','product_id':'tea-peach','audience':'public','status':'published','verified':True,'source':'synthetic://tea-brew'},
 {'id':'after-sales','version':1,'title':'售后问题登记','content':'合成示例政策。商品破损或漏发可登记人工工单，由客服核对购买凭据和商品情况后处理。助手无法执行退款或支付。','audience':'public','status':'published','verified':True,'source':'synthetic://after-sales'},
 {'id':'staff-playbook','version':1,'title':'内部工单处理规范','content':'合成内部知识。接单后确认客户问题、核对证据、编辑回复，再确认发送。不能把AI草稿直接当作人工结论。','audience':'employee','status':'published','verified':True,'source':'synthetic://staff-playbook'}]

class RAG:
    def __init__(self,root,embedding,reranker=None):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True)
        self.embedding=embedding; self.reranker=reranker or Reranker()
    def build(self,documents):
        """按语义相邻度分父块，子块ID绑定文档版本、父块和偏移。"""
        if len(documents)>10000 or len({d['id'] for d in documents})!=len(documents): raise DomainError('invalid_document_set',422)
        chunks=[]
        for d in documents:
            if d.get('status')!='published' or d.get('verified') is not True: continue
            if d.get('audience') not in {'public','employee'} or not d.get('source'): raise DomainError('knowledge_acl_missing',422)
            text=d['content']
            if not isinstance(text,str) or not text.strip() or len(text)>20000: raise DomainError('document_size_invalid',422)
            sentences=[x.strip() for x in re.split(r'(?<=[。！？.!?])\s*|\n+',text) if x.strip()]
            sentences=[sentence[start:start+800] for sentence in sentences for start in range(0,len(sentence),800)]
            vectors=self.embedding.embed(sentences); parents=[]; group=''
            for i,sentence in enumerate(sentences):
                if group and ((i>0 and float(vectors[i]@vectors[i-1])<.35) or len(group)+len(sentence)>1000): parents.append(group); group=''
                group+=sentence+'\n'
            if group: parents.append(group)
            for parent_idx,parent in enumerate(parents):
                pid=digest(encode([d['id'],d['version'],parent_idx,parent]).encode())[:24]
                for start in range(0,len(parent),300):
                    child=parent[start:start+400]
                    chunks.append({'chunk_id':digest(encode([pid,start,child]).encode())[:24],'parent_id':pid,'document_id':d['id'],'version':d['version'],'title':d['title'],'text':child,'parent':parent,'source':d['source'],'audience':d['audience'],'product_id':d.get('product_id'),'skus':d.get('skus',[])})
        with (self.root/'.writer.lock').open('w') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX); name=uuid.uuid4().hex; path=self.root/name; path.mkdir()
            index=faiss.IndexFlatIP(1024)
            if chunks: index.add(self.embedding.embed([c['text'] for c in chunks]))
            (path/'chunks.json').write_text(encode(chunks)); (path/'documents.json').write_text(encode(documents)); faiss.write_index(index,str(path/'index.faiss'))
            manifest={'id':name,'embedding':self.embedding.model,'dimension':1024,'count':len(chunks),'files':{f:digest((path/f).read_bytes()) for f in ['chunks.json','documents.json','index.faiss']}}
            (path/'manifest.json').write_text(encode(manifest)); self._load(name)
            pointer=self.root/('.current-'+name)
            with pointer.open('w') as f: f.write(name); f.flush(); os.fsync(f.fileno())
            os.replace(pointer,self.root/'CURRENT'); return manifest
    def _load(self,name=None):
        try:
            name=name or (self.root/'CURRENT').read_text()
            if not re.fullmatch('[a-f0-9]{32}',name): raise ValueError()
            path=self.root/name; m=json.loads((path/'manifest.json').read_text())
            if m['embedding']!=self.embedding.model or m['dimension']!=1024 or set(m['files'])!={'chunks.json','documents.json','index.faiss'}: raise ValueError()
            for f,h in m['files'].items():
                if digest((path/f).read_bytes())!=h: raise ValueError()
            chunks=json.loads((path/'chunks.json').read_text()); docs=json.loads((path/'documents.json').read_text()); index=faiss.read_index(str(path/'index.faiss'))
            if index.ntotal!=len(chunks) or index.d!=1024 or len(chunks)!=m['count']: raise ValueError()
            return m,chunks,docs,index
        except (OSError,ValueError,KeyError,RuntimeError): raise DomainError('index_integrity_failure',503) from None
    def search(self,query,role,limit=5,enhancement='none',enhance=None,document_id=None,product_id=None,
               *,sku_code=None,retrieval='hybrid',use_reranker=True):
        """在原问限定的知识范围内检索，显式 SKU 没有证据时返回空结果。

        retrieval/use_reranker 供离线对照脚本使用，线上 HTTP 与工具入口始终使用默认混合检索。
        """
        if retrieval not in {'hybrid','dense','sparse'}: raise ValueError('unknown retrieval mode')
        if enhancement not in {'none','rewrite','multi_query','hyde'}: raise DomainError('invalid_enhancement',422)
        m,chunks,docs,index=self._load(); valid={d['id']:d for d in docs if d.get('status')=='published' and d.get('verified') is True}
        ids=[i for i,c in enumerate(chunks) if c['document_id'] in valid and c['version']==valid[c['document_id']]['version'] and (c['audience']=='public' or role=='employee') and (document_id is None or c['document_id']==document_id) and (product_id is None or c.get('product_id')==product_id)]
        # 从当前可见的已发布知识元数据识别显式 SKU，避免相邻商品占用检索上下文。
        query_codes=set(re.findall(r'[a-z0-9]+(?:[._-][a-z0-9]+)*',query.casefold()))
        sku_matches=[
            i for i in ids if any(sku.casefold() in query_codes for sku in chunks[i].get('skus',[]))
        ]
        if sku_code is not None:
            requested=sku_code.strip().casefold()
            ids=[i for i in (sku_matches or ids) if requested in {sku.casefold() for sku in chunks[i].get('skus',[])}]
        elif sku_matches:
            ids=sku_matches
        queries=[query]
        if ids and enhancement!='none':
            if enhance is None: raise DomainError('enhancement_provider_required',503)
            added=enhance(enhancement,query)
            if not isinstance(added,list) or not 1<=len(added)<=3 or any(not isinstance(x,str) or not x or len(x)>1000 for x in added): raise DomainError('enhancement_invalid',503)
            queries+=added
        local_ranking=isinstance(self.embedding,HashEmbedding)
        trace={'snapshot':m['id'],'dense':retrieval!='sparse','sparse':retrieval!='dense','fusion':'rrf' if retrieval=='hybrid' else retrieval,'rerank':('test-overlap' if local_ranking else 'qwen3.7-text-rerank') if use_reranker else 'disabled','enhancement':enhancement,'query_count':len(queries),'eligible_chunks':len(ids),'parent_child':True,'product_id':product_id,'sku_scoped':sku_code is not None or bool(sku_matches)}
        if not ids: return {'items':[],'trace':trace}
        selected=[chunks[i] for i in ids]
        dense=None
        if retrieval!='sparse':
            dense=faiss.IndexFlatIP(1024)
            dense.add(np.array([index.reconstruct(i) for i in ids]))
        bm25=BM25Plus([tokenize(c['text']) or ['empty'] for c in selected]) if retrieval!='dense' else None
        scores={}
        for q in queries:
            rankings=[]
            if dense is not None:
                _,dense_ids=dense.search(self.embedding.embed([q]),min(20,len(ids)))
                rankings.append(dense_ids[0])
            if bm25 is not None:
                rankings.append(np.argsort(-bm25.get_scores(tokenize(q)))[:20])
            for ranking in rankings:
                for rank,i in enumerate(ranking): scores[int(i)]=scores.get(int(i),0)+1/(61+rank)
        candidates=sorted(scores,key=lambda i:-scores[i])[:15]
        candidate_texts=[selected[i]['text'] for i in candidates]
        ranked=self.reranker.rank(query,candidate_texts) if use_reranker else list(enumerate(scores[i] for i in candidates))
        if use_reranker and local_ranking and len(queries)>1 and not any(score>0 for _,score in ranked):
            # 原问只有「怎么喝」等简写时，使用已有改写识别词项，沿用同一候选范围。
            ranked=self.reranker.rank(' '.join(queries[1:]),candidate_texts)
        # 本地词项重合分数可比较：无明确范围时剔除远弱于最佳命中的片段。
        # 远程相关性分数不套用同一比例，沿用远程排序，仅排除非正分。
        floor=max((score for _,score in ranked),default=0)*.25 if use_reranker and local_ranking and not (product_id or document_id or sku_code is not None or sku_matches) else 0
        result=[]; seen=set()
        for offset,score in ranked:
            if score<=0 or score<floor: continue
            c=selected[candidates[offset]]
            if c['parent_id'] in seen: continue
            seen.add(c['parent_id']); result.append({**c,'content':c['parent'],'citation':f"{c['document_id']}@{c['version']}#{c['chunk_id']}",'score':score})
            if len(result)>=limit: break
        if (self.root/'CURRENT').read_text()!=m['id']: raise DomainError('knowledge_version_changed',409)
        return {'items':result,'trace':trace}
    def health(self,role='employee'):
        """知识健康诊断按audience过滤：customer角色不得看到内部文档及其元数据。"""
        m,chunks,docs,_=self._load()
        docs=[d for d in docs if d.get('audience')=='public' or role=='employee']
        visible={d['id'] for d in docs}; chunks=[c for c in chunks if c['document_id'] in visible]
        groups={}
        for d in docs: groups.setdefault(digest(d['content'].encode()),[]).append(d['id'])
        titles={}
        for d in docs:
            if d.get('status')=='published': titles.setdefault(d['title'],[]).append(d)
        conflicts=[{'title':title,'documents':[d['id'] for d in rows],'reason':'同标题的不同正文需人工核对'} for title,rows in titles.items() if len({d['content'] for d in rows})>1]
        return {'snapshot':m['id'],'documents':len(docs),'chunks':len(chunks),'duplicates':[v for v in groups.values() if len(v)>1],'potential_conflicts':conflicts,'semantic_conflict_verification':'由员工使用AI辅助审阅，不能自动代替人工结论','embedding':self.embedding.model,'scope_role':role}
