"""真实浏览器验收三个工作台；仅连接显式本地合成测试服务，不调用付费模型。"""
import argparse,json,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8011');p.add_argument('--browser',default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');args=p.parse_args()
if not args.url.startswith('http://127.0.0.1:'): raise SystemExit('只允许显式本机测试服务')
out=Path(__file__).resolve().parents[1]/'output'/'playwright';out.mkdir(parents=True,exist_ok=True)
results=[];errors=[];stamp=str(int(time.time()));issue='浏览器验收包装破损 '+stamp
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=args.browser,headless=True)
 page=browser.new_page(viewport={'width':1440,'height':1000})
 page.on('pageerror',lambda e:errors.append(str(e)))
 def passed(name): results.append({'case':name,'passed':True})
 try:
  page.goto(args.url);health=page.request.get(args.url+'/health').json()
  assert health['provider']=='mock' and health['mode']=='standalone' and health['demo_identities']
  page.get_by_role('button',name='客户演示',exact=True).click();expect(page.locator('#workspace')).to_be_visible();page.wait_for_load_state('networkidle')
  expect(page.locator('#employee-tab')).to_be_hidden();expect(page.locator('#developer-tab')).to_be_hidden();passed('客户工作台与角色导航')
  page.get_by_role('button',name='新建会话',exact=True).click()
  page.locator('#message').fill('你好，这是离线浏览器验收。');page.locator('#send').click();expect(page.locator('#run-status')).to_contain_text('completed',timeout=15000)
  expect(page.locator('#messages')).to_contain_text('[离线测试模式]');passed('对话SSE与离线标记')
  # 第四轮：最终回答必须携带已验证标记，流式暂定内容不得残留为最终答案。
  expect(page.locator('#messages .msg.bot').last).to_have_attribute('data-final','true')
  assert page.locator('#messages .msg.bot.tentative').count()==0;passed('SSE最终验证态标记')
  page.locator('#regenerate').click();expect(page.locator('#run-status')).to_contain_text('completed',timeout=15000)
  expect(page.locator('#messages .msg.bot').last).to_have_attribute('data-final','true');passed('重新生成')
  page.locator('#product-query').fill('浅烘焙咖啡');page.locator('#search-form button').click()
  coffee=page.locator('#products .product-card').filter(has_text='晨光浅烘焙挂耳咖啡');expect(coffee).to_contain_text('89.00');coffee.get_by_role('button',name='加入虚拟清单').click()
  page.get_by_label('COFFEE-LIGHT-10 数量',exact=True).fill('3');page.get_by_label('COFFEE-LIGHT-10 数量',exact=True).press('Tab')
  page.locator('[data-tool=catalog]').click();page.locator('#product-query').fill('蜜桃冷泡茶');page.locator('#search-form button').click()
  tea=page.locator('#products .product-card').filter(has_text='蜜桃冷泡茶');tea.get_by_role('button',name='加入虚拟清单').click()
  page.get_by_label('TEA-PEACH-10 数量',exact=True).fill('2');page.get_by_label('TEA-PEACH-10 数量',exact=True).press('Tab')
  page.locator('#list-name').fill('浏览器月度饮品 '+stamp);page.locator('#list-budget').fill('500');page.locator('#quote-basket').click();expect(page.locator('#quote-result')).to_contain_text('365.00');expect(page.locator('#quote-result')).to_contain_text('8.90');passed('商品发现与365元预算计算')
  page.locator('#save-basket').click();expect(page.locator('#saved-lists')).to_contain_text('浏览器月度饮品 '+stamp);passed('保存与恢复清单')
  page.locator('[data-tool=memory]').click();page.locator('#memory-text').fill('浏览器验收偏好浅烘焙 '+stamp);page.locator('#memory-form button').click()
  memory=page.locator('#memories .item-card').filter(has_text=stamp);expect(memory).to_be_visible();memory.get_by_role('button',name='修改').click();page.locator('#memory-text').fill('浏览器验收改为中烘焙 '+stamp);page.locator('#memory-form button').click();expect(memory).to_contain_text('中烘焙');memory.get_by_role('button',name='遗忘').click();expect(memory).to_have_count(0);passed('偏好保存更新与遗忘')
  page.locator('[data-tool=tickets]').click();page.locator('#ticket-summary').fill(issue);page.locator('#ticket-form button').click();expect(page.locator('#my-tickets')).to_contain_text(issue);passed('主动人工问题登记')
  page.screenshot(path=str(out/'customer.png'),full_page=True)
  page.locator('#logout').click();page.get_by_role('button',name='员工演示',exact=True).click();page.wait_for_load_state('networkidle');expect(page.locator('#employee-tab')).to_be_visible();page.locator('#employee-tab').click()
  ticket=page.locator('#employee-tickets .ticket-card').filter(has_text=issue);expect(ticket).to_be_visible();ticket.get_by_label('工单状态').select_option('in_progress');ticket.get_by_role('button',name='确认更新并回复').click();expect(ticket.locator('.badge')).to_have_text('in_progress')
  ticket.get_by_label('工单状态').select_option('resolved');ticket.get_by_label('人工回复').fill('人工确认：已登记包装破损，请保留购买凭证。');ticket.get_by_role('button',name='确认更新并回复').click();expect(ticket).to_contain_text('人工确认');passed('员工接单状态流转与人工回复')
  ticket.get_by_role('button',name='提取候选').click();page.locator('#candidate-product').fill('coffee-light');page.locator('#candidate-form button').click();expect(page.locator('#candidates')).to_contain_text('不可信知识');passed('候选知识与人工审核边界')
  page.screenshot(path=str(out/'employee.png'),full_page=True)
  page.locator('#logout').click();page.get_by_role('button',name='客户演示',exact=True).click();page.wait_for_load_state('networkidle');page.locator('[data-tool=tickets]').click();expect(page.locator('#my-tickets .ticket-card').filter(has_text=issue)).to_contain_text('人工确认');passed('客户查看人工回复')
  page.locator('#logout').click();page.get_by_role('button',name='开发者演示',exact=True).click();page.wait_for_load_state('networkidle');expect(page.locator('#developer-tab')).to_be_visible();page.locator('#developer-tab').click();expect(page.locator('#developer-panel')).to_be_visible()
  page.locator('#rag-query').fill('挂耳咖啡如何冲泡');page.locator('#rag-search').click();expect(page.locator('#rag-result')).to_contain_text('coffee-brew',timeout=10000);passed('开发者RAG诊断')
  page.locator('#mcp-discover').click();expect(page.locator('#mcp-result')).to_contain_text('compare_purchase_options',timeout=20000);page.locator('#mcp-call').click();expect(page.locator('#mcp-result')).to_contain_text('月度饮品方案',timeout=20000);passed('开发者真实MCP发现与调用')
  page.locator('#evaluate').click();expect(page.locator('#evaluation-result')).to_contain_text('"passed": 9',timeout=10000);page.get_by_text('Prompt版本与工具Schema',exact=True).click();page.locator('#load-prompts').click();expect(page.locator('#prompts-result')).to_contain_text('version');passed('开发者评测与只读Prompt')
  page.screenshot(path=str(out/'developer.png'),full_page=True)
  page.locator('[data-panel=service]').click();page.evaluate("message('assistant','<img src=x onerror=window.__xss=true><script>window.__xss=true</script>')")
  assert page.evaluate('window.__xss || false') is False
  assert page.locator('#messages img').count()==0;passed('模型文本HTML注入阻断')
  page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(out/'mobile.png'),full_page=True)
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
  passed('移动端无横向溢出')
  assert not errors,errors
 except Exception as exc:
  results.append({'case':'browser_failure','passed':False,'error':str(exc)[:1500]});page.screenshot(path=str(out/'failure.png'),full_page=True);raise
 finally:
  (out/'report.json').write_text(json.dumps({'kind':'real_browser_synthetic_offline_model','cases':results,'passed':sum(r['passed'] for r in results),'total':len(results),'page_errors':errors},ensure_ascii=False,indent=2));browser.close()
print(json.dumps({'passed':len(results),'output':str(out)},ensure_ascii=False))
