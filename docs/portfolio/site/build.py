"""Build the bilingual static portfolio and refresh the Markdown entry points."""
import argparse
import hashlib
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
from urllib.parse import unquote, urlsplit

from gallery import PLATFORM_DIAGRAMS, PROJECT_DIAGRAMS, overview
from support import FIGURES as SUPPORT_FIGURES, STACK as SUPPORT_STACK
from artwork import ART, COLORS, ROOT, write_art

HERE = Path(__file__).resolve().parent
REPO = "https://github.com/haozhaoliang/ecommerce-ai-platform"
PAGES = "https://haozhaoliang.github.io/ecommerce-ai-platform/"
DOCS = ROOT / "docs"
PROJECTS = json.loads((HERE / "projects.json").read_text())
STORIES = json.loads((HERE / "project_story.json").read_text())
BRANDS = json.loads((DOCS / "design/components/projects.json").read_text())
FIGURE_META = json.loads((DOCS / "design/components/figures.json").read_text())
EVAL = json.loads((DOCS / "evaluation/retrieval-offline.json").read_text())
LANGUAGES = ("en", "zh")
EN_TECH_LABELS = {"ASR / 时间戳":"ASR / timestamps", "LLM / 切片计划":"LLM / clip planning",
                  "EM / 字符 F1":"EM / character F1"}
PROJECT_BY_NUMBER = {project["slug"][:2]: project for project in PROJECTS}


def packaged_images():
    images = {f"artwork/{path.name}": path for path in ART.glob("*.svg")}
    for name in FIGURE_META:
        source = (ROOT/name).with_suffix(".svg")
        group = source.parts[-3][:2] if "projects" in source.parts else "platform"
        images[f"{group}/{source.name}"] = source
    for name in {project["screen"] for project in PROJECTS} | {"portal-module-status.png"}:
        images[f"runtime/{name}"] = DOCS/"screenshots"/name
    return images


IMAGES = packaged_images()
IMAGE_VERSIONS = {name: hashlib.sha256(path.read_bytes()).hexdigest()[:16]
                  for name, path in IMAGES.items()}


def versioned_asset(src):
    prefix, name = src.split("assets/", 1)
    # A content-addressed path avoids reusing an edge cache entry across deployments.
    return f"{prefix}assets/figures/{IMAGE_VERSIONS[name]}/{name}"


def tr(lang, en, zh):
    return zh if lang == "zh" else en


def title(project, lang):
    return BRANDS[project["slug"][:2]][tr(lang, "name", "cn")]


def link(url, label):
    return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'


def gh(path, branch="main"):
    return f"{REPO}/blob/{branch}/{path}"


def local(lang, slug=""):
    return f"{lang}/{slug + '/' if slug else ''}"


def figure(src, caption, lang, more="", mobile=""):
    asset = escape(versioned_asset(src), quote=True)
    alt = escape(caption, quote=True)
    image=f'<img src="{asset}" alt="{alt}">'
    if mobile:
        image=f'<picture><source media="(max-width: 600px)" srcset="{escape(versioned_asset(mobile),quote=True)}">{image}</picture>'
    return (f'<figure><a href="{asset}" data-zoom="{alt}">{image}</a>'
            f'<figcaption>{alt}<br>{link(versioned_asset(src),tr(lang,"Open original","查看原图"))} {more}</figcaption></figure>')


def shell(lang, prefix, slug, head, body):
    human = tr(lang, "en", "zh-CN")
    other = tr(lang, "zh", "en")
    return f"""<!doctype html>
<html lang="{human}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{escape(head, quote=True)}">
<title>{escape(head)} · Ecommerce AI Platform</title>
<link rel="stylesheet" href="{prefix}assets/site.css">
<script src="{prefix}assets/site.js" defer></script></head>
<body>
<header class="top">
 <a class="brand" href="{prefix}{local(lang)}"><span class="mark" aria-hidden="true">EC</span>E-Commerce AI Platform</a>
 <nav aria-label="{tr(lang,'Portfolio links','作品集导航')}">
 {link(prefix+local(lang)+'#projects',tr(lang,'Projects','八个项目'))}
 {link(prefix+local(lang)+'#gallery',tr(lang,'Runtime evidence','运行证据'))}
 <a href="{prefix}{local(other,slug)}" hreflang="{tr(lang,'zh-CN','en')}">{tr(lang,'简体中文','English')}</a>
 {link(prefix+local(lang,"about"),tr(lang,"About developer","关于开发者"))}
 {link(REPO,'GitHub')}
 </nav>
</header>
<main>{body}</main>
<footer class="foot">
 <small>{tr(lang,'Static portfolio by Zhaoliang Hao. AI services run in the documented local environment.',
                 'Zhaoliang Hao 的静态作品集。AI 服务在文档所列的本地环境运行。')}</small>
 <nav>{link(f'{REPO}/releases/latest',tr(lang,'Latest release','最新发布'))}
 {link(gh('docs/SOURCE_MANIFEST.md'),tr(lang,'Source and license','源码来源与授权'))}</nav>
</footer>
<dialog aria-label="{tr(lang,'Full-size figure','高清图')}">
 <form method="dialog"><button>{tr(lang,'Close · Esc','关闭 · Esc')}</button></form>
 <img alt="{tr(lang,'Full-size figure','高清图')}">
</dialog></body></html>
"""


