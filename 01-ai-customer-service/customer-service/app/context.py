"""单轮请求的轻量上下文组装，避免重复系统消息并按字符预算裁剪旧历史。"""
from __future__ import annotations

from typing import Any


def build_context(
    *, system: str | None, history: list[dict[str, Any]] | None,
    user_message: str, max_chars: int,
) -> list[dict[str, Any]]:
    """保留当前问题和最近完整消息；不会把历史工具结果视为本轮实时证据。"""

    messages: list[dict[str, Any]] = []
    if system:
        messages.append({"role": "system", "content": system})
    cleaned: list[dict[str, Any]] = []
    for item in history or []:
        if item.get("role") == "system":
            continue
        if item.get("role") not in {"user", "assistant", "tool"}:
            continue
        if cleaned and item == cleaned[-1]:
            continue
        cleaned.append(dict(item))

    groups: list[list[dict[str, Any]]] = []
    index = 0
    while index < len(cleaned):
        item = cleaned[index]
        group = [item]
        if item.get("role") == "assistant" and item.get("tool_calls"):
            index += 1
            while index < len(cleaned) and cleaned[index].get("role") == "tool":
                group.append(cleaned[index])
                index += 1
            groups.append(group)
            continue
        groups.append(group)
        index += 1

    current = {"role": "user", "content": user_message}
    remaining = max(0, max_chars - len(system or "") - len(user_message))
    selected: list[list[dict[str, Any]]] = []
    for group in reversed(groups):
        size = sum(len(str(item.get("content", item.get("result", "")))) for item in group)
        if selected and size > remaining:
            break
        if size > remaining:
            continue
        selected.append(group)
        remaining -= size
    for group in reversed(selected):
        messages.extend(group)
    messages.append(current)
    return messages


def project_tool_result(name: str | None, data: dict[str, Any]) -> dict[str, Any] | None:
    """Round6降耗：消息内成功工具结果只保留业务字段，去掉description/category/source等冗余散文。

    完整Evidence仍由Agent状态单独保存供校验与Trace，此处仅缩小每轮重发的上下文；
    未知工具返回None保持原样（knowledge等需要正文回答的工具不做投影）。
    """
    if name == "product_facts":
        return {k: data[k] for k in ("sku", "product_id", "name", "amount", "available", "inventory_error", "currency", "attributes", "observed_at") if k in data}
    if name in {"purchase_quote", "purchase_plan"}:
        body = {k: data[k] for k in ("total", "remaining", "budget", "within_budget", "in_stock", "feasible", "currency") if k in data}
        body["lines"] = [{k: l[k] for k in ("sku", "name", "quantity", "amount", "unit_price", "subtotal", "available", "in_stock", "attributes", "observed_at") if k in l} for l in (data.get("lines") or []) if isinstance(l, dict)]
        return body
    if name == "calculator":
        return {k: data[k] for k in ("operation", "operands", "result") if k in data}
    if name == "product_search":
        return {"items": [{k: it[k] for k in ("sku", "product_id", "name", "attributes") if k in it} for it in (data.get("items") or [])[:5] if isinstance(it, dict)]}
    return None


def bounded_tool_view(messages: list[dict[str, Any]], max_chars: int = 16000) -> list[dict[str, Any]]:
    """有界工具上下文：超预算时从最旧的成功工具结果开始压缩，保留Evidence ID。

    只压缩含data且非error的历史工具结果；保护最后一组assistant+tool不被破坏，
    system/user消息与工具调用配对保持完整。完整Evidence仍由Agent状态单独保存，
    此处仅限制送入模型的上下文规模，避免长任务上下文无限增长。
    """
    items = [dict(m) for m in messages]
    # Round6：先按工具名做字段级投影（call_id→name映射），错误反馈与未知工具保持原样。
    names = {c.get("id"): c.get("name") for m in items for c in (m.get("tool_calls") or [])}
    for i, m in enumerate(items):
        if m.get("role") != "tool":
            continue
        result = m.get("result") or {}
        if result.get("error") or not isinstance(result.get("data"), dict):
            continue
        projected = project_tool_result(names.get(m.get("tool_call_id")), result["data"])
        if projected is not None:
            items[i] = {**m, "result": {"evidence_id": result.get("evidence_id"), "data": projected}}

    def size(ms: list[dict[str, Any]]) -> int:
        return sum(len(str(m.get("content", ""))) + len(str(m.get("result", ""))) for m in ms)

    if size(items) <= max_chars:
        return items
    last_tool = max((i for i, m in enumerate(items) if m.get("role") == "tool"), default=-1)
    protect_from = last_tool
    while protect_from > 0 and items[protect_from - 1].get("role") == "tool":
        protect_from -= 1
    for i, m in enumerate(items):
        if size(items) <= max_chars:
            break
        if m.get("role") != "tool" or i >= protect_from:
            continue
        result = m.get("result") or {}
        if result.get("error") or result.get("omitted") or not isinstance(result.get("data"), dict):
            continue
        items[i] = {**m, "result": {"evidence_id": result.get("evidence_id"), "omitted": "bounded_context"}}
    return items


def bounded_evidence_view(entries: list[dict[str, Any]], max_chars: int = 4000) -> list[dict[str, Any]]:
    """跨任务继承证据的有界结构化视图：只投影业务字段，超预算从最旧条目裁剪。

    保留原始id/tool/observed_at/source_task供模型引用与追溯；不注入历史聊天文本，
    知识检索只保留引用标识，避免长文档挤占上下文。完整数据仍由Agent状态保存。
    """
    import json

    def project(e: dict[str, Any]) -> dict[str, Any]:
        data = e.get("data") or {}
        tool = e.get("tool")
        if tool == "product_facts":
            body = {k: data.get(k) for k in ("sku", "product_id", "amount", "available", "inventory_error", "currency", "attributes", "observed_at") if k in data}
        elif tool in {"purchase_quote", "purchase_plan"}:
            body = {k: data.get(k) for k in ("total", "within_budget", "in_stock", "feasible") if k in data}
            body["lines"] = [{k: l.get(k) for k in ("sku", "quantity", "amount", "unit_price", "subtotal", "available", "in_stock", "attributes") if k in l} for l in (data.get("lines") or []) if isinstance(l, dict)]
        elif tool == "calculator":
            body = {k: data.get(k) for k in ("operation", "operands", "result") if k in data}
        elif tool == "product_search":
            body = {"items": [{k: it.get(k) for k in ("sku", "product_id", "name", "attributes") if k in it} for it in (data.get("items") or [])[:5] if isinstance(it, dict)]}
        elif tool == "knowledge_search":
            body = {"citations": [it.get("citation") for it in (data.get("items") or []) if isinstance(it, dict)]}
        elif tool in {"list_read", "list_save"}:
            items = data.get("items") or []
            body = {"items": [{k: it.get(k) for k in ("sku", "quantity") if k in it} for it in items if isinstance(it, dict)]} if isinstance(items, list) else {}
        else:
            body = {}
        return {"id": e.get("id"), "tool": tool, "observed_at": e.get("observed_at"), "source_task": e.get("source_task"), "data": body}

    view = [project(e) for e in entries or []]
    while view and len(json.dumps(view, ensure_ascii=False)) > max_chars:
        view.pop()
    return view
