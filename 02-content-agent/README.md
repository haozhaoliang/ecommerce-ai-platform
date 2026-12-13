# 02 Content Operations Agent / 电商运营 Agent

[Local setup](../docs/deployment/LOCAL_DEVELOPMENT.md) · [Delivery and lineage](../docs/public/ARCHITECTURE.md#cross-module-lineage--两条跨模块链路) · [Evidence](../docs/public/VERIFICATION.md)

## Use case and stack / 场景与技术栈

An operator turns a campaign direction into a selected topic, reviewed article and deliverable linked to a SKU. Vue 3, Vue Router and Vite provide the interactive workspace. FastAPI and Pydantic validate workflow requests. LangGraph checkpoints in PostgreSQL preserve thread state across human decisions.

运营从内容方向生成候选选题，人工选题及审稿后，向 05 交付绑定 SKU 的素材。Vue 3 承载操作界面，FastAPI 校验请求，LangGraph 通过 PostgreSQL 检查点保存中断状态。

```mermaid
flowchart LR
    I["Campaign direction"] --> T["Topic generation subgraph"]
    T --> H["Interrupt · operator selects topic"]
    H --> W["Write draft"]
    W --> R["Interrupt · operator reviews article"]
    R -->|"Reject with feedback"| W
    R -->|Approve| V["Extract visual prompts"]
    V --> P["Image node · configured or offline"]
    P --> D["Delivery node · SKU and service identity"]
    D --> E["Return workflow result and receipt when delivered"]
```

## Source and contracts / 源码与契约

| Entry | Responsibility |
| --- | --- |
| [workflow API](app/api/v1/workflow.py) | `POST /api/v1/workflow/start`, `GET /api/v1/workflow/state/{thread_id}`, `POST /api/v1/workflow/resume/{thread_id}` |
| [AgentState](app/graph/state.py), [graph](app/graph/workflow.py), [topic selection subgraph](app/graph/subgraphs/topic_selection.py) | `build_workflow_graph`, `human_review_node`, `interrupt()`, and `Command` routing |
| [Delivery node](app/graph/nodes/delivery.py) | `deliver_assets_node` sends content plus SKU, workflow ID and version through the shared generated-delivery API |
| [Text adapter](app/services/llm_service.py), [image adapter](app/services/image_service.py), [usage ledger](app/services/usage_ledger.py) | Independent provider selection and usage tracking |

Start accepts the campaign direction and optional `product_id`, `sku_id` and `delivery_version`. The delivery node returns `not_requested` without identifiers. To exercise delivery, start via the API with both exact IDs, then resume the same thread through the human gates. The returned `thread_id` identifies the persisted state. Resume with `select_topic`, `approve` or `reject` at the relevant interrupt. Draft rejection loops through writing with feedback. Thread ownership is checked. The delivery node uses a least-privilege service identity, with anonymous fallback disabled. Same key and payload replay the original delivery receipt. Image mode is independent of text mode.

## Run and verify / 启动与验收

From this directory, create a Python 3.11 virtual environment and install `pip install -r requirements.txt -c constraints.txt`. Configure `DATABASE_URL` (async ORM) and `POSTGRES_URI` (checkpoints) for a disposable local PostgreSQL database. Registration and login use the shared auth API. Set `SHARED_AUTH_BASE_URL` to your isolated shared backend’s `/api/auth` and `SSO_JWT_SECRET` to the same local signing secret as that backend. Also set a private `JWT_SECRET_KEY` for the 02 service. Run the backend on 8002 with `.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8002`. In `frontend`, run `npm ci` and `npm run dev` for port 3002. Set `CONTENT_AGENT_PROVIDER=offline` and `IMAGE_PROVIDER=offline` explicitly for the text and image demo. For delivery, configure the shared API and the `ASSET_CENTER_*` service identity described in [.env.example](.env.example) and the [permissions guide](../docs/security/RBAC_PERMISSION_MATRIX.md).

Earlier real text completed the human gates and delivered to 05 using offline artwork. The [offline topic-selection screenshot](../docs/screenshots/02-topic-review.png) shows the current UI at its first human interrupt. The public [02 usage regression](../tests/test_stage11_budget_ledger.py) checks the mode distinction. Real image generation and a fully cross-module one-command 02 demo have no current acceptance evidence.