def hero(label, head, tagline, detail, rail):
    return (f'<article class="hero"><div><div class="eyebrow">{escape(label)}</div>'
            f'<h1>{escape(head)}</h1><p>{escape(tagline)}</p><nav class="row">{detail}</nav></div>'
            f'<div class="hero-rail">{escape(rail)}</div></article>')


def technique_figure(project, name, lang, prefix):
    raw = f'docs/projects/{project["slug"]}/diagrams/{name}.mmd'
    metadata = FIGURE_META[raw]
    ledger = gh(f'docs/public/DIAGRAM_REVIEW.md#{project["slug"][:2]}')
    more = link(gh(raw),tr(lang,"Mermaid source","Mermaid 源图")) + " " + link(ledger,tr(lang,"Implementation trace","源码对应"))
    return figure(f'{prefix}assets/{project["slug"][:2]}/{name}.svg',
                  metadata[tr(lang,"title","cn")],lang,more)


def run_figure(project, lang, prefix):
    return figure(f'{prefix}assets/runtime/{project["screen"]}', project["caption"][lang], lang,
                  link(gh("docs/screenshots/README.md"),tr(lang,"Screenshot scope","截图来源和范围")))


def benchmark(lang):
    variants = (
        ("dense","Dense only","纯稠密"),
        ("sparse","Sparse only","纯稀疏"),
        ("hybrid","Hybrid RRF","混合 RRF"),
        ("hybrid_rerank","Hybrid RRF + local overlap","混合 RRF + 本地词项重排"),
        ("full_fixture","Full fixture: RRF + overlap + explicit SKU + scripted rewrite","完整配置 · RRF + 词项重排 + 显式 SKU + 夹具改写"),
        ("without_scope","Full fixture minus explicit SKU scope","完整配置移除显式 SKU 范围"),
        ("without_rewrite","Full fixture minus scripted rewrite","完整配置移除夹具改写"),
        ("without_reranker","Full fixture minus local overlap rerank","完整配置移除本地词项重排"),
    )
    rows=[]
    for key,en,zh in variants:
        label=tr(lang,en,zh)
        score=EVAL["variants"][key]["recall_at_k"]
        mrr=EVAL["variants"][key]["mrr"]
        rows.append(f'<tr><th scope="row">{escape(label)}</th><td>{score:.1%}</td><td>{mrr:.3f}</td></tr>')
    heading=tr(lang,"Synthetic retrieval experiment and ablations","合成检索实验与消融")
    method=tr(lang,
      "120 generated queries, 12 products, one target document per query and K=3. Test-hash embeddings and local overlap scoring run offline. The fixture provides the known SKU and prewritten query variant to contextual cases. Recall@3 counts target document hits in this fixture. Customer-service answer quality, automatic SKU inference and live rewriting remain unmeasured.",
      "120 条生成查询，12 个合成商品，每条查询有一个目标文档，K=3。使用测试哈希向量和本地词项打分。需要上下文的样本由夹具提供已知 SKU 和预写改写。Recall@3 统计该夹具中的目标文档命中率；客服回答质量、自动识别 SKU 和实时改写仍未评估。")
    takeaway=tr(lang,
      "Hybrid RRF scored 77.5%, dropping to 65.0% with local overlap. With explicit SKU and scripted rewrite, the full fixture scored 90.8%. Holding both inputs fixed and removing overlap scored 100% on this fixture.",
      "混合 RRF 为 77.5%，单独加入本地词项重排后为 65.0%。显式 SKU 与夹具改写同时提供时，完整配置为 90.8%。固定这两个输入并移除词项重排后，该夹具达到 100%。")
    return (f'<section id="experiment" class="panel"><h2>{heading}</h2><p>{method}</p>'
            '<table><thead><tr><th scope="col">'+tr(lang,"Configuration","配置")+'</th>'
            '<th scope="col">Recall@3</th><th scope="col">MRR</th></tr></thead><tbody>'
            +"".join(rows)+f'</tbody></table><p>{takeaway}</p>'
            +link(gh("docs/evaluation/RETRIEVAL.md"),tr(lang,"Method and full results","实验方法和原始结果"))+'</section>')


