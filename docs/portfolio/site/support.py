"""01 可信商品客服作品集图解及技术栈说明。"""
from artwork import ART, INK, MUTED, path, rect, svg, txt, wrap
from support_detail import INDEX, fusion

NAVY = "#12294d"
BLUE = "#345ba5"
GREEN = "#267650"
VIOLET = "#7052ad"
AMBER = "#95631d"
RED = "#aa4444"
SRC = "01-ai-customer-service/customer-service/app/enterprise/"
DOC = "docs/projects/01-grounded-commerce-support/diagrams/"

STACK = (
    ("FastAPI / SQLite", "会话、任务和本地检查点；Integrated 的商品事实来自共享业务 API。",
     "Serve sessions and tasks and persist local checkpoints. Integrated reads commerce facts from the shared API.", SRC+"application.py"),
    ("LangGraph / Function Calling", "model 选择工具，execute 校验身份、约束和预算；结果回到同一 Agent。",
     "model selects an allowed tool and execute checks ownership, constraints and budgets before returning its result.", SRC+"agent.py"),
    ("SKU / Query Rewrite", "先取显式 SKU 范围交集，再按配置改写；始终保留原问，范围为空则跳过改写。",
     "Intersect the explicit SKU scope before optional rewrite. Keep the original query and skip rewriting on empty scope.", SRC+"rag.py"),
    ("FAISS / BM25Plus", "对每个查询先用向量相似度召回语义候选，再用 BM25Plus 查关键词命中。",
     "For each query, retrieve dense semantic candidates with FAISS and then lexical candidates with BM25Plus.", SRC+"rag.py"),
    ("RRF / Rerank", "RRF 按候选名次融合；重排按配置选择打分方式并去重，再复核知识版本。",
     "Fuse ranked candidates with RRF, use configured scoring and deduplicate, then recheck the knowledge version.", DOC+"rrf-rerank.mmd"),
    ("Context Budget / Citation Validation", "在 Token 预算内拼装证据；Finish 只接受已选且授权、有效的引用。",
     "Assemble evidence within the token budget and validate the selected, authorized citations before finishing.", SRC+"agent.py"),
    ("product_facts / observed_at", "查询有效售价和分地点库存。库存过期时保留有效售价，明确库存无法确认。",
     "Read current price and location availability. If inventory observations are stale, keep valid price and report the stock gap.", DOC+"trusted-evidence.mmd"),
)

