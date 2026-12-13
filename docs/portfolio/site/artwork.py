"""Draw the portfolio overviews as native, self-contained SVG."""
from html import escape
from pathlib import Path
import re
import textwrap
from unicodedata import east_asian_width

INK = "#142b49"
MUTED = "#4b6280"
EDGE = "#a7b7d0"
PAPER = "#f2f6fc"
ROOT = Path(__file__).resolve().parents[3]
ART = ROOT / "docs/portfolio/artwork"
COLORS = ("#345ba5", "#976124", "#694bc4", "#227655",
          "#415e84", "#8a5122", "#6349a9", "#10746d")


def txt(x, y, value, size=20, color=INK, weight=400):
    return (f'<text x="{x}" y="{y}" fill="{color}" '
            f'font-size="{size}" font-weight="{weight}">{escape(value)}</text>')


def rect(x, y, w, h, fill="white", stroke="#d3dff1", radius=14):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{fill}" stroke="{stroke}"/>')


def path(points, arrow=True):
    coords = " ".join(f"{x},{y}" for x, y in points)
    marker = ' marker-end="url(#arrow)"' if arrow else ""
    return f'<polyline points="{coords}" fill="none" stroke="{EDGE}" stroke-width="2.5"{marker}/>'


def svg(w, h, title, layers):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t" font-family="Arial,PingFang SC,Microsoft YaHei,sans-serif">
<title id="t">{escape(title)}</title>
<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M1 1L8 5L1 9" fill="none" stroke="{EDGE}" stroke-width="1.6"/></marker></defs>
{layers}
</svg>
'''


def wrap(value, cn, width):
    if cn:
        tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9_./-]*|.",value)
        lines=[]
        line=""
        units=0
        for token in tokens:
            cost=sum(2 if east_asian_width(char) in "WF" else 1 for char in token)
            if line and units+cost>width and token not in "，。；、！）":
                lines.append(line.rstrip())
                line=""
                units=0
            line+=token
            units+=cost
        return [*lines,line.rstrip()]
    return textwrap.wrap(value, width, break_long_words=False)


def heading(label, title, subtitle, color, w=920, h=625):
    return (rect(1, 1, w-2, h-2, PAPER, "#d0ddeb", 23)
            + rect(29, 29, 6, 94, color, color, 3)
            + txt(50, 48, label, 15, color, 700)
            + txt(50, 86, title, 34, INK, 700)
            + txt(50, 116, subtitle, 18, MUTED))


def card(x, y, w, h, label, title, description, color, cn):
    layers = rect(x, y, w, h) + txt(x+17, y+26, label, 14, color, 700)
    layers += txt(x+17, y+56, title, 22, INK, 700)
    for index, row in enumerate(wrap(description, cn, (w-34)//9)):
        layers += txt(x+17, y+83+(index*22), row, 16, MUTED)
    return layers


def project_cover(project, brand, lang):
    number = project["slug"][:2]
    color = COLORS[int(number)-1]
    cn = lang == "zh"
    title = brand["cn" if cn else "name"]
    body = heading("PROJECT " + number, title, project["theme"][lang], color, h=544)
    # The order encoded in the stage metadata is the reading order. 07 has two transports.
    if number == "07":
        coords = [(32, 151), (493, 151), (493, 330), (32, 330)]
        connectors = [[(427,220),(488,220)], [(691,294),(691,326)]]
        body += txt(47, 527, "独立传输路径：stdio 目录工具" if cn else "Independent transport: catalog stdio adapter", 16, color, 700)
    else:
        coords = [(32, 151), (493, 151), (493, 330), (32, 330)]
        connectors = [[(427,220),(488,220)],[(691,294),(691,326)],[(493,401),(432,401)]]
        body += txt(47, 527, brand["stack"], 16, color, 700)
    body += "".join(path(link) for link in connectors)
    for index, ((x, y), stage) in enumerate(zip(coords, project["stages"]), 1):
        label = "STDIO" if number == "07" and index == 4 else f"{index:02}"
        body += card(x, y, 395, 143, label, stage["title"][lang], stage["text"][lang], color, cn)
    return svg(920, 544, title, body)


def platform_map(lang):
    cn = lang == "zh"
    title = "八项目平台全景" if cn else "Eight projects. One commerce platform."
    subtitle = "内容与视频素材进入审核，已发布知识供客服与考核使用。" if cn else "Content and media enter review. Published knowledge serves support and assessment."
    body = heading("PLATFORM  /  SYSTEM MAP", title, subtitle, COLORS[0], h=676)
    positions = {"02":(31,147), "03":(31,267), "05":(258,207), "04":(482,207),
                 "01":(706,147), "06":(706,267), "07":(31,418), "08":(482,418)}
    # 07 and 08 have distinct interfaces and no fabricated edges into either business chain.
    for routes in [
        [(216,195),(237,195),(237,250),(252,250)],
        [(216,315),(237,315),(237,265),(252,265)],
        [(444,254),(476,254)], [(669,242),(689,242),(689,195),(700,195)],
        [(669,270),(689,270),(689,315),(700,315)],
    ]:
        body += path(routes)
    short = {"01":("客服智能体","Support Agent"),"02":("内容运营","Content Ops"),
        "03":("直播切片","Video Clipping"),"04":("知识治理","Knowledge Review"),
        "05":("素材交付","Asset Delivery"),"06":("销售考核","Sales Assessment"),
        "07":("MCP 工具与模型网关","MCP Tool and Model Gateway"),
        "08":("SFT 数据与离线评估","SFT Data and Evaluation")}
    group = {
      "02":("运营文案", "Approved draft"),"03":("导出的短片","Exported clip"),
      "05":("SKU · 素材待审","SKU · Asset review"),"04":("审核 · 版本发布","Review · Publication"),
      "01":("可信快照 · 引用","Snapshot · Citation"),"06":("共享数据层 · 出题","Shared data · Quiz"),
      "07":("HTTP 四服务 · 独立 stdio 目录工具","Four HTTP services · Separate stdio catalog"),
      "08":("授权数据 · 脱敏拆分 · EM / F1","Authorized data · Sanitized split · EM / F1"),
    }
    for number, (x,y) in positions.items():
        support = int(number)>=7
        body += rect(x,y,407 if support else 185,101)
        color = COLORS[int(number)-1]
        body += txt(x+13,y+24,number,14,color,700)
        body += txt(x+13,y+52,short[number][0 if cn else 1],18 if cn else 16,INK,700)
        body += txt(x+13,y+78,group[number][0 if cn else 1],15 if cn else 14,MUTED)
    body += txt(31,391,"独立服务与离线工具" if cn else "Independent tools and offline data workflows",18,INK,700)
    body += rect(31,550,858,93,"#e6eefc", "#d2def4")
    body += txt(48,580,"关系说明" if cn else "Reading the map",16,COLORS[0],700)
    body += txt(48,610,"实线表示已有业务交接。04–06 共享后端，06 读取共享数据层。" if cn else
                "Arrows show implemented handoffs. 04–06 share an API backend. 06 reads the shared data layer.",16,MUTED)
    return svg(920,676,title,body)


def rag_map(lang):
    cn = lang == "zh"
    title = "Hybrid RAG · 在线检索与引用" if cn else "Hybrid RAG · online retrieval and citations"
    body = heading("PROJECT 01  /  RETRIEVAL",title,"按实际运行顺序阅读各编号" if cn else
                   "Follow the numbered steps in runtime order.", COLORS[0], h=685)
    steps = [
        ("限定知识范围","Scope trusted knowledge","授权快照 · 发布状态 · 显式 SKU","Authorized snapshot · Published version · Explicit SKU"),
        ("查询增强","Enhance the query","保留原问，按配置追加校验过的改写","Keep original input. Optionally append vetted rewrites."),
        ("稠密检索","Dense retrieval","逐查询执行向量化，再查 FAISS","Embed each query, then search FAISS."),
        ("稀疏检索","Sparse retrieval","同一查询接着执行 BM25Plus","Run BM25Plus next for the same query."),
        ("候选融合","Fuse candidates","RRF 融合，按配置重排并去重","Fuse with RRF. Apply configured scoring and deduplication."),
        ("生成与校验","Generate and validate","预算内组装证据，校验最终引用","Build bounded context and validate final citations."),
    ]
    coords=[(32,153),(492,153),(492,315),(32,315),(32,477),(492,477)]
    for line in [[(427,223),(487,223)],[(689,296),(689,311)],[(492,385),(433,385)],
                 [(225,458),(225,473)],[(427,547),(487,547)]]:
        body += path(line)
    for index, ((x,y),(a,b,c,d)) in enumerate(zip(coords,steps),1):
        body += card(x,y,395,143,f"{index:02}",a if cn else b,c if cn else d,COLORS[3 if index in (3,4) else 0],cn)
    body += txt(36,653,"范围为空时跳过增强。知识版本变化时拒绝使用过期证据。" if cn else
                "An empty scope skips enhancement. A changed knowledge version invalidates stale evidence.",16,MUTED)
    return svg(920,685,title,body)


def write_art(projects, brands):
    ART.mkdir(exist_ok=True)
    for lang in ("en","zh"):
        (ART/f"platform-{lang}.svg").write_text(platform_map(lang), encoding="utf-8")
        (ART/f"platform-mobile-{lang}.svg").write_text(platform_mobile(lang), encoding="utf-8")
        (ART/f"01-agent-{lang}.svg").write_text(agent_map(lang), encoding="utf-8")
        (ART/f"01-rag-{lang}.svg").write_text(rag_map(lang), encoding="utf-8")
        for project in projects:
            number=project["slug"][:2]
            (ART/f"{number}-overview-{lang}.svg").write_text(
                project_cover(project,brands[number],lang), encoding="utf-8")


def agent_map(lang):
    cn = lang == "zh"
    t = "Hybrid Agent · 实际编排" if cn else "Hybrid Agent · runtime orchestration"
    sub = "会话、LangGraph 循环、工具与证据" if cn else "Session ownership, LangGraph loop, tools and evidence"
    layer = heading("PROJECT 01  /  ORCHESTRATION",t,sub,COLORS[0], h=715)
    layer += rect(28,278,864,286,"#e6eefc","#becfeb",18)
    layer += txt(49,309,"LangGraph · 一个 Agent" if cn else "LangGraph · one Agent",17,COLORS[0],700)
    layer += path([(461,255),(461,278),(240,278),(240,334)])
    layer += path([(395,385),(519,385)])
    layer += path([(519,469),(396,469)])
    layer += path([(690,510),(690,590)])
    layer += path([(230,512),(230,589)])
    layer += txt(420,370,"调用" if cn else "Call",15,MUTED,700)
    layer += txt(420,450,"结果 / 计划" if cn else "Result / plan",13,MUTED,700)
    layer += card(231,140,457,114,"SESSION","用户会话与消息" if cn else "Owned session and message",
                  "绑定任务、限制历史，对继承的证据做清理。" if cn else
                  "Bind task ownership and bound inherited context.",COLORS[0],cn)
    layer += card(49,334,346,175,"MODEL","决策与预算" if cn else "Decide and budget",
                  "基于已授权工具 Schema 决策。Hybrid Auto 默认响应式。" if cn else
                  "Select from allowed tool schemas. Hybrid Auto starts reactive.",COLORS[0],cn)
    layer += card(520,334,346,175,"EXECUTE","校验并执行" if cn else "Validate and execute",
                  "校验身份、期限和工具次数，再运行 RAG、实时事实或记忆工具。" if cn else
                  "Check owner, deadline and tool ceiling. Run knowledge, facts or memory tools.",COLORS[6],cn)
    layer += card(49,591,346,101,"BUDGET","未完成" if cn else "Incomplete",
                  "取消、超时或预算耗尽" if cn else "Cancel, deadline or budget", "#a0444c",cn)
    layer += card(520,591,346,101,"FINISH","验证并保存" if cn else "Verify and persist",
                  "通过后保存回答和引用" if cn else "Persist validated answer and citations",COLORS[3],cn)
    return svg(920,715,t,layer)


def platform_mobile(lang):
    cn = lang == "zh"
    title = "八项目平台全景" if cn else "Platform map"
    body = rect(1,1,418,764,PAPER,"#d0ddeb",18)
    body += txt(21,33,"ECOMMERCE AI  /  SYSTEM MAP",13,COLORS[0],700)
    body += txt(21,69,title,28,INK,700)
    nodes = [
        (18,95,180,"02","内容运营","Content Ops"),
        (222,95,180,"03","直播切片","Video Clipping"),
        (54,204,312,"05","素材交付 · 人工审核","Asset Delivery · Review"),
        (54,300,312,"04","知识审核 · 发布版本","Knowledge · Publish"),
        (18,406,180,"01","客服 · 知识快照","Support · Snapshot"),
        (222,406,180,"06","考核 · 共享数据","Assessment · Data"),
        (18,551,384,"07","MCP 网关 · 独立 stdio","MCP Gateway · Separate stdio"),
        (18,644,384,"08","SFT 数据 · 离线评估","SFT Data · Offline evaluation"),
    ]
    for routes in [[(108,161),(108,183),(174,183),(174,200)],
                   [(312,161),(312,183),(246,183),(246,200)],
                   [(210,272),(210,295)],[(180,368),(180,384),(108,384),(108,402)],
                   [(239,368),(239,384),(312,384),(312,402)]]:
        body += path(routes)
    for x,y,w,number,zh,en in nodes:
        body += rect(x,y,w,67)
        body += txt(x+13,y+23,number,13,COLORS[int(number)-1],700)
        body += txt(x+13,y+48,zh if cn else en,17 if cn else 15,INK,700)
    body += txt(18,529,"独立服务与离线工具" if cn else "Independent tools and offline workflows",17,INK,700)
    body += txt(18,744,"04–06 共用后端，06 读取共享数据层。" if cn else
                "04–06 share an API. 06 reads the shared data layer.",13,MUTED)
    return svg(420,766,title,body)