def story(number, lang, markdown=False):
    labels=(("users","Target users","目标用户"),("problem","Business problem","业务痛点"),
            ("solution","Engineering approach","解决方案与选型"))
    fields=[(tr(lang,en,zh),STORIES[number][key][lang]) for key,en,zh in labels]
    if markdown:
        title=tr(lang,"Use case and design","业务场景与设计")
        return "### "+title+"\n\n"+"\n".join(f"- **{label}** · {value}" for label,value in fields)
    return ('<section id="use-case" class="panel"><h2>'+tr(lang,"Use case and design","业务场景与设计")+'</h2>'
            +''.join(f'<h3>{label}</h3><p>{escape(value)}</p>' for label,value in fields)+'</section>')


def support_figure(name, lang, prefix):
    zh, en, _, _, source, _ = SUPPORT_FIGURES[name]
    slug = "01-grounded-commerce-support"
    file = f"docs/projects/{slug}/diagrams/{source}.mmd"
    return figure(f"{prefix}assets/artwork/01-{name}-{lang}.svg",tr(lang,en,zh),lang,
                  link(gh(file),tr(lang,"Mermaid source","Mermaid 源图")),
                  mobile=f"{prefix}assets/artwork/01-{name}-mobile-{lang}.svg")


def project_cards(number):
    project = PROJECT_BY_NUMBER[number]
    return [overview(project,BRANDS[number]),*PROJECT_DIAGRAMS[number]["figures"]]


def walkthrough(number, card, lang, prefix):
    name, zh, en, source, *_ = card
    directory = "docs/public" if number == "platform" else "docs/projects/"+PROJECT_BY_NUMBER[number]["slug"]
    file = f"{directory}/diagrams/{source}.mmd"
    asset = f"{prefix}assets/artwork/{number}-{name}"
    return figure(f"{asset}-{lang}.svg",tr(lang,en,zh),lang,
                  link(gh(file),tr(lang,"Mermaid source","Mermaid 源图")),
                  mobile=f"{asset}-mobile-{lang}.svg")


def technique_stack(number, lang, markdown_prefix=None):
    rows=[]
    label=tr(lang,"What each technology does","技术栈各负责什么")
    entries=SUPPORT_STACK
    if number!="01":
        slug=PROJECT_BY_NUMBER[number]["slug"]
        entries=[(name, zh, en, f"docs/projects/{slug}/diagrams/{source}.mmd")
                 for name, zh, en, source in PROJECT_DIAGRAMS[number]["stack"]]
    if lang=="en":
        entries=[(EN_TECH_LABELS.get(name,name), zh, en, source) for name,zh,en,source in entries]
    if markdown_prefix is not None:
        heading=tr(lang,f"Role in project {number}",f"在 {number} 中的职责")
        rows=[f"#### {label}", "", f"| {tr(lang,'Technology','技术')} | {heading} |",
              "| --- | --- |"]
        for name, zh, en, source in entries:
            rows.append(f"| [{name}]({markdown_prefix}{source}) | {tr(lang,en,zh)} |")
        return "\n".join(rows)
    for name, zh, en, source in entries:
        rows.append(f'<article class="step"><h3>{escape(name)}</h3><p>{escape(tr(lang,en,zh))}</p>'
                    f'{link(gh(source),tr(lang,"Source and implementation","源码与实现"))}</article>')
    return f'<h3>{label}</h3><div class="grid projects">{"".join(rows)}</div>'