# 图解只呈现现有实现。正文与图注通过同一份图表目录连接原始 Mermaid 和源码。
FIGURES = {
    "index": INDEX,
    "fusion": ("RRF 与 Rerank · 公式和实验", "RRF and reranking · formula and results", "", "", "rrf-rerank", ()),
    "overview": ("可信商品客服 Agent", "Grounded Commerce Support",
                 "知识说明有出处，售价库存有时效。", "Cited knowledge and time-sensitive commerce facts.",
                 "hybrid-agent", (
        (BLUE, "会话与接入", "Session and access", "FastAPI · 会话所有者、消息与任务上下文。SQLite 保存本地检查点。",
         "FastAPI handles the owned session and task context. SQLite stores local checkpoints."),
        (BLUE, "Hybrid Agent", "Hybrid Agent", "LangGraph 通过 model → execute 在一个 Agent 内选工具、执行并处理结果。",
         "LangGraph coordinates tool selection, execution and results inside one Agent."),
        (GREEN, "知识检索", "Knowledge retrieval", "受 SKU 范围限制。先 FAISS，再 BM25Plus，最后按 RRF 融合名次。",
         "Stay within SKU scope. Run FAISS, then BM25Plus, and fuse the ranks with RRF."),
        (VIOLET, "业务事实直查", "Live commerce facts", "Integrated 用 product_facts 获取当前售价和分地点库存。",
         "Integrated uses product_facts for current price and location availability."),
        (AMBER, "可信回答", "Grounded answer", "引用携带知识 ID 与版本。事实缺失或过期时，明确告诉用户哪些项不可确认。",
         "Citations carry the knowledge ID and version. State gaps when facts are missing or stale."),
    )),
    "agent": ("Hybrid Agent · 工具执行循环", "Hybrid Agent · tool execution loop",
              "从会话权限到证据校验与回答落库。", "From session ownership to citation validation.",
              "hybrid-agent", (
        (BLUE, "准备会话", "Prepare the session", "会话携带用户身份和历史。过滤继承证据，构建有界上下文；SQLite 保存任务检查点。",
         "Bind the owner and trim history. Sanitize inherited evidence. SQLite stores the task checkpoint."),
        (BLUE, "model → execute", "model → execute", "model 预检 Token 与模型调用额度，并从授权 Schema 选工具。execute 校验身份、期限和工具预算。",
         "model preflights tokens and model-call limits. execute checks ownership, deadline and tool-call limits."),
        (VIOLET, "结果回到 model", "Tool result returns to model", "knowledge_search、product_facts 或记忆结果返回 model。Hybrid Auto 可通过 request_plan 转入规划。",
         "Return knowledge_search, product_facts or memory to model. Hybrid Auto can plan via request_plan."),
        (AMBER, "Finish → 证据校验", "Finish → validate evidence", "通过后保存回答和引用；校验失败可有界纠正。取消、超时或预算耗尽时标记未完成。",
         "Persist valid answers and citations. Verification can trigger bounded correction. Cancel, deadline or budget may leave work incomplete."),
    )),
    "rag": ("Hybrid RAG · 混合检索与引用", "Hybrid RAG · retrieval and citations",
            "按编号阅读。FAISS 与 BM25Plus 顺序执行。", "Read in sequence. FAISS runs before BM25Plus.",
            "hybrid-rag", (
        (GREEN, "先限定可信知识与 SKU", "Scope knowledge and the SKU", "Integrated 检查授权快照。按发布版本和显式 SKU 约束过滤；无匹配时结束本次检索。",
         "Integrated checks the authorized snapshot and filters by published version and explicit SKU. Empty scope ends retrieval."),
        (BLUE, "再做可选 Query Rewrite", "Optionally rewrite the query", "保留原问，可追加 1–3 条合法查询。范围为空时直接返回空结果，跳过增强。",
         "Keep the original query. Optionally append 1–3 vetted variants. Empty scope skips enhancement."),
        (GREEN, "先执行 FAISS", "Run FAISS first", "查询向量进入 FAISS IndexFlatIP（1024 维），在允许范围内取最多 20 个候选。",
         "Embed each query. FAISS IndexFlatIP (1024 dimensions) takes up to 20 eligible candidates."),
        (GREEN, "再执行 BM25Plus", "Run BM25Plus next", "同一查询接着用 BM25Plus 对可见子块打分，取最多 20 个关键词候选。",
         "BM25Plus scores eligible child chunks for the same query and returns up to 20 candidates."),
        (VIOLET, "RRF 融合与可选重排", "Fuse with RRF and optionally rerank", "RRF 融合两路排名取前 15。按配置重排，再按 parent_id 去重并返回父块。",
         "Fuse ranks with RRF, keep 15 and apply configured reranking. Deduplicate and return parent text."),
        (AMBER, "组装上下文与 Citations", "Assemble context and citations", "CURRENT 变更则返回 409。版本一致时，预算内组装证据，Finish 验证最终选中的引用。",
         "Return 409 if CURRENT changed. Otherwise, bound evidence context and validate selected citations at Finish."),
    )),
    "facts": ("实时售价与库存 · product_facts", "Live price and stock · product_facts",
              "Integrated 纯询价与查库存路径。", "Integrated path for direct price or stock inquiries.",
              "trusted-evidence", (
        (BLUE, "判断直查意图", "Recognize a direct inquiry", "纯询价或查库存走 product_facts，工具权限移除 purchase_quote / purchase_plan。",
         "Direct price or stock questions use product_facts. Purchase quote and plan tools are removed."),
        (VIOLET, "校验 SKU 与有效售价", "Validate the SKU and price", "从共享业务 API 获取当前有效售价。售价不可核实时，不作为可信事实返回。",
         "Read current price from the shared commerce API. Unverifiable price is excluded from trusted facts."),
        (GREEN, "单独检查库存时效", "Check inventory freshness", "校验分地点 observed_at。库存观测新鲜时可以一并返回有效售价与库存。",
         "Check location observed_at. Current observations can accompany verified price as available stock."),
        (RED, "库存过期 · 保留有效售价", "Stale stock · keep valid price", "返回有效售价并说明库存暂无法确认，同 SKU 不因过期重试或改走报价。",
         "Keep valid price and state that stock is unconfirmed. Staleness does not trigger another same-SKU call or a quote."),
    )),
}


