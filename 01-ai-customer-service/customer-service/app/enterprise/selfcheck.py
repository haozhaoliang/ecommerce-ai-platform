"""离线链路自检：固定脚本驱动真实Agent状态机，验证工程链路而非模型智能。

脚本步骤是确定性测试夹具（与tests/enterprise的Scripted模式一致），
不调用任何模型API、不产生付费请求。用于开发者工作台离线演示完整执行轨迹：
取证→重复调用去重→知识检索(RAG)→计算→非法finish守卫纠正→业务finish。
"""
from ..llm.base import LLMDecision,ToolCall

def _tool(name,args,identifier):
    return LLMDecision(type='tool_call',tool_calls=[ToolCall(identifier,name,args)])

def _finish_ok(messages,tools):
    """收集真实工具消息中的证据ID与知识引用，提交合法业务finish。"""
    ids=[m['result']['evidence_id'] for m in messages if m.get('role')=='tool' and isinstance(m.get('result'),dict) and m['result'].get('evidence_id')]
    citations=[]
    for m in messages:
        if m.get('role')!='tool' or not isinstance(m.get('result'),dict): continue
        data=m['result'].get('data')
        if isinstance(data,dict):
            for item in data.get('items') or []:
                if isinstance(item,dict) and item.get('citation'): citations.append(item['citation'])
    return _tool('finish',{'answer':'链路自检完成：商品COFFEE-LIGHT-10单价89.00元，按给定数量3计算小计267.00元（合成示例数据，价格以实时查询为准）。','answer_kind':'business','evidence_ids':ids,'citations':citations[:5],'complete':True,'gaps':[]},'sc7')

def steps():
    """固定脚本：第3步与第2步完全相同用于演示去重；第6步非法finish用于演示守卫纠正。"""
    return [
        _tool('product_search',{'query':'浅烘焙咖啡'},'sc1'),
        _tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'sc2'),
        _tool('product_facts',{'sku':'COFFEE-LIGHT-10'},'sc3'),
        _tool('knowledge_search',{'query':'挂耳咖啡 冲泡'},'sc4'),
        _tool('calculator',{'operation':'multiply','values':['89.00','3']},'sc5'),
        _tool('finish',{'answer':'单价89.00元。','answer_kind':'business','evidence_ids':[],'complete':True,'gaps':[]},'sc6'),
        _finish_ok,
    ]

class ScriptedSelfCheck:
    """确定性脚本Provider：仅用于工程链路自检，不模拟业务智能。"""
    def __init__(self): self._steps=iter(steps())
    def chat(self,messages,tools):
        step=next(self._steps)
        return step(messages,tools) if callable(step) else step

def run_selfcheck(app,principal,task_id):
    """以脚本Provider运行真实Agent图；预算与正式运行同源，失败同样走可读回复。"""
    from .agent import Agent
    from .external_budget import budget
    agent=Agent(app,principal,ScriptedSelfCheck())
    try:
        with budget(max_calls=app.settings.max_llm_calls+app.settings.max_tool_calls*5+4,max_tokens=app.settings.max_tokens*2):
            return agent.run(task_id)
    finally: agent.close()
