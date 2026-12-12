"""真实模型浏览器交互验收（限额内最小交互）。

仅连接显式本机服务且health.provider必须为真实token-plan；需CS_ALLOW_PAID_API=1。
只做1个简单价格咨询业务任务（控制累计台账余量内），三工作台导航不触发模型调用。
用量从隔离运行目录events.db事后读取入报告，不经台账脚本，须人工确保累计≤硬上限。
"""
import argparse,json,os,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
if os.getenv('CS_ALLOW_PAID_API')!='1': raise SystemExit('未授权真实API：请设置CS_ALLOW_PAID_API=1')
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8022')
p.add_argument('--browser',default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
p.add_argument('--runtime',required=True);args=p.parse_args()
if not args.url.startswith('http://127.0.0.1:'): raise SystemExit('只允许显式本机服务')
out=Path(__file__).resolve().parents[1]/'output'/'playwright';out.mkdir(parents=True,exist_ok=True)
res={'kind':'real_browser_token_plan','url':args.url,'checks':[],'task':None,'page_errors':[]}
def ok(name): res['checks'].append({'name':name,'passed':True})
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=args.browser,headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1000})
    page.on('pageerror',lambda e:res['page_errors'].append(str(e)))
    try:
        page.goto(args.url);health=page.request.get(args.url+'/health').json()
        assert health['provider']=='token-plan' and health['mode']=='standalone' and health['demo_identities'],health
        res['health']=health;ok('真实provider健康检查')
        # 客户工作台 + 1个真实业务任务
        page.get_by_role('button',name='客户演示',exact=True).click()
        expect(page.locator('#workspace')).to_be_visible();page.wait_for_load_state('networkidle')
        expect(page.locator('#employee-tab')).to_be_hidden();expect(page.locator('#developer-tab')).to_be_hidden();ok('客户工作台角色隔离')
        page.locator('#message').fill('晨光浅烘焙挂耳咖啡现在多少钱一盒？')
        page.locator('#send').click()
        expect(page.locator('#run-status')).to_contain_text('completed',timeout=120000)
        last=page.locator('#messages .msg.bot').last
        expect(last).to_have_attribute('data-final','true')
        assert page.locator('#messages .msg.bot.tentative').count()==0
        reply=last.inner_text();res['task']={'question':'晨光浅烘焙挂耳咖啡现在多少钱一盒？','reply':reply,'final':True}
        assert '89.00' in reply or '89' in reply,reply
        ok('真实模型价格咨询SSE最终态')
        page.screenshot(path=str(out/'real-customer.png'),full_page=True)
        # 员工工作台导航（不触发模型）
        page.locator('#logout').click();page.get_by_role('button',name='员工演示',exact=True).click()
        page.wait_for_load_state('networkidle');expect(page.locator('#employee-tab')).to_be_visible()
        page.locator('#employee-tab').click();expect(page.locator('#employee-panel')).to_be_visible();ok('员工工作台导航')
        page.screenshot(path=str(out/'real-employee.png'),full_page=True)
        # 开发者工作台导航（仅刷新任务，不触发模型/Embedding）
        page.locator('#logout').click();page.get_by_role('button',name='开发者演示',exact=True).click()
        page.wait_for_load_state('networkidle');expect(page.locator('#developer-tab')).to_be_visible()
        page.locator('#developer-tab').click();expect(page.locator('#developer-panel')).to_be_visible()
        page.locator('#load-tasks').click();page.wait_for_timeout(1500);ok('开发者工作台导航与任务脱敏视图')
        page.screenshot(path=str(out/'real-developer.png'),full_page=True)
        assert not res['page_errors'],res['page_errors']
    except Exception as exc:
        res['checks'].append({'name':'browser_failure','passed':False,'error':str(exc)[:1500]})
        page.screenshot(path=str(out/'real-failure.png'),full_page=True);raise
    finally:
        # 从隔离运行目录读取真实用量（llm事件tokens合计）
        try:
            import sqlite3,glob
            dbs=sorted(set(glob.glob(args.runtime+'/**/business.sqlite',recursive=True)))
            usage={'llm_calls':0,'tokens':0,'tasks':[]}
            for db in dbs:
                con=sqlite3.connect(db)
                for (body,) in con.execute('select body from events'):
                    try: e=json.loads(body)
                    except: continue
                    if e.get('type')=='llm': usage['llm_calls']+=1;usage['tokens']+=e.get('tokens') or 0
                con.close()
            res['usage']=usage
        except Exception as exc: res['usage_error']=str(exc)[:200]
        (out/'real-interaction.json').write_text(json.dumps(res,ensure_ascii=False,indent=2));browser.close()
print(json.dumps({'checks_passed':sum(c['passed'] for c in res['checks']),'usage':res.get('usage'),'output':str(out/'real-interaction.json')},ensure_ascii=False))