def draw(name, lang, mobile):
    if name == "fusion":
        return fusion(lang, mobile)
    zh = lang == "zh"
    title_zh, title_en, note_zh, note_en, _, steps = FIGURES[name]
    title = title_zh if zh else title_en
    note = note_zh if zh else note_en
    width = 420 if mobile else 920
    columns = 1 if mobile else 2
    row_width = 380 if mobile else 408
    gap = 18 if mobile else 29
    height = 146
    last = (len(steps) - 1) // columns
    total_height = 138 + (last + 1)*(height+gap) + 12
    layers = rect(1,1,width-2,total_height-2,"#eff4fb","#cbd9ed",20)
    layers += rect(8,8,width-16,116,NAVY,NAVY,15)
    layers += txt(23,34,"01  /  "+("技术图解" if zh else "TECHNICAL WALKTHROUGH"),14,"#c3d9ff",700)
    for i, line in enumerate(wrap(title,zh,34 if mobile else 78)):
        layers += txt(23,66+i*27,line,23 if mobile else 32,"#ffffff",700)
    layers += txt(23,112,note,13 if mobile else 16,"#dce8ff")
    locations = []
    for i in range(len(steps)):
        row,col=divmod(i,columns)
        if row % 2 and columns == 2 and name != "overview":
            col=1-col
        locations.append((20 if mobile else 36+col*440,138+row*(height+gap)))
    if name in ("rag","agent","facts","index"):
        for index, ((x,y),(next_x,next_y)) in enumerate(zip(locations,locations[1:])):
            if name == "agent" and index == 2 and not mobile:
                continue
            if y==next_y:
                a,b=(x+row_width+2,next_x-4) if x<next_x else (x-2,next_x+row_width+4)
                layers+=path([(a,y+65),(b,y+65)])
            else:
                middle=x+row_width//2
                layers+=path([(middle,y+height+2),(middle,next_y-4)])
    if name == "overview" and not mobile:
        x,y=locations[0]
        left,right=x+row_width//2,locations[1][0]+row_width//2
        row_two,row_three=locations[2][1],locations[4][1]
        layers += path([(x+row_width+2,y+66),(locations[1][0]-4,y+66)])
        layers += path([(right,y+height+2),(right,row_two-4)])
        layers += path([(right,row_two-15),(left,row_two-15),(left,row_two-4)])
        layers += path([(left,row_two+height+2),(left,row_three-4)])
        layers += path([(right,row_two+height+2),(right,row_three-4)])
    if name == "agent" and not mobile:
        x,y=locations[1]
        _, result_y=locations[2]
        layers += path([(x+row_width,result_y+56),(x+row_width+19,result_y+56),
                        (x+row_width+19,y+91),(x+row_width+3,y+91)])
        layers += path([(x,y+100),(456,y+100),(456,result_y+97),(447,result_y+97)])
    for i, ((x,y),(color,zh_head,en_head,zh_text,en_text)) in enumerate(zip(locations,steps),1):
        card_width = 2*row_width+32 if name == "overview" and not mobile and i == len(steps) else row_width
        layers += rect(x,y,card_width,height,"#ffffff","#cddbef",13)
        layers += rect(x+15,y+13,27,25,color,color,6)
        layers += txt(x+19,y+31,f"{i:02}",13,"#fff",700)
        layers += txt(x+51,y+31,zh_head if zh else en_head,17 if mobile else 19,INK,700)
        for j, row in enumerate(wrap(zh_text if zh else en_text,zh,40)):
            layers += txt(x+17,y+64+j*21,row,15 if mobile else 17,MUTED)
    return svg(width,total_height,title,layers)


def write_support():
    for name in FIGURES:
        for lang in ("en","zh"):
            for mobile in (False,True):
                variant = "-mobile" if mobile else ""
                (ART / f"01-{name}{variant}-{lang}.svg").write_text(draw(name,lang,mobile),encoding="utf-8")
