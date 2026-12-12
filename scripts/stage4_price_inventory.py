"""第四阶段遗留补测：价格与库存各完成一次工具循环。"""
import json, os, time, requests

key = "".join(os.getenv("DASHSCOPE_API_KEY", "").split())
if not key: raise SystemExit("DASHSCOPE_API_KEY 不可用")
base = os.getenv("TOKEN_PLAN_BASE_URL", "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1")
client = requests.Session(); client.trust_env = False
tools = {
 "price_lookup": {"type":"function","function":{"name":"price_lookup","description":"查询实时价格","parameters":{"type":"object","properties":{"sku_code":{"type":"string"}},"required":["sku_code"]}}},
 "inventory_lookup": {"type":"function","function":{"name":"inventory_lookup","description":"查询实时库存","parameters":{"type":"object","properties":{"sku_code":{"type":"string"}},"required":["sku_code"]}}},
}
cases=[("price","DEMO-COFFEE-LIGHT 现在多少钱？","price_lookup", "/api/catalog/skus/DEMO-COFFEE-LIGHT/effective-price"),("inventory","DEMO-TEA-LEMON 还有库存吗？","inventory_lookup", "/api/catalog/skus/DEMO-TEA-LEMON/availability")]
out=[]
for ident, question, tool, path in cases:
    messages=[{"role":"system","content":"你是电商客服，必须使用工具查询实时数据，工具返回后用中文回答。"},{"role":"user","content":question}]
    t=time.perf_counter(); r=client.post(base+"/chat/completions",headers={"Authorization":f"Bearer {key}"},json={"model":"qwen3.8-flash","messages":messages,"tools":[tools[tool]],"tool_choice":"required","temperature":0},timeout=60); r.raise_for_status(); first=r.json();
    call=first["choices"][0]["message"]["tool_calls"][0]; args=json.loads(call["function"]["arguments"]); api=client.get("http://127.0.0.1:8004"+path,timeout=20); result={"http":api.status_code,"data":api.json()};
    messages += [first["choices"][0]["message"],{"role":"tool","tool_call_id":call["id"],"name":tool,"content":json.dumps(result,ensure_ascii=False)}]
    r=client.post(base+"/chat/completions",headers={"Authorization":f"Bearer {key}"},json={"model":"qwen3.8-flash","messages":messages,"temperature":0},timeout=60); r.raise_for_status(); final=r.json(); usage1=first.get("usage",{}); usage2=final.get("usage",{}); out.append({"id":ident,"tool":call["function"]["name"],"args":args,"http":api.status_code,"answer":final["choices"][0]["message"].get("content",""),"total_tokens":usage1.get("total_tokens",0)+usage2.get("total_tokens",0),"latency_ms":round((time.perf_counter()-t)*1000,1)})
print(json.dumps(out,ensure_ascii=False,indent=2))
