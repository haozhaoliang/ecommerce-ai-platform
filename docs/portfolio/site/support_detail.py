"""Additional project 01 diagrams with source facts and an offline comparison."""
import json
from artwork import ROOT, INK, MUTED, rect, svg, txt, wrap

NAVY = "#12294d"
BLUE = "#345ba5"
GREEN = "#267650"
VIOLET = "#7052ad"
RED = "#aa4444"

INDEX = (
    "知识索引 · 父子分块与可校验快照", "Knowledge index · parent/child chunks",
    "构建索引的独立流程。问答从 CURRENT 读取已建索引。", "Index build is separate from the online query path.",
    "hybrid-rag", (
        (BLUE, "接收已发布知识", "Accept published knowledge",
         "只接收已发布且已验证的文档，要求受众和来源字段。",
         "Include published, verified documents with audience and source metadata."),
        (GREEN, "Embedding · 组织父块", "Embed and group parent text",
         "按句切分并向量化。相邻相似度低于 0.35 时开启新父块。",
         "Embed sentences. Start a new parent when adjacent similarity drops below 0.35."),
        (GREEN, "子块入索引", "Index child chunks",
         "以 400 字符窗口、300 字符步长切子块，保留 parent_id、文档版本和 SKU。向量进入 FAISS。",
         "Use 400-character windows with a stride of 300. Store parent ID, version and SKU. Index vectors in FAISS."),
        (VIOLET, "校验后切换 CURRENT", "Validate and publish CURRENT",
         "校验 Manifest 文件摘要、向量维度及条数，原子切换 CURRENT 指针。",
         "Verify file hashes, dimensions and record counts, then atomically switch CURRENT."),
    ),
)


def fusion(lang, mobile):
    zh = lang == "zh"
    def localized(cn, en):
        return cn if zh else en
    w = 420 if mobile else 920
    h = 683 if mobile else 599
    title = localized("RRF 与 Rerank · 公式和实验", "RRF and reranking · formula and results")
    body = rect(1,1,w-2,h-2,"#eff4fb","#cbd9ed",20)
    body += rect(8,8,w-16,93,NAVY,NAVY,15)
    body += txt(23,34,localized("01 / 排名融合","01 / RANK FUSION"),14,"#c3d9ff",700)
    for i, line in enumerate(wrap(title,zh,35 if mobile else 80)):
        body += txt(23,66+i*23,line,21 if mobile else 30,"#ffffff",700)
    body += rect(20,118,w-40,249)
    body += txt(37,149,localized("RRF 候选排名 · 演算示例","RRF candidates · worked example"),20,BLUE,700)
    body += txt(37,181,"score(d) = Σ 1 / (60 + rank₁(d))",20,INK,700)
    body += txt(37,210,localized("rank₁ 从 1 起算。未进入某一路排名的候选不加分。","Rank starts at 1. Missing ranks add zero."),13,MUTED)
    columns = (37,119,199,290) if mobile else (37,230,425,650)
    for x, label in zip(columns,(localized("候选","Item"),"FAISS","BM25Plus","RRF")):
        body += txt(x,243,label,15,VIOLET,700)
    rankings = {"A":(1,2),"B":(2,1),"C":(3,None)}
    for i,(item,ranks) in enumerate(rankings.items()):
        value=sum(1/(60+rank) for rank in ranks if rank is not None)
        data=(item,*(str(rank) if rank is not None else "—" for rank in ranks),f"{value:.5f}")
        for x,label in zip(columns,data):
            body += txt(x,271+i*27,label,15,INK)
    body += txt(37,351,localized("融合保留前 15 个候选。A 和 B 同分。","Fusion keeps 15 candidates. A and B tie in this example."),13,MUTED)
    results=json.loads((ROOT/"docs/evaluation/retrieval-offline.json").read_text())
    body += rect(20,382,w-40,h-402)
    body += txt(37,416,localized(f"离线对照 · {results['cases']} 条合成查询",f"Offline · {results['cases']} synthetic queries"),19,BLUE,700)
    for i,(kind,cn,en,color) in enumerate([
        ("dense","纯稠密","Dense only",BLUE),("sparse","纯稀疏","Sparse only",VIOLET),
        ("hybrid","混合 RRF","Hybrid RRF",GREEN),("hybrid_rerank","混合 + 本地词项重排","Hybrid + local overlap rerank",RED),
    ]):
        score=results["variants"][kind]["recall_at_k"]
        y=444+i*(49 if mobile else 29)
        bar_x=37 if mobile else 317
        bar_w=279 if mobile else 438
        bar_y=y+7 if mobile else y-11
        body += txt(37,y,localized(cn,en),14,INK,700)
        body += rect(bar_x,bar_y,bar_w,10,"#e6eef9","#e6eef9",4)
        body += rect(bar_x,bar_y,round(bar_w*score),10,color,color,4)
        body += txt(bar_x+bar_w+10,bar_y+11,f"{score:.1%}",14,INK,700)
    body += txt(37,h-35,localized("Recall@3 · 合成数据检索结果","Recall@3 · retrieval on a synthetic dataset"),13,MUTED)
    return svg(w,h,title,body)
