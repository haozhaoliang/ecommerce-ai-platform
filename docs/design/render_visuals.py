#!/usr/bin/env python3
"""Render documentation-only visual assets without changing Mermaid control/data flow."""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "docs/design"
ASSETS = DESIGN / "assets"
PALETTE = json.loads((DESIGN / "components/palette.json").read_text())
PROJECTS = json.loads((DESIGN / "components/projects.json").read_text())
FIGURES = json.loads((DESIGN / "components/figures.json").read_text())
FONT = "Arial, PingFang SC, Microsoft YaHei, Noto Sans CJK SC, sans-serif"
INK = "#152840"
MUTED = "#52637A"
LINE = "#D7E0EB"
PAPER = "#EFF4FB"
NAVY = "#12294D"
HEADER = "#C3D9FF"


def tx(x, y, value, size=18, color=INK, weight=400, extra=""):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}"{extra}>{escape(str(value))}</text>')


def box(x, y, w, h, fill="#fff", stroke=LINE, radius=14):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
            f'fill="{fill}" stroke="{stroke}"/>')


def line(x1, y1, x2, y2, color=LINE, width=1):
    return f'<path d="M{x1} {y1}L{x2} {y2}" fill="none" stroke="{color}" stroke-width="{width}"/>'


def svg(w, h, title, body, desc="", digest=None):
    metadata = f' data-source-sha256="{digest}"' if digest else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" role="img" aria-labelledby="visual-title visual-desc" '
            f'font-family="{FONT}"{metadata}>\n<title id="visual-title">{escape(title)}</title>'
            f'<desc id="visual-desc">{escape(desc or title)}</desc>\n{body}\n</svg>\n')


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def glyph(kind, x, y, scale=1, color="#DBE8FD"):
    paths = {
        "platform": '<path d="M13 28h74M13 53h74M13 78h74M33 28v50M67 28v50"/><rect x="7" y="15" width="86" height="74" rx="14"/><rect x="42" y="42" width="16" height="22" rx="5" fill="#345BA5"/>',
        "agent": '<rect x="35" y="36" width="30" height="25" rx="7"/><path d="M50 36V20H22m28 41v22h24m-46-36H12m60 0h15"/><circle cx="15" cy="20" r="6"/><circle cx="81" cy="83" r="6"/>',
        "review": '<rect x="22" y="16" width="58" height="69" rx="10"/><path d="m31 43 8 8 16-17m-24 33h35m-5-23h6"/>',
        "media": '<rect x="11" y="22" width="79" height="56" rx="10"/><path d="m42 38 20 11-20 12zM16 87h69m-51-5v10m29-10v10"/>',
        "knowledge": '<path d="M23 14h38l15 15v56H23zM61 14v16h15M34 47h30M34 60h30M34 72h20"/>',
        "asset": '<path d="m14 31 36-19 36 19v39L50 89 14 70zM14 31l36 20 36-20M50 51v38M33 22l35 20"/>',
        "gateway": '<rect x="18" y="19" width="64" height="25" rx="8"/><path d="M50 44v20M15 64h70M15 64v14m24-14v14m22-14v14m24-14v14"/><path d="M11 79h8m16 0h8m14 0h8m16 0h8"/>',
        "dataset": '<rect x="10" y="16" width="80" height="70" rx="10"/><path d="M10 39h80M10 62h80M37 16v70M63 16v70"/><path d="M10 70h80" opacity=".38"/>'
    }
    return (f'<g transform="translate({x} {y}) scale({scale})" fill="none" stroke="{color}" '
            f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">{paths[kind]}</g>')


def render_brand():
    w, h = 960, 266
    title = "E-Commerce AI Platform"
    hero = box(1, 1, w-2, h-2, "#142842", "#253F60", 26)
    hero += box(744, 40, 166, 174, "#1C3556", "#365578", 24)
    hero += glyph("platform", 768, 67, 1.17)
    hero += tx(44, 55, "ENTERPRISE AI OPERATIONS", 20, "#AEC8F4", 700, ' letter-spacing="2"')
    hero += tx(44, 123, title, 49, "#FFFFFF", 700)
    hero += tx(47, 167, "Grounded agents, governed knowledge and media workflows", 22, "#D0DFF2")
    hero += line(48, 206, 682, 206, "#395571")
    hero += tx(47, 234, "CATALOG  /  CONTENT  /  KNOWLEDGE  /  SERVICE", 16, "#AEC8F4", 700, ' letter-spacing="1.5"')
    save(ASSETS/"platform.svg", svg(w,h,title,hero,"Enterprise AI Operations. Grounded agents, governed knowledge and media workflows."))
    for number,project in PROJECTS.items():
        color=PALETTE[project["family"]]
        for locale in ("en","cn"):
            w,h=920,192
            title=project["cn"] if locale=="cn" else project["name"]
            desc=project["description_cn"] if locale=="cn" else project["description"]
            hero=box(1,1,w-2,h-2,"#F2F5F9",LINE,24)
            hero+=box(714,22,168,148,color["fill"],color["ink"],20)
            hero+=glyph(project["glyph"],750,46,.92,color["ink"])
            hero+=tx(28,46,("项目 " if locale=="cn" else "PROJECT ")+number,19,color["ink"],700,' letter-spacing="1.6"')
            hero+=tx(26,99,title,36,INK,700)
            hero+=tx(28,134,desc,22,MUTED)
            hero+=tx(28,165,project["stack"],17,color["ink"],700)
            save(ASSETS/f"hero-{number}-{locale}.svg",svg(w,h,title,hero,desc))
        w,h=620,186
        name=project["name"]
        card=box(1,1,w-2,h-2,"#FFFFFF",LINE,18)
        card+=box(20,22,55,37,color["fill"],color["ink"],9)
        card+=tx(32,48,number,24,color["ink"],700)
        card+=tx(92,48,name,27 if len(name)<28 else 24,INK,700)
        card+=tx(92,82,project["cn"],24,INK,700)
        card+=glyph(project["glyph"],548,73,.54,color["ink"])
        card+=tx(24,122,project["description"],21,MUTED)
        card+=line(24,141,594,141)
        card+=tx(24,168,project["stack"],19,color["ink"],700)
        save(ASSETS/f"card-{number}.svg",svg(w,h,name,card,f'{number} · {name} · {project["cn"]} · {project["stack"]}'))


def badge(x, y, label, key):
    palette=PALETTE[key]
    w=16+len(label)*8
    return box(x,y,w,27,palette["fill"],palette["fill"],7)+tx(x+9,y+19,label,15,palette["ink"],700),w


def evidence_panel(slug, w, y):
    if slug not in {"rrf-rerank","query-rewrite","hybrid-agent","hybrid-rag","function-calling"}:
        return "",0
    x=26
    if slug=="rrf-rerank":
        data=json.loads((ROOT/"docs/evaluation/retrieval-offline.json").read_text())
        variants=[("Hybrid RRF", "hybrid","knowledge"),("RRF + local overlap","hybrid_rerank","error")]
        h=263
        body=box(x,y,w-2*x,h,"#FFFFFF",LINE)
        body+=tx(x+16,y+27,"RRF ranking example / 排名示例",19,INK,700)
        columns=(x+17,x+85,x+170,x+257)
        for cx,label in zip(columns,("Chunk","FAISS","BM25Plus","RRF score")):
            body+=tx(cx,y+53,label,14,MUTED,700)
        for index,row in enumerate((("A","1","4","0.03202"),("B","—","2","0.01613"))):
            for cx,value in zip(columns,row):
                body+=tx(cx,y+76+index*20,value,16,INK,700 if cx==columns[-1] else 400)
        body+=tx(x+16,y+120,f"Recall@3  ·  {data['cases']} synthetic queries / 合成检索",17,INK,700)
        for index,(label,key,style) in enumerate(variants):
            value=data["variants"][key]["recall_at_k"]
            row_y=y+141+index*36
            bar=w-2*x-210
            body+=tx(x+16,row_y+15,label,14,MUTED,700)
            body+=box(x+167,row_y,bar,16,"#EDF0F4","#EDF0F4",7)
            body+=box(x+167,row_y,bar*value,16,PALETTE[style]["ink"],PALETTE[style]["ink"],7)
            body+=tx(w-x-11,row_y+15,f"{value:.3f}",15,PALETTE[style]["ink"],700,' text-anchor="end"')
        body+=tx(x+16,y+229,"RRF = Σ 1 / (60 + rank), with rank starting at 1",15,MUTED)
        body+=tx(x+16,y+249,"Local overlap lowered recall; synthetic retrieval only.",15,PALETTE["error"]["ink"],700)
        return body,h
    examples={
        "query-rewrite":("Scope regression / 范围回归实例",[
            "Input: 保温杯容量 · exact SKU: TEST-A",
            "Rewrite fixture: TEST-B 保温杯容量700毫升",
            "Search only TEST-A; original query retained.",
            "Unknown or conflicting scope → no hits, no rewrite."]),
        "hybrid-agent":("Execution layers / 执行分层",[
            "Session → bounded context and current identity",
            "Agent → model and execute, with budgets",
            "Tools → knowledge, facts and optional memory",
            "Output → evidence verification and persistence"]),
        "hybrid-rag":("Retrieval order / 顺序",[
            "Filter eligible knowledge before rewriting.",
            "For each variant: FAISS first, then BM25Plus.",
            "Fuse ranks, score candidates, bind valid citations."]),
        "function-calling":("Runtime guards / 执行边界",[
            "model and execute are the registered nodes.",
            "Tool calls run by pending_index, one at a time.",
            "Valid Finish ends; cancellation and budgets break the loop."])
    }
    title,rows=examples[slug]
    h=42+24*len(rows)
    body=box(x,y,w-2*x,h,"#FFFFFF",LINE)
    body+=tx(x+16,y+27,title,19,INK,700)
    for index,label in enumerate(rows):
        body+=tx(x+16,y+52+index*23,label,15,MUTED)
    return body,h


def diagram_css(selector):
    def add(query,style):
        return f'{selector} {query}{{{style}}}'
    rules=[
        add("text",f"font-family:{FONT}!important;fill:{INK}"),
        add(".node .label-container","fill:#FFFFFF!important;stroke:#9DAFC3!important;stroke-width:1.35px!important"),
        add(".node rect.label-container","rx:9px;ry:9px"),
        add(".cluster rect","fill:#F2F5F9!important;stroke:#CBD6E4!important;rx:13px;ry:13px"),
        add(".cluster-label text","fill:#334C6D!important;font-weight:700!important"),
        add(".flowchart-link","stroke:#657C97!important;stroke-width:1.65px!important"),
        add(".arrowMarkerPath","fill:#657C97!important;stroke:#657C97!important"),
        add(".edgeLabel rect.background","fill:#F3F6FA!important;stroke:none!important;opacity:1!important;rx:4px"),
        add(".edgeLabel text",f"fill:{INK}!important"),
        add("rect.actor","fill:#E6EDFC!important;stroke:#8BA5C5!important;rx:9px;ry:9px"),
        add(".actor-box","fill:#E6EDFC!important;stroke:#8BA5C5!important;rx:9px;ry:9px"),
        add(".actor-man circle","fill:#E6EDFC!important;stroke:#617DA5!important"),
        add(".actor-man line","stroke:#617DA5!important"),
        add("text.actor","fill:#23446C!important;font-weight:700!important"),
        add(".actor-line","stroke:#91A5BD!important"),
        add(".messageLine0","stroke:#59728E!important;stroke-width:1.5px!important"),
        add(".messageLine1","stroke:#59728E!important;stroke-width:1.5px!important"),
        add(".labelBox","fill:#FFF0D8!important;stroke:#B18954!important;rx:4px;ry:4px"),
        add(".labelText","fill:#5D4019!important;font-weight:700!important"),
        add(".note","fill:#FFF0D8!important;stroke:#B18954!important"),
        add(".loopLine","stroke:#9DB1C9!important"),
        add(".row-rect-even","fill:#FFFFFF!important"),
        add(".row-rect-odd","fill:#F0F4F8!important"),
        add(".label.name text","fill:#263B57!important;font-weight:700!important"),
        add(".relationshipLine","stroke:#627C99!important;stroke-width:1.55px!important"),
        add(".transition","stroke:#627C99!important;stroke-width:1.55px!important"),
        add(".statediagram-note rect","fill:#FFF0D8!important;stroke:#B18954!important"),
    ]
    for key,color in PALETTE.items():
        mapped={"agent":"llm","knowledge":"visknowledge","human":"vishuman","service":"tool","error":"error","platform":"data"}[key]
        rules.append(add(f".node.{mapped} .label-container",f"fill:{color['fill']}!important;stroke:{color['ink']}!important"))
    rules.append(add(".node.control .label-container","fill:#E6EDFC!important;stroke:#345BA5!important"))
    rules.append(add(".node.visknowledge .label-container","fill:#E3F3EA!important;stroke:#267650!important"))
    rules.append(add(".node.vishuman .label-container","fill:#FFF0D8!important;stroke:#95631D!important"))
    return "".join(rules)


def wrap_diagram(path, source, raw, title, translation, number):
    tag,contents=raw.split(">",1)
    view=re.search(r'viewBox="([^"]+)"',tag)[1]
    _,_,dw,dh=(float(n) for n in view.split())
    # Preserve the drawing's aspect and expose a modest scalable frame. No geometry is cropped.
    w=max(655,round(dw)+42)
    panel_at=128
    dx=(w-dw)/2
    figure_height=round(dh)
    slug=path.stem
    cat=re.search(r'aria-roledescription="([^"]+)"',tag)[1]
    stable_id=re.search(r'id="([^"]+)"',tag)[1]
    tag=re.sub(r'\sstyle="[^"]*"', '',tag, count=1)
    tag=re.sub(r'\swidth="[^"]*"', '',tag, count=1)
    tag=re.sub(r'\sheight="[^"]*"', '',tag, count=1)
    tag+=f' x="{dx:.2f}" y="{panel_at}" width="{dw}" height="{dh}">'

    evidence,evidence_h=evidence_panel(slug,w,panel_at+figure_height+16)
    footer_y=panel_at+figure_height+18+(evidence_h+12 if evidence_h else 0)
    present=[]
    labels={
        "agent":("Decision / model", ("llm","control")), "knowledge":("Knowledge", ("visknowledge",)),
        "human":("Review", ("vishuman",)), "service":("Tools", ("tool",)),
        "error":("Exception", ("error",)), "platform":("Storage", ("data",))
    }
    if cat.startswith("flowchart"):
        classes=set(word for attr in re.findall(r'class="([^"]+)"',raw) for word in attr.split())
        present=[(key,label) for key,(label,keys) in labels.items() if classes.intersection(keys)]
    max_h=footer_y+(61 if present else 43)
    frame=box(1,1,w-2,max_h-2,PAPER,LINE,18)
    frame+=box(8,8,w-16,103,NAVY,NAVY,14)
    project="PLATFORM" if number=="platform" else "PROJECT "+number
    kind={"sequence":"Sequence","er":"Entity model","stateDiagram":"State machine",
          "stateDiagram-v2":"State machine","flowchart-v2":"Execution map","flowchart":"Execution map"}.get(cat,cat)
    frame+=tx(25,34,project+"  /  "+kind.upper(),14,HEADER,700,' letter-spacing="1.2"')
    title_size=min(29, int((w-52)/(0.70*len(title))))
    frame+=tx(24,67,title,title_size,"#FFFFFF",700)
    frame+=tx(25,92,translation,17,"#DCE8FF")
    frame+=box(13,118,w-26,figure_height+22,"#FFFFFF",LINE,13)
    CSS=diagram_css("#"+stable_id)
    inner=tag+'<style>'+CSS+'</style>'+contents
    # The renderer CSS follows the leading style tag. To make equal-specificity rules deterministic,
    # append the design overrides as the final descendant of the inner SVG.
    inner=inner.replace('<style>'+CSS+'</style>','',1).replace('</svg>','<style>'+CSS+'</style></svg>',1)
    body=frame+inner+evidence
    if present:
        current,row=25,footer_y
        for key,label in present:
            segment,used=badge(current,row,label,key)
            if current+used>w-17:
                raise RuntimeError(f"legend width {path}")
            body+=segment
            current+=used+7
        body+=tx(25,footer_y+46,"Source: "+path.name+"   ·   Dashed arrows follow the source diagram’s labels.",13,MUTED)
    else:
        body+=tx(25,footer_y+16,"Source: "+path.name+"   ·   Labels retain the source’s protocol and state names.",13,MUTED)
    return svg(w,max_h,title,body,translation+" "+title,hashlib.sha256(source.encode()).hexdigest())


def render_figures(bundle, chromium):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw, pw.chromium.launch(executable_path=str(chromium),headless=True) as browser:
        page=browser.new_page()
        page.route("**/*",lambda route:route.abort())
        page.set_content("<main></main>")
        page.add_script_tag(path=str(bundle))
        page.evaluate("""()=>mermaid.initialize({theme:'neutral',startOnLoad:false,securityLevel:'strict',
            deterministicIds:true,htmlLabels:false,fontFamily:'Arial, sans-serif',
            flowchart:{htmlLabels:false,curve:'linear',wrappingWidth:198,nodeSpacing:21,rankSpacing:30},
            sequence:{wrap:true,diagramMarginX:18,actorMargin:35,width:118}})""")
        for index,(name,meta) in enumerate(sorted(FIGURES.items())):
            path=ROOT/name
            source=path.read_text()
            try:
                raw=page.evaluate("""async ([id,src])=>{
                    await mermaid.parse(src);
                    const result=await mermaid.render(id,src);
                    const target=document.createElement('div');
                    target.innerHTML=result.svg;
                    const svg=target.querySelector('svg');
                    for (const node of svg.querySelectorAll('.node')) {
                        const label=node.textContent.toLowerCase();
                        if (node.classList.contains('error')) continue;
                        if (/interrupt|reviewer|editor approves|human.review|approval/.test(label))
                            node.classList.add('vishuman');
                        else if (/faiss|bm25|rrf|rerank|knowledge_search|parent_id|scoped retrieval/.test(label))
                            node.classList.add('visknowledge');
                    }
                    return svg.outerHTML;
                }""",[f'commerceFigure{index}',source])
                assert "foreignObject" not in raw and "<script" not in raw, name
                number=name.split("/")[2][:2] if "/projects/" in name else "platform"
                output=wrap_diagram(path,source,raw,meta["title"],meta["cn"],number)
            except Exception as error:
                raise RuntimeError(f'{name}: {error}') from None
            save(path.with_suffix(".svg"),output)
            print(name,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mermaid-js",type=Path)
    parser.add_argument("--chromium",type=Path)
    parser.add_argument("--assets-only",action="store_true")
    args=parser.parse_args()
    render_brand()
    if not args.assets_only:
        if not args.mermaid_js or not args.chromium:
            parser.error("--mermaid-js and --chromium are required to update diagram SVGs")
        expected="d0830a6c05546e9edb8fe20a8f545f3e0dc7c4c3134d584bad9c13a99d7a71e0"
        if hashlib.sha256(args.mermaid_js.read_bytes()).hexdigest()!=expected:
            parser.error("the Mermaid bundle must match the pinned SHA-256")
        render_figures(args.mermaid_js,args.chromium)
