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


def heading(label, title, subtitle, w=920, h=625):
    return (rect(1, 1, w-2, h-2, "#eff4fb", "#cbd9ed", 20)
            + rect(8, 8, w-16, 123, "#12294d", "#12294d", 15)
            + txt(32, 40, label, 15, "#c3d9ff", 700)
            + txt(32, 78, title, 33, "#ffffff", 700)
            + txt(32, 108, subtitle, 17, "#dce8ff"))


def card(x, y, w, h, label, title, description, color, cn):
    layers = rect(x, y, w, h) + txt(x+17, y+26, label, 14, color, 700)
    layers += txt(x+17, y+56, title, 22, INK, 700)
    for index, row in enumerate(wrap(description, cn, (w-34)//9)):
        layers += txt(x+17, y+83+(index*22), row, 16, MUTED)
    return layers


def platform_map(lang):
    cn = lang == "zh"
    title = "八项目平台全景" if cn else "Eight projects. One commerce platform."
    subtitle = "内容与视频素材进入审核，已发布知识供客服与考核使用。" if cn else "Content and media enter review. Published knowledge serves support and assessment."
    body = heading("平台  /  系统总图" if cn else "PLATFORM  /  SYSTEM MAP", title, subtitle, h=676)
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


def write_art(projects, brands):
    from gallery import write_walkthroughs
    from support import write_support

    ART.mkdir(exist_ok=True)
    write_support()
    write_walkthroughs(projects,brands)
    for lang in ("en","zh"):
        (ART/f"platform-{lang}.svg").write_text(platform_map(lang), encoding="utf-8")
        (ART/f"platform-mobile-{lang}.svg").write_text(platform_mobile(lang), encoding="utf-8")

def platform_mobile(lang):
    cn = lang == "zh"
    title = "八项目平台全景" if cn else "Platform map"
    body = rect(1,1,418,764,PAPER,"#d0ddeb",18)
    body += rect(8,8,404,73,"#12294d","#12294d",13)
    body += txt(21,32,"平台  /  系统总图" if cn else "PLATFORM  /  SYSTEM MAP",13,"#c3d9ff",700)
    body += txt(21,64,title,27,"#ffffff",700)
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
