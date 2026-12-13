"""Build the bilingual static portfolio and refresh the Markdown entry points."""
import argparse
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
BRANDS = json.loads((DOCS / "design/components/projects.json").read_text())
FIGURE_META = json.loads((DOCS / "design/components/figures.json").read_text())
EVAL = json.loads((DOCS / "evaluation/retrieval-offline.json").read_text())
LANGUAGES = ("en", "zh")
PROJECT_BY_NUMBER = {project["slug"][:2]: project for project in PROJECTS}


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
    asset = escape(src, quote=True)
    alt = escape(caption, quote=True)
    image=f'<img src="{asset}" alt="{alt}">'
    if mobile:
        image=f'<picture><source media="(max-width: 600px)" srcset="{escape(mobile,quote=True)}">{image}</picture>'
    return (f'<figure><a href="{asset}" data-zoom="{alt}">{image}</a>'
            f'<figcaption>{alt}<br>{link(src,tr(lang,"Open original","查看原图"))} {more}</figcaption></figure>')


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
 {link(REPO,'GitHub')}
 </nav>
</header>
<main>{body}</main>
<footer class="foot">
 <small>{tr(lang,'Static portfolio by Zhaoliang Hao. AI services run in the documented local environment.',
                 'Zhaoliang Hao 的静态作品集。AI 服务在文档所列的本地环境运行。')}</small>
 <nav>{link(f'{REPO}/releases',tr(lang,'Releases','版本发布'))}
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
    labels = {
        "dense":tr(lang,"Dense only","纯稠密"),
        "sparse":tr(lang,"Sparse only","纯稀疏"),
        "hybrid":tr(lang,"Hybrid RRF","混合 RRF"),
        "hybrid_rerank":tr(lang,"Hybrid with local overlap rerank","混合 + 本地词项重排"),
    }
    rows = []
    for name, label in labels.items():
        if name == "hybrid_rerank" and name not in EVAL["variants"]:
            name = next(key for key in EVAL["variants"] if "rerank" in key)
        score = EVAL["variants"][name]["recall_at_k"]
        rows.append(f'<div><span>{label} · {score:.1%}</span><meter aria-label="{label}" min="0" max="1" value="{score}">{score:.1%}</meter></div>')
    return (f'<section id="experiment" class="panel"><h2>{tr(lang,"Synthetic retrieval experiment","合成检索实验")}</h2>'
            f'<p>{EVAL["cases"]} {tr(lang,"queries · Recall@3 · test-hash embedding and local overlap. This characterizes the offline retrieval fixture.","条合成查询 · Recall@3 · 测试哈希向量与本地词项重排。结果仅覆盖该离线检索夹具。")}</p>'
            '<div class="chart">'+"".join(rows)+'</div>'
            +link(gh("docs/evaluation/RETRIEVAL.md"),tr(lang,"Method and limitations","实验方法与边界"))+'</section>')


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
    body = hero("ECOMMERCE  /  ENGINEERING PORTFOLIO",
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
        body += (f'<article class="technical" id="project-{number}"><p class="eyebrow">PROJECT {number}</p>'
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
        body += f'<article><h3>{link(project["slug"]+"/#runtime",project["slug"][:2]+" · "+title(project,lang))}</h3>{run_figure(project,lang,prefix)}</article>'
    body += '</div></section>'
    body += f'<section class="panel"><h2>{tr(lang,"Developer and source","作者与项目源码")}</h2><p>Zhaoliang Hao</p><nav class="row">'
    body += link(gh(local_readme),tr(lang,"GitHub README","GitHub 首页")) + link(gh("docs/portfolio/PROJECT_INDEX.md"),tr(lang,"Contribution and interview notes","个人贡献与面试资料")) + '</nav></section>'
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
    body = hero(f"PROJECT {number}  /  {project['theme'][lang]}",title(project,lang),
                BRANDS[number][tr(lang,"description","description_cn")],bar,BRANDS[number]["stack"])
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
    body += f'<p>{escape(project["limits"][lang])}</p>'
    body += f'<div class="row">{link(gh("docs/evaluation/DELIVERY.md"),tr(lang,"Workflow verification","业务验收"))}{link(gh("docs/public/VERIFICATION.md"),tr(lang,"Provider and offline scope","真实与离线验收范围"))}</div></section>'
    body += f'<section class="panel"><h2>{tr(lang,"Deployment, contribution and source","部署、个人贡献与源码")}</h2><nav class="row">'
    for name, label in [(local_readme,"GitHub README"),("ARCHITECTURE.md",tr(lang,"Implementation guide","架构与实现")),
                        ("RESUME.md",tr(lang,"Contribution","个人贡献")),("INTERVIEW.md",tr(lang,"Interview guide","面试讲解"))]:
        body += link(gh(f"{page_path}/{name}"),label)
    body += link(gh("docs/deployment/LOCAL_DEVELOPMENT.md"),tr(lang,"Deployment prerequisites","部署条件")) + '</nav></section>'
    index = int(number) - 1
    body += '<nav class="row">'
    for neighbor in (index-1,index+1):
        if 0 <= neighbor < len(PROJECTS):
            other = PROJECTS[neighbor]
            body += link(f'../{other["slug"]}/',f'{other["slug"][:2]} · {title(other,lang)}')
    body += '</nav>'
    return shell(lang,prefix,slug,title(project,lang),body)


def write_text(target, text):
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(text,encoding="utf-8")


def build(output):
    files = ["site.css","site.js"]
    assets = output/"assets"
    assets.mkdir(parents=True,exist_ok=True)
    for name in files:
        shutil.copyfile(HERE/name,assets/name)
    for name in sorted(ART.glob("*.svg")):
        target = assets/"artwork"/name.name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(name,target)
    for name in sorted(FIGURE_META):
        source = (ROOT/name).with_suffix(".svg")
        group = source.parts[-3][:2] if "projects" in source.parts else "platform"
        target = assets/group/source.name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(source,target)
    for name in sorted({p["screen"] for p in PROJECTS} | {"portal-module-status.png"}):
        target = assets/"runtime"/name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(DOCS/"screenshots"/name,target)
    write_text(output/".nojekyll","")
    write_text(output/"index.html",'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; URL=./zh/"><title>E-Commerce AI Platform</title></head>
<body><a href="./en/">English</a> · <a href="./zh/" lang="zh-CN">简体中文</a></body></html>
''')
    for lang in LANGUAGES:
        write_text(output/local(lang)/"index.html",home(lang))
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
    assert len(parsed)==19, len(parsed)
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
    readme=ROOT/tr(lang,"README.md","README_CN.md")
    content=readme_text(readme)
    marker=tr(lang,"## Why this exists","## 项目背景")
    before, after=content.split(marker,1)
    staged = [
        f'[**{tr(lang,"Open the product portfolio","打开产品作品集")}**]({PAGES}{local(lang)})',
        f'![{tr(lang,"Eight-project system map","八项目总览")}](docs/portfolio/artwork/platform-{lang}.svg)',
        f'<details>\n<summary>{tr(lang,"Platform topology and cross-project handoffs","展开平台运行拓扑与跨模块交接")}</summary>',
        *[f'![{tr(lang,en,zh)}](docs/portfolio/artwork/platform-{name}-{lang}.svg)'
          for name,zh,en,*_ in PLATFORM_DIAGRAMS],
        "</details>",
        f'## {tr(lang,"Project links","项目目录")}',
    ]
    for project in PROJECTS:
        slug=project["slug"]
        number=slug[:2]
        heading = f"{number} {title(project,lang)}"
        anchor = re.sub(r"[^\w\- ]","",heading.lower()).replace(" ","-")
        staged.append(f'- [{heading}](#{anchor}) · '
                      f'[README](docs/projects/{slug}/{readme.name}) · [Pages]({PAGES}{local(lang,slug)})')
    staged.append(f'## {tr(lang,"Technical flows","技术执行图解")}')
    for project in PROJECTS:
        slug=project["slug"]
        number=slug[:2]
        staged.extend((f'### {number} {title(project,lang)}',project["decision"][lang]))
        if number=="01":
            staged.append(f'![{tr(lang,"Support architecture","可信客服全景")}](docs/portfolio/artwork/01-overview-{lang}.svg)')
            staged.append(technique_stack(number,lang,""))
            for kind in ("agent","index","rag","fusion","facts"):
                zh,en,*_=SUPPORT_FIGURES[kind]
                staged.append(f'![{tr(lang,en,zh)}](docs/portfolio/artwork/01-{kind}-{lang}.svg)')
        else:
            overview_card, *technical_cards=project_cards(number)
            name, zh, en, *_ = overview_card
            staged.append(f'![{tr(lang,en,zh)}](docs/portfolio/artwork/{number}-{name}-{lang}.svg)')
            staged.append(technique_stack(number,lang,""))
            for name, zh, en, *_ in technical_cards:
                staged.append(f'![{tr(lang,en,zh)}](docs/portfolio/artwork/{number}-{name}-{lang}.svg)')
        staged.append(f'[{tr(lang,"Source-traced figures","源码与完整图册")}](docs/projects/{slug}/ARCHITECTURE.md)')
    block="\n\n".join(staged)
    staged=[f'## {tr(lang,"Runtime gallery","实际运行页面图册")}']
    for i in (1,2,4,3,0,5,6,7):
        project=PROJECTS[i]
        staged.append(f'[{project["slug"][:2]} · {project["caption"][lang]}](docs/screenshots/{project["screen"]})')
    staged.append(f'![{tr(lang,"Local portal status","本地门户状态")}](docs/screenshots/portal-module-status.png)')
    gallery="\n\n".join(staged)
    write_text(readme,before+f"<!-- portfolio:home -->\n{block}\n<!-- /portfolio -->\n\n"+marker+after.rstrip()+f"\n\n<!-- portfolio:gallery -->\n{gallery}\n<!-- /portfolio -->\n")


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
        if number=="01":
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
