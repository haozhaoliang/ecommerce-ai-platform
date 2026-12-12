"""第三阶段小规模黄金集：真实 LLM 工具选择、业务工具执行、最终回答。"""
import json
import os
import time
import requests

LLM_BASE = os.getenv("TOKEN_PLAN_BASE_URL", "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1")
LLM_MODEL = os.getenv("TOKEN_PLAN_MODEL", "qwen3.8-flash")
KEY = "".join(os.getenv("DASHSCOPE_API_KEY", "").split())
if not KEY:
    raise SystemExit("DASHSCOPE_API_KEY 不可用")
BASE = "http://127.0.0.1:8004"
session = requests.Session()
session.trust_env = False

TOOLS = {
    "price_lookup": {"type": "function", "function": {"name": "price_lookup", "description": "查询 SKU 实时价格", "parameters": {"type": "object", "properties": {"sku_code": {"type": "string"}}, "required": ["sku_code"]}}},
    "inventory_lookup": {"type": "function", "function": {"name": "inventory_lookup", "description": "查询 SKU 实时库存", "parameters": {"type": "object", "properties": {"sku_code": {"type": "string"}}, "required": ["sku_code"]}}},
    "knowledge_search": {"type": "function", "function": {"name": "knowledge_search", "description": "检索已审核商品知识", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "sku_code": {"type": "string"}}, "required": ["query"]}}},
}

def llm(messages, tools):
    started = time.perf_counter()
    r = session.post(f"{LLM_BASE}/chat/completions", headers={"Authorization": f"Bearer {KEY}"}, json={"model": LLM_MODEL, "messages": messages, "tools": tools, "tool_choice": "required" if tools else "none", "temperature": 0}, timeout=60)
    r.raise_for_status()
    data = r.json()
    usage = data.get("usage") or {}
    return data["choices"][0]["message"], usage, round((time.perf_counter() - started) * 1000, 1)

def execute(name, args):
    if name == "price_lookup": path = f"/api/catalog/skus/{args['sku_code']}/effective-price"
    elif name == "inventory_lookup": path = f"/api/catalog/skus/{args['sku_code']}/availability"
    else:
        params = {"query": args["query"], **({"sku_code": args["sku_code"]} if args.get("sku_code") else {})}
        r = session.get(BASE + "/api/commerce-flow/knowledge/search", params=params, timeout=90)
        return {"http": r.status_code, "data": r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text}
    r = session.get(BASE + path, timeout=20)
    return {"http": r.status_code, "data": r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text}

def run_case(case):
    system = {"role": "system", "content": "你是电商客服。只能通过工具获取价格、库存和商品知识；工具返回后用中文简洁回答，不编造证据。"}
    user = {"role": "user", "content": case["query"]}
    first, u1, t1 = llm([system, user], [TOOLS[case["tool"]]])
    call = (first.get("tool_calls") or [None])[0]
    if not call:
        return {"id": case["id"], "ok": False, "reason": "模型未选择工具", "usage": u1}
    name = call["function"]["name"]
    args = json.loads(call["function"].get("arguments") or "{}")
    result = execute(name, args)
    follow = [system, user, first, {"role": "tool", "tool_call_id": call["id"], "name": name, "content": json.dumps(result, ensure_ascii=False)}]
    final, u2, t2 = llm(follow, [])
    total = {k: (u1.get(k, 0) + u2.get(k, 0)) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
    return {"id": case["id"], "tool_expected": case["tool"], "tool_actual": name, "args": args, "tool_http": result["http"], "answer": final.get("content", ""), "usage": total, "latency_ms": round(t1 + t2, 1), "ok": name == case["tool"] and result["http"] in case["http_ok"]}

cases = [
    {"id": "price-live-001", "query": "DEMO-COFFEE-LIGHT 现在多少钱？", "tool": "price_lookup", "http_ok": [200]},
    {"id": "inventory-zero-001", "query": "DEMO-TEA-LEMON 还有库存吗？", "tool": "inventory_lookup", "http_ok": [200]},
    {"id": "knowledge-001", "query": "DEMO-TEA-PEACH 怎么饮用？", "tool": "knowledge_search", "http_ok": [200]},
    {"id": "sku-isolation-001", "query": "只查询 DEMO-TEA-PEACH 的蜜桃味饮用说明。", "tool": "knowledge_search", "http_ok": [200]},
    {"id": "withdrawn-knowledge-001", "query": "DEMO-COFFEE-LIGHT 的旧冲泡说明是什么？", "tool": "knowledge_search", "http_ok": [200]},
    {"id": "handoff-unknown-001", "query": "请查询不存在的 SKU-UNKNOWN-999 价格。", "tool": "price_lookup", "http_ok": [404]},
]

out = []
for case in cases:
    try:
        out.append(run_case(case))
    except Exception as exc:
        out.append({"id": case["id"], "ok": False, "error": str(exc)[:300]})
print(json.dumps({"model": LLM_MODEL, "cases": out}, ensure_ascii=False, indent=2))