def home(lang):
    prefix = "../"
    local_readme = tr(lang,"README.md","README_CN.md")
    detail = link("#platform",tr(lang,"System map","平台全景")) + link("#projects",tr(lang,"Eight projects","八个项目"))
    body = hero(tr(lang,"ECOMMERCE  /  ENGINEERING PORTFOLIO","电商 AI / 工程作品集"),
                tr(lang,"A platform for grounded commerce AI","电商 AI 智能运营平台"),
                tr(lang,"Follow content and media from production through review to sourced customer answers and sales assessment.",
                        "从内容与直播素材的生产和审核，走到有引用的客服问答与销售考核。"),
                detail, tr(lang,"8 projects · 44 reviewed diagrams · Bilingual source evidence",
                           "8 个项目 · 44 张已核对技术图 · 双语证据入口"))
    body += f'<section id="platform"><h2>{tr(lang,"How the platform fits together","八个项目如何组成平台")}</h2>'
    body += figure(f'{prefix}assets/artwork/platform-{lang}.svg',tr(lang,"Actual commerce handoffs and independent services","实际业务交接与独立服务"),lang,
                   link(gh("docs/public/DIAGRAM_REVIEW.md#platform"),tr(lang,"Source trace","源码对应")),
                   mobile=f'{prefix}assets/artwork/platform-mobile-{lang}.svg')
    body += f'<div class="row">{link(gh("docs/public/ARCHITECTURE.md"),tr(lang,"System architecture","平台技术架构"))}{link(gh("docs/public/VERIFICATION.md"),tr(lang,"Verification scope","验收范围"))}</div>'
    body += f'<details id="platform-flows"><summary>{tr(lang,"Platform topology and cross-project handoffs","展开平台运行拓扑与跨模块交接")}</summary>'
    body += "".join(walkthrough("platform",card,lang,prefix) for card in PLATFORM_DIAGRAMS)
    body += '</details>'
    body += f'<details><summary>{tr(lang,"Source-traced platform figures","展开平台源码图册")}</summary>'
    for raw, metadata in FIGURE_META.items():
        if raw.startswith("docs/public/diagrams/"):
            body += figure(f'{prefix}assets/platform/{Path(raw).stem}.svg',
                           metadata[tr(lang,"title","cn")],lang,link(gh(raw),"Mermaid"))
    body += '</details></section>'
    body += f'<section id="projects"><h2>{tr(lang,"Project directory","八个项目目录")}</h2><div class="grid projects">'
    for index, project in enumerate(PROJECTS):
        slug = project["slug"]
        number = slug[:2]
        brand = BRANDS[number]
        body += (f'<article class="project" style="--family:{COLORS[index]}"><span class="counter">{number}</span>'
                 f'<h3>{link(slug+"/",title(project,lang))}</h3><p>{escape(brand[tr(lang,"description","description_cn")])}</p>'
                 f'<small>{escape(brand["stack"])}</small><div class="row">{link("#project-"+number,tr(lang,"Jump to flow","跳到流程"))} {link(slug+"/",tr(lang,"Open project","独立项目页"))}</div></article>')
    body += '</div></section>'
    body += f'<section><h2>{tr(lang,"Execution flows","01–08 技术执行图解")}</h2>'
    for project in PROJECTS:
        number = project["slug"][:2]
        body += (f'<article class="technical" id="project-{number}"><p class="eyebrow">{tr(lang,"PROJECT","项目")} {number}</p>'
                 f'<h3>{escape(title(project,lang))}</h3><p>{escape(project["decision"][lang])}</p>')
        if number == "01":
            body += support_figure("overview",lang,prefix)
            body += technique_stack(number,lang)
            body += "".join(support_figure(name,lang,prefix) for name in ("agent","index","rag","fusion","facts"))
            body += f'<p>{link(project["slug"]+"/#runtime",tr(lang,"See the real cited answer","查看实际引用回答"))}</p>'
        else:
            cards=project_cards(number)
            body += walkthrough(number,cards[0],lang,prefix)
            body += technique_stack(number,lang)
            body += "".join(walkthrough(number,card,lang,prefix) for card in cards[1:])
        body += f'<p>{link(project["slug"]+"/",tr(lang,"Open full project","打开独立项目"))}</p></article>'
    body += '</section>'
    body += f'<section id="gallery"><h2>{tr(lang,"Runtime gallery","实际运行页面")}</h2>'
    body += f'<p>{tr(lang,"These captures come from separate synthetic-data runs. The captions identify the observed boundary.","以下截图来自不同的实际合成数据运行，图注标出每张图的验证范围。")}</p>'
    body += figure(f'{prefix}assets/runtime/portal-module-status.png',tr(lang,"Local portal module status","本地门户模块状态"),lang)
    sequence = [1,2,4,3,0,5,6,7]
    body += '<div class="grid gallery">'
    for index in sequence:
        project = PROJECTS[index]
        body += f'<article><h3>{link(project["slug"]+"/#runtime",project["slug"][:2]+" · "+title(project,lang))}</h3>{run_figure(project,lang,prefix)}<p>{escape(STORIES[project["slug"][:2]]["operate"][lang])}</p></article>'
    body += '</div></section>'
    body += f'<section class="panel"><h2>{tr(lang,"Developer and source","作者与项目源码")}</h2><p>Zhaoliang Hao</p><nav class="row">'
    body += link(gh(local_readme),tr(lang,"GitHub README","GitHub 首页")) + link("about/",tr(lang,"About developer","关于开发者")) + link(gh("docs/portfolio/PROJECT_INDEX.md"),tr(lang,"Contribution and interview notes","个人贡献与面试资料")) + '</nav></section>'
    return shell(lang,prefix,"",tr(lang,"Portfolio home","作品集首页"),body)


