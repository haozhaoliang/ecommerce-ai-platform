"""用合成 SKU、固定文本和离线哈希向量对比 01 真实检索管线。"""
import argparse
import json
import math
import platform
from pathlib import Path
import statistics
import sys
import tempfile
from time import perf_counter

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'01-ai-customer-service/customer-service'))
from app.enterprise.rag import HashEmbedding, RAG

PRODUCTS=[
    ('保温杯','保温','容量为500毫升'), ('旅行壶','清洁','手洗后晾干'),
    ('冷泡茶','浸泡','冷藏四小时'), ('咖啡滤袋','冲泡','使用92度热水'),
    ('滤水壶','换芯','每月更换滤芯'), ('运动水瓶','饮水','容量为750毫升'),
    ('密封饭盒','储存','可放冷藏室'), ('咖啡托盘','维护','避免浸泡'),
    ('不锈钢杯','保养','用柔软海绵清洗'), ('随行茶壶','加热','不能微波加热'),
    ('双层玻璃杯','清洁','可手洗'), ('量杯','计量','有毫升刻度'),
]
QUESTIONS=[
    ('{name}的{topic}使用说明是什么？',False), ('请告诉我{name}怎么用',False),
    ('{sku}的{topic}说明',False), ('{sku}有哪些注意事项',False),
    ('这个怎么用？',True), ('这个型号能告诉我注意事项吗？',True),
    ('这件商品怎么维护？',True), ('前面那个的{topic}说明是什么？',True),
    ('想看{sku}的规格',False), ('{name}可以怎么处理？',False),
]


def fixture():
    documents=[]
    cases=[]
    for index,(name,topic,detail) in enumerate(PRODUCTS,1):
        sku=f'DEMO-EVAL-{index:02d}'
        document=f'eval-{index:02d}'
        documents.append(dict(id=document,version=1,content=f'{name}的{topic}使用指南。{detail}。咨询时以已审核的规格说明为准。',
            title=name,product_id=f'product-{index}',skus=[sku],source=f'synthetic://{document}',
            audience='public',status='published',verified=True))
        for position,(pattern,contextual) in enumerate(QUESTIONS,1):
            query=pattern.format(name=name,topic=topic,sku=sku)
            cases.append(dict(id=f'{document}-{position:02d}',query=query,target=document,
                reference=detail,context_sku=sku if contextual else None,
                rewrite=f'{name} {topic} {sku} 使用指南' if contextual else None))
    return documents,cases


def metrics(results,limit):
    total=len(results)
    ranks=[rank for rank,_ in results]
    latencies=[ms for _,ms in results]
    hits=sum(rank is not None for rank in ranks)
    return {
        'recall_at_k':hits/total,'precision_at_k':hits/(total*limit),
        'mrr':sum(1/rank for rank in ranks if rank)/total,
        'ndcg_at_k':sum(1/math.log2(rank+1) for rank in ranks if rank)/total,
        'median_ms':round(statistics.median(latencies),3),
        'p95_ms':round(sorted(latencies)[math.ceil(total*.95)-1],3),
    }


def run():
    documents,cases=fixture()
    variants={'dense':('dense',False,False,False),'sparse':('sparse',False,False,False),
        'hybrid':('hybrid',False,False,False),'hybrid_rerank':('hybrid',True,False,False),
        'full_fixture':('hybrid',True,True,True),'without_scope':('hybrid',True,False,True),
        'without_rewrite':('hybrid',True,True,False),'without_reranker':('hybrid',False,True,True)}
    limit=3
    results={}
    with tempfile.TemporaryDirectory() as tmp:
        rag=RAG(tmp,HashEmbedding())
        rag.build(documents)
        for name,(retrieval,rerank,scope,rewrite) in variants.items():
            measured=[]
            misses=[]
            for case in cases:
                started=perf_counter()
                added=case['rewrite'] if rewrite else None
                response=rag.search(case['query'],'customer',limit=limit,
                    retrieval=retrieval,use_reranker=rerank,sku_code=case['context_sku'] if scope else None,
                    enhancement='rewrite' if added else 'none',enhance=(lambda *_: [added]) if added else None)
                ms=(perf_counter()-started)*1000
                rank=next((rank for rank, hit in enumerate(response['items'],1) if hit['document_id']==case['target']),None)
                measured.append((rank,ms))
                if rank is None: misses.append(case['id'])
            results[name]={**metrics(measured,limit),'misses':misses}
    return {'cases':len(cases),'catalog_size':len(documents),'k':limit,
            'environment':platform.platform()+' Python '+platform.python_version(),
            'provider':'test-hash-1024 / BM25Plus / local overlap',
            'external_model_calls':0,'variants':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--dataset',type=Path)
    args=parser.parse_args()
    if args.dataset:
        documents,cases=fixture()
        args.dataset.write_text(json.dumps({'synthetic':True,'documents':documents,'cases':cases},ensure_ascii=False,indent=2)+'\n')
    report=json.dumps(run(),ensure_ascii=False,indent=2)+'\n'
    if args.output:
        args.output.write_text(report)
    else:
        print(report,end='')
