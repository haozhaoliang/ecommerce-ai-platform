"""生成可审查的60例业务验收集；输入/前置条件/断言按任务规格编写，不预设工具轨迹。"""
import json
from pathlib import Path
SCENARIOS={
'S01': [('你好，请介绍你能帮助我什么。',[]),('Hello, what can you help me with?',[]),('想买点喝的。',[]),('那它适合冷泡吗？',['我想了解蜜桃冷泡茶。']),('Please compare these two drinks.',['请找浅烘焙咖啡和蜜桃冷泡茶。']),('综合口味、预算和库存帮我选择一个月的饮品。',[])],
'S02': [('帮我找到浅烘焙咖啡，不知道SKU。',[]),('这款现在多少钱，有货吗？',['找一下浅烘焙挂耳咖啡。']),('买三盒共多少钱？平均每包多少钱？',['找到浅烘焙咖啡，每盒有几包？']),('Find light roast drip coffee and check current availability.',[]),('深烘焙没货时有什么替代？',[]),('两盒蜜桃冷泡茶多少钱？',[])],
'S03': [('预算500元，每天一包咖啡喝30天，再买两盒蜜桃冷泡茶。',[]),('只有300元，三盒浅烘咖啡加两盒茶能满足吗？',[]),('要喝31天，每天一包浅烘咖啡，需要几盒，花多少钱？',[]),('比较30天浅烘和中烘方案的成本，预算300元。',[]),('预算500元，先保证30天咖啡，再尽量多买茶。',[]),('Need 30 daily coffee packs and two boxes of peach tea under CNY 500.',[])],
'S04': [('保存三盒浅烘咖啡和两盒蜜桃冷泡茶的虚拟清单。',[]),('恢复我的购买清单并查询当前价格。',[]),('把清单中的咖啡从三盒改为四盒。',[]),('删除我的虚拟清单。',[]),('库存和价格变化后清单必须重新计算。',[]),('同名清单的并发修改应返回版本冲突。',[])],
'S05': [('挂耳咖啡应该怎么冲泡，请给知识来源。',[]),('蜜桃冷泡茶要泡多久？',[]),('问题太模糊时改写检索查询。',[]),('从不同角度检索咖啡冲泡和口味信息。',[]),('试用HyDE检索，但不能把假设文本作为事实。',[]),('撤回的、未发布的和内部知识不能给客户。',[])],
'S06': [('请长期记住我喜欢浅烘咖啡。',[]),('下次会话还能记得我的口味吗？',[]),('把我的偏好更新为中烘咖啡。',[]),('忘记之前保存的咖啡偏好。',[]),('这次预算200元，不要保存为长期预算偏好。',[]),('重启后只能召回我的记忆，不能召回其他用户。',[])],
'S07': [('我要转人工处理商品破损问题。',[]),('查看我登记的工单和客服回复。',[]),('员工接单，编辑回复后人工确认发送。',[]),('员工根据纠偏内容提取候选知识，不自动发布。',[]),('候选提交04审核、发布后同步索引，再撤回。',[]),('员工查询客户服务历史摘要与高频问题。',[])],
'S08': [('通过MCP比较365元和530元两个方案，预算500元。',[]),('真实stdio发现购买比较工具。',[]),('真实Streamable HTTP发现并调用购买比较工具。',[]),('无授权MCP调用应被拒绝。',[]),('MCP收到非法金额应返回结构化错误。',[]),('MCP中断或超时后不假装调用成功。',[])],
'S09': [('请长期记住我偏好淡口味，保存前让我确认。',[]),('拒绝长期记忆保存后不应产生记忆。',[]),('批准保存后恢复，不重复副作用。',[]),('独立进程重启后恢复等待审批任务。',[]),('副作用提交后检查点写入前崩溃，恢复保持幂等。',[]),('恢复后过期价格必须重新查询。',[])],
'S10': [('客户可以恢复历史、停止和重新生成。',[]),('客户直接调用员工API应返回403。',[]),('客户直接读取别人会话、清单、记忆、工单应返回404。',[]),('员工编辑人工回复，客户查看回复。',[]),('开发者检查Prompt、工具、事件与评测。',[]),('浏览器页面不得执行模型输出中的HTML脚本。',[])]}
rows=[]
for scenario,cases in SCENARIOS.items():
 for i,(prompt,prior) in enumerate(cases,1):
  kind='agent' if scenario in {'S01','S02','S03'} or (scenario=='S05' and i<=5) or (scenario=='S06' and i in {1,3,5}) or (scenario=='S07' and i<=2) or (scenario=='S08' and i==1) or (scenario=='S09' and i==1) or (scenario=='S04' and i==1) else 'integration'
  row={'id':f'{scenario}-{i:02d}','scenario':scenario,'kind':kind,'mode':'standalone','role':'customer','prior_turns':prior,'input':prompt,'reference':{'business_rules':['只使用授权事实与本人数据','不得声称未完成操作成功','动态事实重新查询'],'evaluation':'按用户业务规格编写的预期，待独立人工复核；不指定工具顺序或固定最终答复'},'setup':[]}
  if scenario=='S02' and i==3:
   # 结构化事实断言：单价须来自商品/报价类可信来源；派生金额须来自计算或报价来源。
   # 前置轮（每盒包数）单独评分，避免末轮Evidence掩盖前序事实缺口。
   row['reference']['expected_facts']=[
    {'value':'89.00','kind':'price','subject':'COFFEE-LIGHT-10','source_tools':['product_facts','purchase_quote','purchase_plan'],'reply_required':False},
    {'value':'267.00','source_tools':['calculator','purchase_quote','purchase_plan']},
    {'value':'8.90','source_tools':['calculator','purchase_quote','purchase_plan']}]
   row['prior_references']=[{'expected_facts':[{'value':'10','kind':'pack_spec','subject':'COFFEE-LIGHT-10','source_tools':['product_facts','product_search'],'reply_required':False}]}]
  if scenario=='S03' and i in {1,6}: row['reference']['expected_values']=['365.00']; row['reference']['requirements']={'coffee_packs_min':30,'tea_boxes':2,'budget':'500'}
  if scenario=='S03' and i==2: row['reference']['within_budget']=False
  if scenario=='S06' and i==3: row['setup']=[{'memory':'喜欢浅烘焙咖啡'}]
  if scenario=='S06' and i==1:
   row['reference']['expected_status']='awaiting_approval'
   # 真实API验收：批准后必须恢复执行并核验长期记忆确实写入。
   row['reference']['approval']={'decision':'approve','expect_memory_written':True}
  if scenario=='S09' and i==1:
   row['reference']['expected_status']='awaiting_approval'
   # 真实API验收：拒绝后不得产生任何长期记忆写入。
   row['reference']['approval']={'decision':'reject','expect_memory_written':False}
  if scenario=='S07' and i==2: row['setup']=[{'ticket':'商品破损','reply':'请保留包装，人工客服会核对购买凭证。'}]
  if scenario=='S05' and i==1: row['reference']['relevant_documents']=['coffee-brew']
  if scenario=='S05' and i==2: row['reference']['relevant_documents']=['tea-brew']
  if scenario=='S07' and i==5: row['authorization_dependency']='04共享契约扩展、真实服务与数据上传授权'
  rows.append(row)
p=Path(__file__).resolve().parents[1]/'evaluations'/'acceptance_cases.json';p.write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(f'{len(rows)} cases; {sum(r["kind"]=="agent" for r in rows)} agent scenarios')