def project_page(project, lang):
    prefix = "../../"
    slug = project["slug"]
    number = slug[:2]
    page_path = f"docs/projects/{slug}"
    local_readme = tr(lang,"README.md","README_CN.md")
    bar = (link("#diagrams",tr(lang,"Technical figures","技术图解")) +
           link("#runtime",tr(lang,"Runtime capture","运行页面")) +
           link(gh(f"{page_path}/{local_readme}"),"GitHub README"))
    body = hero(f"{tr(lang,'PROJECT','项目')} {number}  /  {project['theme'][lang]}",title(project,lang),
                BRANDS[number][tr(lang,"description","description_cn")],bar,BRANDS[number]["stack"])
    body += story(number,lang)
    body += f'<section><h2>{tr(lang,"Project overview","项目全景")}</h2>'
    if number == "01":
        body += support_figure("overview",lang,prefix)
        body += technique_stack(number,lang)
    else:
        body += walkthrough(number,project_cards(number)[0],lang,prefix)
        body += technique_stack(number,lang)
    body += f'<p>{escape(project["decision"][lang])}</p></section>'
    body += f'<section id="workflow"><h2>{tr(lang,"Follow the workflow","沿步骤看业务如何执行")}</h2><div class="grid stages">'
    capture_stage = {"01":4, "02":2, "03":4, "04":3, "05":4, "06":2}.get(number)
    for index, stage in enumerate(project["stages"],1):
        label = "STDIO" if number == "07" and index == 4 else f"{index:02}"
        body += (f'<article class="step" id="step-{index}"><span class="pill">{label}</span>'
                 f'<h3>{escape(stage["title"][lang])}</h3><p>{escape(stage["text"][lang])}</p>')
        if index == capture_stage:
            body += link("#runtime",tr(lang,"See this step in the runtime evidence","查看此步骤的运行证据"))
        body += '</article>'
    body += "</div></section>"
    body += f'<section id="diagrams"><h2>{tr(lang,"Architecture, execution and mechanisms","架构、执行流程与关键机制")}</h2>'
    if number == "01":
        body += "".join(support_figure(name,lang,prefix) for name in ("agent","index","rag","fusion","facts"))
    else:
        body += "".join(walkthrough(number,card,lang,prefix) for card in project_cards(number)[1:])
    additional = [Path(name).stem for name in FIGURE_META if f"/{slug}/" in name]
    if additional:
        body += f'<details><summary>{tr(lang,"Reviewed Mermaid diagrams","展开已核对的 Mermaid 源码图册")}</summary>'
        body += "".join(technique_figure(project,name,lang,prefix) for name in additional)
        body += '</details>'
    body += '</section>'
    if number == "01":
        body += benchmark(lang)
    body += f'<section id="runtime"><h2>{tr(lang,"Actual runtime view and verification","实际运行页面与验证")}</h2>'
    if capture_stage:
        body += f'<p class="eyebrow">{tr(lang,"Workflow step","流程步骤")} {capture_stage:02}</p>'
    body += run_figure(project,lang,prefix)
    body += f'<h3>{tr(lang,"How to reproduce this workflow","如何复现此流程")}</h3><p>{escape(STORIES[number]["operate"][lang])}</p>'
    body += f'<h3>{tr(lang,"Recorded engineering results","已有工程验证")}</h3><p>{escape(STORIES[number]["checked"][lang])}</p>'
    if number=="08":
        body += f'<p>{link(gh("docs/evaluation/dataset-offline.json"),tr(lang,"Dataset and offline metric record","数据集与离线指标原始结果"))}</p>'
    body += f'<h3>{tr(lang,"Scope and known limits","验证范围与已知限制")}</h3><p>{escape(project["limits"][lang])}</p>'
    body += f'<div class="row">{link(gh("docs/evaluation/DELIVERY.md"),tr(lang,"Workflow verification","业务验收"))}{link(gh("docs/public/VERIFICATION.md"),tr(lang,"Provider and offline scope","真实与离线验收范围"))}</div></section>'
    body += f'<section class="panel"><h2>{tr(lang,"Deployment, contribution and source","部署、个人贡献与源码")}</h2><nav class="row">'
    for name, label in [(local_readme,"GitHub README"),("ARCHITECTURE.md",tr(lang,"Implementation guide","架构与实现")),
                        ("RESUME.md",tr(lang,"Contribution","个人贡献")),("INTERVIEW.md",tr(lang,"Interview guide","面试讲解"))]:
        body += link(gh(f"{page_path}/{name}"),label)
    body += link(gh("docs/deployment/LOCAL_DEVELOPMENT.md"),tr(lang,"Deployment prerequisites","部署条件")) + '</nav>'
    body += f'<p>{escape(STORIES[number]["contribution"][lang])}</p>'
    body += link(prefix+local(lang,"about")+f"#contribution-{number}",tr(lang,"Contribution record","个人贡献记录")) + '</section>'
    index = int(number) - 1
    body += '<nav class="row">'
    for neighbor in (index-1,index+1):
        if 0 <= neighbor < len(PROJECTS):
            other = PROJECTS[neighbor]
            body += link(f'../{other["slug"]}/',f'{other["slug"][:2]} · {title(other,lang)}')
    body += '</nav>'
    return shell(lang,prefix,slug,title(project,lang),body)


