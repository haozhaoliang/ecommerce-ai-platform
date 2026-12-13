# 01 AI Customer Service / AI 智能客服

[Platform architecture](../../docs/public/ARCHITECTURE.md#01-agent-and-evidence--客服执行与证据) · [Setup](../../docs/deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../docs/public/VERIFICATION.md)

## Use case and flow / 场景与流程

A customer can ask about specifications, current price or stock. The workspace records a conversation and the run's tool and knowledge evidence. Reactive and deliberative execution paths share owner checks, bounded calls and structured final output. A user can inspect final citations separately from search candidates. Handoff or partial outcomes preserve useful evidence when an upstream tool or model fails.

客服按用户权限处理商品说明、当前售价和库存。执行图支持反应式及审慎路径，统一校验会话归属、预算和最终结构。证据面板区分检索候选与实际引用，失败时保留可核对证据并返回部分结果或转人工。

| Entry | Responsibility |
| --- | --- |
| [app/main.py](app/main.py), [enterprise/api.py](app/enterprise/api.py) | FastAPI entry point and owner-scoped workspace operations |
| [enterprise/agent.py](app/enterprise/agent.py) | LangGraph `Agent`, `direct_facts_inquiry`, `run`, business guards and checkpoint/resume |
| [enterprise/application.py](app/enterprise/application.py), [enterprise/commerce.py](app/enterprise/commerce.py) | Application service, authorized snapshot sync and `IntegratedCommerce` catalog client |
| [enterprise/rag.py](app/enterprise/rag.py) | `RAG.build` and `RAG.search` with FAISS, BM25Plus, reciprocal rank fusion and configurable reranking |
| [enterprise/tools.py](app/enterprise/tools.py), [enterprise/mcp_bridge.py](app/enterprise/mcp_bridge.py) | Tool definitions and 01's enterprise MCP integration |
| [enterprise/external_budget.py](app/enterprise/external_budget.py), [static/app.js](static/app.js) | External call accounting and browser evidence presentation |

## Contracts and failure boundaries / 契约与异常

- Input is a message on an authenticated session. Integrated mode reads shared `/api/catalog/skus/{identifier}`, inventory, effective price and `/api/commerce-flow/knowledge/snapshot`. Output includes answer, task outcome, tool evidence and validated knowledge ID/version citations.
- A complete authorized snapshot feeds the local versioned index. Role filters and SKU scope constrain recall. Hash embeddings and local scoring support repeatable offline testing. Optional remote adapters require local configuration.
- Simple price/stock questions stay on `product_facts`. A stale inventory observation fails its freshness check while a separately valid price survives. The 60-second business evidence window does not turn a stale source into a fresh one after a retry. Quotes are for purchase scenarios.
- Integrated shared accounts need an explicit 01 role mapping. An incoming model tool request does not grant new permissions.

## Run and verify / 启动与验收

Use the [isolated demo](../../README.md#quickstart), publish the synthetic knowledge in 04, ask for the exact SKU in 01 and inspect the final citation. To run 01 alone, install its locked Python dependencies and use its [.env.example](.env.example) to select standalone or integrated mode. Run `uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000` from this directory. Standalone synthetic sign-in requires explicit demo identity configuration.

The pre-release browser run verified offline extraction and ID/version citation. Earlier real chat cited a newly published synthetic source. See [the tests](tests/enterprise) and [verification scope](../../docs/public/VERIFICATION.md). Model quality across a broad sample and cloud RTC remain outside the published evidence.
