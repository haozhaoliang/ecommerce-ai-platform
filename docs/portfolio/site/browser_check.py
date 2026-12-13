"""Exercise the portfolio in Chromium using ordinary site navigation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PROJECTS = json.loads((HERE/"projects.json").read_text())


class ServerHandler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *arguments):
        pass


def pages(sample):
    slugs=["", *(p["slug"] for p in PROJECTS[:1] if sample)] if sample else ["",*(p["slug"] for p in PROJECTS)]
    return [(lang,slug) for lang in ("en","zh") for slug in slugs]


def inspect_site(browser, base, route, width, scheme, evidence):
    lang,slug=route
    url=f"{base}{lang}/{slug+'/' if slug else ''}"
    page=browser.new_page(viewport={"width":width,"height":950},color_scheme=scheme)
    broken=[]
    page.on("pageerror",lambda error:broken.append(str(error)))
    try:
        response=page.goto(url,wait_until="load",timeout=35000)
        assert response and response.ok,(url,response.status if response else None)
        assert page.locator("html").get_attribute("lang")==("zh-CN" if lang=="zh" else "en")
        assets=page.locator("main img").evaluate_all("""async images=>{
            return Promise.all(images.filter(i=>!i.closest('details')).map(async i=>{
                await i.decode();
                const b=i.getBoundingClientRect();
                return {file:i.getAttribute('src'),width:b.width,right:b.right,natural:i.naturalWidth};
            }));
        }""")
        assert all(a["width"]>150 and a["right"]<=width+2 and a["natural"]>0 for a in assets),(url,width,assets)
        assert page.evaluate("document.documentElement.scrollWidth")<=width+2,(url,width)
        assert page.locator("main h1").count()==1
        assert page.evaluate("(dark)=>matchMedia('(prefers-color-scheme: dark)').matches===dark",scheme=="dark")
        gallery_assets=page.locator("main details img").evaluate_all(
            "async images=>Promise.all(images.map(async i=>{await i.decode();return i.naturalWidth;}))")
        assert all(width>0 for width in gallery_assets),(url,gallery_assets)
        link=page.locator("header a[hreflang]")
        other=page.request.get(link.get_attribute("href") if link.get_attribute("href").startswith("https") else link.evaluate("(a)=>a.href"))
        assert other.ok,(url,other.status)
        opener=page.locator("main a[data-zoom]").first
        opener.click()
        assert page.locator("dialog").is_visible()
        page.keyboard.press("Escape")
        assert not page.locator("dialog").is_visible()
        assert not broken,(url,broken)
        if (not slug and (lang,width,scheme) in {("en",1440,"light"),("zh",390,"dark")} or
            slug.startswith("01-") and (lang,width,scheme) in {("zh",1440,"light"),("en",390,"dark")} or
            slug.startswith("07-") and (lang,width,scheme)==("zh",390,"dark")):
            page.screenshot(path=evidence/f'{slug[:2] or "home"}-{lang}-{width}-{scheme}.png',animations="disabled")
        return {"lang":lang,"page":slug or "home","width":width,"theme":scheme,"images":len(assets),"expandable_images":len(gallery_assets)}
    finally:
        page.close()


def inspect_artwork(browser, base, names):
    page=browser.new_page()
    results=[]
    try:
        for name in names:
            response=page.goto(base+"assets/artwork/"+name,wait_until="load")
            assert response and response.ok,name
            overflow=page.evaluate("""()=>{
                const root=document.documentElement, b=root.viewBox.baseVal;
                return [...root.querySelectorAll('text')].filter(t=>{
                    const r=t.getBBox();
                    return r.x<0 || r.y<0 || r.x+r.width>b.width-4 || r.y+r.height>b.height-4;
                }).map(t=>t.textContent);
            }""")
            assert not overflow,(name,overflow)
            results.append(name)
    finally:
        page.close()
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    origin=parser.add_mutually_exclusive_group(required=True)
    origin.add_argument("--directory", type=Path, help="Directory containing the built ecommerce-ai-platform folder")
    origin.add_argument("--url", help="Published URL including the repository path")
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--chromium", type=Path)
    parser.add_argument("--sample",action="store_true")
    args=parser.parse_args()
    args.evidence.mkdir(parents=True,exist_ok=True)
    args.evidence=args.evidence.resolve()
    server=None
    if args.directory:
        server=ThreadingHTTPServer(("127.0.0.1",0),partial(ServerHandler,directory=str(args.directory.resolve())))
        Thread(target=server.serve_forever,daemon=True).start()
        base=f"http://127.0.0.1:{server.server_port}/ecommerce-ai-platform/"
    else:
        base=args.url.rstrip("/")+"/"
    sample=pages(args.sample)
    paths=[p["slug"][:2] for p in PROJECTS]
    artwork=[f"{prefix}-{lang}.svg" for prefix in ("platform","platform-mobile","01-agent","01-rag",*(f"{number}-overview" for number in paths)) for lang in ("en","zh")]
    def inspect_batch(jobs):
        with sync_playwright() as playwright, playwright.chromium.launch(
            executable_path=str(args.chromium) if args.chromium else None,headless=True,
            args=["--disable-http2"]) as browser:
            return [inspect_site(browser,base,route,width,scheme,args.evidence) for route,width,scheme in jobs]
    jobs=[(route,width,scheme) for route in sample for width in (1440,390) for scheme in ("light","dark")]
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            groups=list(pool.map(inspect_batch,[jobs[i::3] for i in range(3)]))
        with sync_playwright() as playwright, playwright.chromium.launch(
            executable_path=str(args.chromium) if args.chromium else None,headless=True,
            args=["--disable-http2"]) as browser:
            checked=inspect_artwork(browser,base,artwork)
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=str(args.chromium) if args.chromium else None,headless=True)
            page=browser.new_page()
            page.goto(base,wait_until="commit",timeout=30000)
            page.wait_for_url("**/en/",timeout=15000)
            browser.close()
        report={"environment":"hosted" if args.url else "local Chromium with project subpath",
                "pages":[row for group in groups for row in group],"artwork":checked}
        (args.evidence/"browser-checks.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
        print(f'{len(jobs)} page / viewport / color variants and {len(checked)} original SVG text bounds passed')
    finally:
        if server:
            server.shutdown()
            server.server_close()

if __name__=="__main__":
    main()