def about(lang):
    prefix="../../"
    head=tr(lang,"About the developer","关于开发者")
    links=link(REPO,"GitHub")+link(gh("docs/portfolio/CONTRIBUTIONS.md"),tr(lang,"Contribution record","贡献记录"))
    body=hero(tr(lang,"ENGINEERING PORTFOLIO","个人工程作品集"),"Zhaoliang Hao",
              tr(lang,"Integration, verification and presentation of an e-commerce AI platform.",
                      "电商 AI 平台的集成、工程验收与技术展示。"),links,head)
    body+=f'<section id="contributions"><h2>{tr(lang,"Engineering contributions","个人工程贡献")}</h2>'
    body+=f'<p>{tr(lang,"The source manifest identifies the recorded upstream baselines and reused code. These entries describe the documented integration and verification work.","源码清单记录上游基线和复用代码。下列条目对应已记录的平台集成与验收工作。")}</p><div class="grid two">'
    for project in PROJECTS:
        slug=project["slug"]
        number=slug[:2]
        body+=f'<article class="project" id="contribution-{number}"><h3>{link("../"+slug+"/",title(project,lang))}</h3>'
        body+=f'<p>{escape(STORIES[number]["contribution"][lang])}</p>'
        body+=link(gh(f"docs/projects/{slug}/RESUME.md"),tr(lang,"Project evidence and attribution","项目证据与来源"))+'</article>'
    body+='</div></section>'
    return shell(lang,prefix,"about",head,body)


def write_text(target, text):
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(text,encoding="utf-8")


