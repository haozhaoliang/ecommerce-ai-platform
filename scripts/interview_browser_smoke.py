"""Playwright 验证隔离首用流程。只允许本次启动器给出的回环地址，不接触原实例。"""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

repo=Path(__file__).resolve().parents[1]
workspace=Path(os.environ['DEMO_WORKSPACE'])
manifest=json.loads((workspace/'endpoints.json').read_text())
links=manifest['links']
allowed={urlsplit(url).netloc for url in [*links.values(),manifest['guide']]}
password=os.environ['DEMO_TEST_ADMIN']
sales=os.environ['DEMO_TEST_SALES']
proof=workspace
fixture=repo/'docs/demo/fixtures/synthetic-thermos.mp4'

def restrict(route):
    scheme,host,*_=urlsplit(route.request.url)
    if scheme in ('http','https') and host not in allowed:
        route.abort()
    else:
        route.continue_()

def login(page, key, username='stage1-admin', secret=password):
    unauthenticated = []
    def track_prelogin(response):
        if response.status == 401 and '/api/' in response.url:
            unauthenticated.append(urlsplit(response.url).path)
    page.on('response', track_prelogin)
    page.goto(links[key])
    expect(page.locator('#password')).to_be_visible(timeout=12000)
    page.locator('#username').fill(username)
    page.locator('#password').fill(secret)
    page.remove_listener('response', track_prelogin)
    assert not unauthenticated, (key, unauthenticated)
    button='登录工作台' if key=='01' else '立即登录'
    with page.expect_response(lambda res: res.url.endswith('/api/auth/login')) as call:
        page.get_by_role('button',name=button).click()
    assert call.value.status==200, (key, call.value.status)

with sync_playwright() as pw:
    chromium = os.environ.get('INTERVIEW_CHROMIUM_EXECUTABLE')
    options = {'executable_path': chromium} if chromium else {}
    with pw.chromium.launch(headless=True, **options) as browser:
        context=browser.new_context(accept_downloads=True)
        context.set_default_timeout(16000)
        context.route('**/*',restrict)
        guide=context.new_page()
        guide.goto(manifest['guide'])
        expect(guide.get_by_text('5 个演示入口已就绪。')).to_be_visible()
        with guide.expect_download() as sample:
            guide.get_by_role('link',name='下载合成 MP4').click()
        downloaded=Path(sample.value.path()).read_bytes()
        assert hashlib.sha256(downloaded).digest()==hashlib.sha256(fixture.read_bytes()).digest()
        print('导航与原始合成文件 PASS',flush=True)

        clip=context.new_page()
        clip.goto(links['03'])
        clip.get_by_role('button',name='交付到素材中心').first.click()
        clip.get_by_placeholder('输入商品名 / SKU 编码搜索').fill(manifest['sku'])
        clip.get_by_role('button',name='搜索',exact=True).click()
        clip.get_by_role('button',name='500 ml SKU '+manifest['sku']+' · 离线演示').click()
        clip.get_by_label('复用本任务已导出的 MP4 切片（请先从 ZIP 解压）').set_input_files(str(fixture))
        with clip.expect_response(lambda res: res.request.method=='POST' and res.url.endswith('/api/delivery/clips')) as received:
            clip.get_by_role('button',name='交付已导出的切片',exact=True).click()
        assert received.value.status==200
        receipt=received.value.json()
        assert receipt['review_status']=='pending' and receipt['publish_status']=='draft'
        assert receipt['file_sha256']==hashlib.sha256(downloaded).hexdigest()
        print('03 交付及收据哈希 PASS',flush=True)

        assets=context.new_page()
        login(assets,'05')
        card=assets.get_by_role('article').filter(has_text=manifest['sku'])
        expect(card.get_by_text('审核：pending',exact=False)).to_be_visible()
        with assets.expect_download() as video:
            card.get_by_role('button',name='下载视频').click()
        assert Path(video.value.path()).read_bytes()==downloaded
        card.get_by_role('button',name='批准',exact=True).click()
        card.get_by_role('button',name='提交04知识待审').click()
        print('05 下载、审核并送 04 PASS',flush=True)

        review=context.new_page()
        login(review,'04')
        expect(review.get_by_role('heading',name='商品知识审核')).to_be_visible()
        doc=review.get_by_role('article').filter(has_text=manifest['sku'])
        expect(doc.get_by_role('button',name='通过',exact=True)).to_be_disabled()
        doc.get_by_label('填写经核对的商品知识正文（必填）').fill('这款合成演示保温杯的标注容量是 500 毫升。')
        with review.expect_response(lambda res: res.request.method=='POST' and res.url.endswith('/review')) as reviewed:
            doc.get_by_role('button',name='通过',exact=True).click()
        assert reviewed.value.status==200
        version = reviewed.value.json()['version']
        with review.expect_response(lambda res: res.request.method=='POST' and res.url.endswith('/publish')) as published:
            doc.get_by_role('button',name='发布',exact=True).click()
        assert published.value.status==200
        knowledge=str(published.value.json()['knowledge_id'])
        print('04 补写正文、审批和发布 PASS',flush=True)

        customer=context.new_page()
        login(customer,'01')
        customer.get_by_label('咨询内容').fill('请根据已发布知识说明 '+manifest['sku']+' 的容量。')
        customer.get_by_role('button',name='发送').click()
        expect(customer.get_by_text('[离线演示 · 知识摘录] 这款合成演示保温杯的标注容量是 500 毫升。',exact=True)).to_be_visible(timeout=30000)
        customer.get_by_text('查看业务证据与知识来源',exact=False).click()
        expect(customer.locator('.citation-card').get_by_text(
            f'知识 {knowledge} · v{version}',exact=False)).to_be_visible()
        expect(customer.locator('#run-status')).to_contain_text('外部模型请求 0 次')
        customer.screenshot(path=str(proof/'offline-demo-01-citation.png'))
        print('01 离线回答与知识 ID/版本引用 PASS',flush=True)

        quiz=context.new_page()
        login(quiz,'06')
        quiz.locator('select').filter(has=quiz.locator('option[value="product_knowledge"]')).select_option('product_knowledge')
        quiz.get_by_label('商品编码').fill(manifest['product'])
        quiz.get_by_role('spinbutton').fill('1')
        with quiz.expect_response(lambda res: res.url.endswith('/api/quiz/generate')) as generated:
            quiz.get_by_role('button',name='AI 出题').click()
        assert generated.value.status==200
        data=generated.value.json()
        assert data['generation_mode']=='offline-template' and data['review_status']=='pending_review'
        quiz.get_by_role('button',name='查看试卷').click()
        expect(quiz.get_by_role('region',name='试卷知识来源').get_by_text(
            f'知识 ID：{knowledge} · 版本：{version}',exact=False)).to_be_visible()
        print('06 生成离线草稿与预览来源 PASS',flush=True)

        candidate_context = browser.new_context()
        candidate_context.route('**/*',restrict)
        candidate = candidate_context.new_page()
        login(candidate,'06','offline-sales',sales)
        expect(candidate.get_by_role('heading',name='AI 考核')).to_be_visible()
        expect(candidate.get_by_role('button',name='查看试卷')).to_have_count(0)
        print('06 考生无法预览待复核试卷 PASS',flush=True)
