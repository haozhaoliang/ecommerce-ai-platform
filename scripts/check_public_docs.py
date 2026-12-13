"""校验公开 Markdown 本地链接，且不打印潜在敏感内容。"""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT=Path(__file__).resolve().parents[1]


def headers(text):
    masked=re.sub(r'^```[^\n]*\n.*?^```[ \t]*$', '',text,flags=re.M|re.S)
    return {re.sub(r'[^\w\- ]','',h.strip().lower()).replace(' ','-')
            for h in re.findall(r'^#{1,6}\s+([^\n]+)',masked,re.M)}


def main():
    docs=list(ROOT.glob('*.md'))+list((ROOT/'docs').rglob('*.md'))
    docs+=list(ROOT.glob('0*/README*.md'))
    docs+=list((ROOT/'01-ai-customer-service/customer-service').glob('*.md'))
    count=0
    errors=[]
    private=re.compile(r'/Users/[^/]+/|/var/' r'folders/|-----BEGIN .*PRIVATE KEY-----|ghp_[A-Za-z0-9]{24,}')
    for doc in docs:
        text=doc.read_text()
        if private.search(text):
            errors.append(f'{doc.relative_to(ROOT)} has a possible private path or credential pattern')
        if len(re.findall(r'^```',text,re.M))%2:
            errors.append(f'{doc.relative_to(ROOT)} has an unclosed code fence')
        paragraphs=re.sub(r'^```[^\n]*\n.*?^```[ \t]*$','',text,flags=re.M|re.S)
        for link in re.findall(r'\]\(([^ )]+)\)',paragraphs):
            url=urlsplit(link)
            if url.scheme:
                continue
            target=doc.parent/unquote(url.path) if url.path else doc
            if not target.exists():
                errors.append(f'{doc.relative_to(ROOT)} has missing link {link}')
            elif url.fragment and target.suffix=='.md' and unquote(url.fragment) not in headers(target.read_text()):
                errors.append(f'{doc.relative_to(ROOT)} has missing heading {link}')
            count+=1
    for error in errors:
        print(error)
    print(f'{len(docs)} Markdown files, {count} local links checked')
    return 1 if errors else 0


if __name__=='__main__':
    raise SystemExit(main())