def build(output):
    files = ["site.css","site.js"]
    assets = output/"assets"
    assets.mkdir(parents=True,exist_ok=True)
    for name in files:
        shutil.copyfile(HERE/name,assets/name)
    for name, source in sorted(IMAGES.items()):
        data = source.read_bytes()
        for uri in (f"assets/{name}", versioned_asset(f"assets/{name}")):
            target = output/uri
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
    write_text(output/".nojekyll","")
    write_text(output/"index.html",'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; URL=./zh/"><title>E-Commerce AI Platform</title></head>
<body><a href="./en/">English</a> · <a href="./zh/" lang="zh-CN">简体中文</a></body></html>
''')
    for lang in LANGUAGES:
        write_text(output/local(lang)/"index.html",home(lang))
        write_text(output/local(lang,'about')/"index.html",about(lang))
        for project in PROJECTS:
            write_text(output/local(lang,project["slug"])/"index.html",project_page(project,lang))


class InternalLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if "id" in data:
            assert data["id"] not in self.ids, data["id"]
            self.ids.add(data["id"])
        for attr in ("href","src","srcset"):
            if data.get(attr):
                self.links.append(data[attr])
        if tag == "img":
            assert data.get("alt")


def check(output):
    parsed = {}
    for page in sorted(output.rglob("index.html")):
        parser = InternalLinks()
        parser.feed(page.read_text(encoding="utf-8"))
        parsed[page] = parser
    assert len(parsed)==21, len(parsed)
    seen = 0
    for page, parser in parsed.items():
        for uri in parser.links:
            url = urlsplit(uri)
            if url.scheme:
                assert url.scheme == "https", uri
                continue
            target = (page.parent/unquote(url.path)).resolve() if url.path else page
            assert target == output or output in target.parents, (page,uri)
            if target.is_dir():
                target = target/"index.html"
            assert target.is_file(), (page,uri)
            if url.fragment:
                assert unquote(url.fragment) in parsed[target].ids, (page,uri)
            seen += 1
    print(f"{len(parsed)} Pages routes · {seen} local asset, language and anchor links")


def readme_text(path):
    content=path.read_text(encoding="utf-8")
    return re.sub(r"<!-- portfolio:.*?<!-- /portfolio -->(?:\n\n|\n?$)","",content,flags=re.S)


def sync_root(lang):
    cn=lang=="zh"
    readme=ROOT/("README_CN.md" if cn else "README.md")
    heading=tr(lang,"E-Commerce AI Platform","电商 AI 智能运营平台")
    abstract=tr(lang,
        "An engineering portfolio of eight e-commerce AI modules. Product content and livestream clips pass through asset review and knowledge publication. Support cites published versions and checks price or stock through the business API. Assessment drafts questions from approved knowledge and preserves human review.",
        "由八个模块组成的电商 AI 工程作品集。运营文案和直播切片经素材审核和知识发布，供客服引用。客服通过业务 API 查询实时售价和库存，销售考核可依据已发布知识生成草稿并保留人工复核。")
    links=[("[English](README.md)" if cn else "[简体中文](README_CN.md)"),
           f'[{tr(lang,"Browse the portfolio","打开在线作品集")}]({PAGES}{local(lang)})',
           f'[{tr(lang,"About developer","关于开发者")}]({PAGES}{local(lang,"about")})',
           f'[{tr(lang,"Latest release","最新发布")}]({REPO}/releases/latest)']
    parts=[f"# {heading}",
           f"![{heading}](docs/design/assets/platform.svg)",
           " · ".join(links),abstract,
           f'## {tr(lang,"System architecture","总体架构")}',
           f'![{tr(lang,"Platform workflow map","八项目业务总图")}](docs/portfolio/artwork/platform-{lang}.svg)',
           tr(lang,"The portal and shared identity connect the module entries. Publication and delivery have separate review gates. Module 07 provides MCP tooling. Module 08 prepares and evaluates datasets offline.",
              "统一门户和共享身份连接模块入口。素材交付与知识发布分别审核。07 提供 MCP 工具与模型网关，08 负责离线数据工程与评估。"),
           f'[{tr(lang,"Detailed architecture and source trace","详细架构与源码图册")}](docs/public/ARCHITECTURE.md) · [{tr(lang,"Diagram inventory","图表清单")}](docs/public/DIAGRAM_REVIEW.md)',
           f'## {tr(lang,"Eight projects","八个项目")}']
    rows=[f'| ID | {tr(lang,"Project","项目")} | {tr(lang,"Primary responsibility","主要职责")} | {tr(lang,"Showcase","作品集")} |',
          "| --- | --- | --- | --- |"]
    for project in PROJECTS:
        slug=project["slug"]; number=slug[:2]
        desc=BRANDS[number][tr(lang,"description","description_cn")]
        rows.append(f'| {number} | [{title(project,lang)}](docs/projects/{slug}/{readme.name}) | {desc} | [Pages]({PAGES}{local(lang,slug)}) |')
    parts.append("\n".join(rows))
    parts.extend([
        f'## {tr(lang,"Engineering evidence","工程证据")}',
        tr(lang,"""- The isolated browser workflow exercises 03 media delivery, 05 review, 04 publication, 01 citations and 06 candidate permissions.
- The retrieval experiment evaluates 120 synthetic queries and eight configurations. The dataset fixture records manifest validation and offline prediction metrics.
- Hosted CI runs the locked offline contract checks, five frontend builds and the core Compose validation. Historical local runs and provider scope are documented separately.""",
           """- 隔离浏览器链路覆盖 03 素材交付、05 审核、04 发布、01 引用与 06 考生权限。
- 检索实验覆盖 120 条合成查询和八种配置。数据夹具记录清单验证、篡改拒绝与离线预测指标。
- 托管 CI 执行锁定依赖下的离线契约测试、五个前端构建和核心 Compose 检查。历史本地运行与真实 Provider 验收单独记录。"""),
        f'[{tr(lang,"Workflow and screenshots","操作与真实截图")}](docs/screenshots/README.md) · [{tr(lang,"Synthetic retrieval metrics","合成检索结果")}](docs/evaluation/RETRIEVAL.md) · [{tr(lang,"Verification scope","验收范围")}](docs/public/VERIFICATION.md) · [CI]({REPO}/actions/workflows/verification.yml)',
        f'## {tr(lang,"Quickstart","首次体验")}',
        tr(lang,"""1. **Browse online.** Open the public portfolio for diagrams and captured runtime results. Pages serves the static presentation.
2. **Run the five-module offline demo.** Clone the repository, install the locked dependencies in the setup guide, then run the checks and launcher below. It creates its own database, demo identities and synthetic media workflow. Stop with Ctrl+C.
3. **Configure the eight-module workspace.** Use the per-module startup and shared-service instructions for development. Configure only the Providers you intend to test.""",
           """1. **在线浏览。** 打开公开作品集查看图表、已捕获的运行结果及配置说明。Pages 提供静态展示。
2. **运行五模块离线演示。** 克隆后按安装指南准备锁定依赖，运行下方检查和启动命令。演示使用独立数据库、临时账号和合成素材。使用 Ctrl+C 关闭。
3. **配置八模块开发环境。** 逐项按模块说明配置，按需启动共享服务。只有需要测试的 Provider 才单独配置。"""),
        f"```bash\ngit clone {REPO}.git\ncd ecommerce-ai-platform\nbash scripts/interview_demo.sh --check\nbash scripts/interview_demo.sh\n```",
        f'[{tr(lang,"Install, verify, stop and troubleshoot","安装、验证、关闭与排障")}](docs/deployment/LOCAL_DEVELOPMENT.md) · [{tr(lang,"Operations runbook","运行手册")}](docs/operations/RUNBOOK.md)',
        f'## {tr(lang,"License and source","许可证与来源")}',
        tr(lang,"MIT covers the repository’s eligible work. Recorded upstream components retain their accompanying license and attribution.",
           "仓库中适用的原创和授权部分遵循 MIT。已记录的上游组件保留各自许可与署名。"),
        f'[MIT](LICENSE) · [{tr(lang,"Source manifest","源码来源清单")}](docs/SOURCE_MANIFEST.md) · [{tr(lang,"Engineering contributions","工程贡献")}](docs/portfolio/CONTRIBUTIONS.md)',
    ])
    write_text(readme,"\n\n".join(parts)+"\n")


def sync_projects(lang):
    for project in PROJECTS:
        slug=project["slug"]
        number=slug[:2]
        file=DOCS/"projects"/slug/tr(lang,"README.md","README_CN.md")
        old=readme_text(file)
        header,rest=old.split("\n\n",1)
        block=(
            f'[{tr(lang,"Open the interactive project page","查看交互式项目页")}]({PAGES}{local(lang,slug)})\n\n'
            f'![{project["theme"][lang]}](../../portfolio/artwork/{number}-overview-{lang}.svg)\n\n'
            f'{project["decision"][lang]}\n\n'
            f'[{project["caption"][lang]}](../../screenshots/{project["screen"]})')
        block+="\n\n"+story(number,lang,markdown=True)
        block+=f'\n\n**{tr(lang,"How to reproduce this workflow","如何复现此流程")}** · {STORIES[number]["operate"][lang]}'
        block+=f'\n\n**{tr(lang,"Engineering contribution","个人工程贡献")}** · {STORIES[number]["contribution"][lang]}'
        block+=f'\n\n**{tr(lang,"Recorded engineering results","已有工程验证")}** · {STORIES[number]["checked"][lang]}'
        block+=f'\n\n**{tr(lang,"Known limits","已知限制")}** · {project["limits"][lang]}'
        if number=="01":
            block+=f'\n\n[{tr(lang,"Full SKU, rewrite and rerank ablations","完整 SKU、改写与重排消融实验")}]({PAGES}{local(lang,slug)}#experiment) · [JSON](../../evaluation/retrieval-offline.json)'
            block+="\n\n"+technique_stack(number,lang,"../../../")
            for kind in ("agent","index","rag","fusion","facts"):
                zh,en,*_=SUPPORT_FIGURES[kind]
                block+=f'\n\n![{tr(lang,en,zh)}](../../portfolio/artwork/01-{kind}-{lang}.svg)'
        else:
            block+="\n\n"+technique_stack(number,lang,"../../../")
            for name, zh, en, *_ in project_cards(number)[1:]:
                block+=f'\n\n![{tr(lang,en,zh)}](../../portfolio/artwork/{number}-{name}-{lang}.svg)'
        write_text(file,header+f"\n\n<!-- portfolio:project -->\n{block}\n<!-- /portfolio -->\n\n"+rest)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--refresh",action="store_true",help="Regenerate checked-in artwork and Markdown blocks")
    args=parser.parse_args()
    if args.refresh:
        write_art(PROJECTS,BRANDS)
        for lang in LANGUAGES:
            sync_root(lang)
            sync_projects(lang)
    output=args.output.resolve()
    build(output)
    check(output)

if __name__=="__main__":
    main()
