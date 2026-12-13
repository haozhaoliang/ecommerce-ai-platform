"""Bilingual visual walkthroughs grounded in the reviewed Mermaid sources."""
import json
from pathlib import Path

from artwork import ART, INK, MUTED, path, rect, svg, txt, wrap

HERE = Path(__file__).resolve().parent
PROJECT_DIAGRAMS = json.loads((HERE / "project_diagrams.json").read_text(encoding="utf-8"))
PLATFORM_DIAGRAMS = json.loads((HERE / "platform_diagrams.json").read_text(encoding="utf-8"))
ROLES = {
    "agent": "#345ba5", "control": "#345ba5", "knowledge": "#267650",
    "human": "#95631d", "service": "#7052ad", "platform": "#536174", "error": "#aa4444",
}
NAVY = "#12294d"


def overview(project, brand):
    """Reuse the factual workflow labels already visible in the independent project page."""
    number = project["slug"][:2]
    roles = {
        "02": ("agent","human","human","service"),
        "03": ("control","agent","agent","service"),
        "04": ("platform","human","knowledge","control"),
        "05": ("control","platform","service","human"),
        "06": ("knowledge","human","control","agent"),
        "07": ("control","service","service","platform"),
        "08": ("human","control","platform","knowledge"),
    }[number]
    stages = [
        (role, step["title"]["zh"], step["title"]["en"], step["text"]["zh"], step["text"]["en"])
        for role, step in zip(roles, project["stages"])
    ]
    return ("overview", brand["cn"], brand["name"], project["figures"][0], "list", stages)


def render(number, item, lang, compact):
    _name, zh_title, en_title, _source, layout, steps = item
    cn = lang == "zh"
    title = zh_title if cn else en_title
    canvas = 420 if compact else 920
    columns = 1 if compact else 2
    card_width = 380 if compact else 407
    gap = 20 if compact else 30
    ordered = layout == "flow"
    sizes = []
    wrapped = [wrap(step[3] if cn else step[4], cn, 38 if compact else 42) for step in steps]
    headers = [wrap(step[1] if cn else step[2], cn, 29 if compact else 33) for step in steps]
    for start in range(0,len(steps),columns):
        count = max((len(head)-1)*22+len(lines)*20
                    for head,lines in zip(headers[start:start+columns],wrapped[start:start+columns]))
        sizes.append(max(131, count+82))
    top = 130
    bottom = top+sum(sizes)+gap*(len(sizes)-1)
    body = rect(1,1,canvas-2,bottom+20,"#eff4fb","#cbd9ed",20)
    body += rect(8,8,canvas-16,105,NAVY,NAVY,15)
    page = ("平台" if cn else "PLATFORM") if number == "platform" else number
    kind = ("执行顺序" if ordered else "职责与边界") if cn else ("EXECUTION ORDER" if ordered else "ROLES AND BOUNDARIES")
    body += txt(23,35,f"{page}  /  {kind}",14,"#c3d9ff",700)
    title_lines = wrap(title,cn,33 if compact else 66)
    if compact and len(title_lines)>1 and " · " in title:
        lead, tail = title.split(" · ",1)
        title_lines = wrap(lead,cn,33)+wrap(tail,cn,33)
    for index,line in enumerate(title_lines):
        body += txt(23,68+index*24,line,22 if compact else 29,"#ffffff",700)
    positions = []
    y = top
    for index,height in enumerate(sizes):
        total = min(columns,len(steps)-index*columns)
        for col in range(total):
            actual = 1-col if ordered and index%2 and columns == 2 else col
            x = 20 if compact else 36+actual*440
            if total == 1 and columns == 2 and not ordered:
                positions.append((x,y,canvas-72,height))
            else:
                positions.append((x,y,card_width,height))
        y+=height+gap
    if ordered:
        for (x,y,width,height),(nx,ny,nw,_) in zip(positions,positions[1:]):
            if y == ny:
                left,right=(x+width+2,nx-4) if x<nx else (x-2,nx+nw+4)
                body += path([(left,y+62),(right,y+62)])
            else:
                center=x+width//2
                assert center == nx+nw//2
                body += path([(center,y+height+2),(center,ny-4)])
    for index,((x,y,width,height),step,head,content) in enumerate(zip(positions,steps,headers,wrapped),1):
        color=ROLES[step[0]]
        body += rect(x,y,width,height,"#ffffff","#cddbef",13)
        body += rect(x+14,y+13,28,25,color,color,6)
        body += txt(x+19,y+31,f"{index:02}",13,"#ffffff",700)
        for line_no,line in enumerate(head):
            body += txt(x+52,y+31+22*line_no,line,16 if compact else 18,INK,700)
        for line_no,line in enumerate(content):
            body += txt(x+16,y+63+22*(len(head)-1)+20*line_no,line,15 if compact else 16,MUTED)
    return svg(canvas,bottom+22,title,body)


def write_walkthroughs(projects, brands):
    for project in projects:
        number=project["slug"][:2]
        if number in PROJECT_DIAGRAMS:
            cards=[overview(project,brands[number]),*PROJECT_DIAGRAMS[number]["figures"]]
            write_set(number,cards)
    write_set("platform",PLATFORM_DIAGRAMS)


def write_set(number, cards):
    for card in cards:
        for lang in ("en","zh"):
            for compact in (False,True):
                suffix=f"{'-mobile' if compact else ''}-{lang}.svg"
                target=ART/f"{number}-{card[0]}{suffix}"
                target.write_text(render(number,card,lang,compact),encoding="utf-8")
