"""Validate standalone visual assets, source digests and direct README embeds."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree

ROOT=Path(__file__).resolve().parents[2]
DESIGN=ROOT/'docs/design'
MMD=re.compile(r'^\x60{3}mermaid[ \t]*\n(.*?)\n^\x60{3}[ \t]*$',re.M|re.S)
EMBED=re.compile(r'!\[[^\n]*(?:[^\n])?\]\(([^\n )]+\.svg)\)')


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]

    def handle_starttag(self,tag,attrs):
        fields=dict(attrs)
        if tag in ('a','img'):
            uri=fields.get('href' if tag=='a' else 'src')
            if uri: self.links.append(uri)
            if tag=='img': assert fields.get('alt'),uri


def inspect_svg(path):
    element=ElementTree.parse(path).getroot()
    assert element.tag.endswith('svg') and element.get('viewBox'),path
    assert path.stat().st_size<360_000,path
    for item in element.iter():
        assert item.tag.split('}')[-1] not in ('script','foreignObject'),path
        for key,value in item.attrib.items():
            assert not key.lower().startswith('on'),path
            if key.split('}')[-1]=='href':
                assert value.startswith('#'),path
    return element


def main():
    figures=json.loads((DESIGN/'components/figures.json').read_text())
    assert len(figures)==44
    for item in figures:
        path=ROOT/item
        image=inspect_svg(path.with_suffix('.svg'))
        assert image.get('data-source-sha256')==hashlib.sha256(path.read_bytes()).hexdigest(),item
    for path in (DESIGN/'assets').glob('*.svg'):
        inspect_svg(path)
    pages=[ROOT/'README.md',ROOT/'README_CN.md']
    pages.extend((ROOT/'docs/projects').glob('*/README*.md'))
    assert len(pages)==18
    total=0
    for page in pages:
        text=page.read_text()
        embeds=[uri for uri in EMBED.findall(text) if '/diagrams/' in '/'+uri]
        is_root=page.parent==ROOT
        assert len(embeds)==(0 if is_root else 3),(page,len(embeds))
        blocks=MMD.findall(text)
        assert len(blocks)==len(embeds),page
        for uri,code in zip(embeds,blocks):
            path=(page.parent/uri).with_suffix('.mmd')
            assert path.read_text().strip()==code.strip(),path
        html=Links()
        html.feed(text)
        for uri in html.links:
            url=urlsplit(uri)
            if not url.scheme and not uri.startswith('#'):
                assert (page.parent/url.path).exists(),(page,uri)
        if is_root:
            assert len(re.findall(r"\| \[Pages\]\(https://haozhaoliang\.github\.io/ecommerce-ai-platform/(?:en|zh)/0[1-8]-",text))==8
            assert "docs/public/ARCHITECTURE.md" in text
        total+=len(embeds)
    print(f"{len(figures)} source-matched figures, 25 brand SVGs, {len(pages)} pages and {total} direct diagram embeds")


if __name__=="__main__":
    main()
