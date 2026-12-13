# E-Commerce AI Platform

[中文](README_CN.md) · [Quickstart](#quickstart) · [Architecture](docs/public/ARCHITECTURE.md) · [Verification](docs/public/VERIFICATION.md) · [Screenshots](docs/screenshots/README.md) · [v0.1.0 release notes](RELEASE_NOTES.md)

Eight applications turn e-commerce content and replay clips into reviewed, SKU-linked knowledge. Customer service can cite a specific published version and query current price and stock from the business API. Sales assessment drafts questions from approved knowledge and keeps review separate from delivery to candidates.

## Why this exists

In a typical e-commerce team, campaign drafts, live clips, product manuals and customer conversations live in different systems. Operators need to know which SKU and source an answer refers to, reviewers need a way to keep unapproved material out of customer-facing search, and a support agent needs live inventory even when its knowledge index is unchanged. This platform integrates those workflows around a shared catalog, service permissions and traceable publication.

| Engineering highlight | What to inspect |
| --- | --- |
| Governed content lineage | A delivery receipt links source task, SKU, checksum and asset. A reviewer turns approved material into published knowledge. The final answer links to an ID and version. |
| Business facts with freshness | Pricing and stock are verified separately. A stale inventory response can leave price usable while inventory remains unconfirmed. |
| Stateful human review | 02 can pause at selection and draft review and resume from PostgreSQL checkpoints. 04 and 06 enforce their own review gates on the server. |
| Isolated reproduction | A first-run launcher creates temporary identities and data stores and reuses a synthetic MP4. It exercises real HTTP contracts without external model calls. |

## Layered architecture and business flows

```mermaid
flowchart TB
    U["Operator, reviewer, sales user or customer"] --> P["Portal · entry links and status"]
    P --> A["01 customer workspace"]
    P --> B["02 Vue content and 03 React clipping"]
    P --> C["04 review, 05 assets and 06 assessment"]
    P --> D["07 management and 08 static tools page"]
    A --> AE["01 Agent, catalog adapter and local index"]
    B --> G["02 LangGraph and 03 task API"]
    C --> S["Shared FastAPI · catalog, RBAC, governance and quiz"]
    G -->|"Authenticated asset delivery"| S
    AE -->|"Catalog + trusted snapshot"| S
    G --> W["02 PostgreSQL checkpoints · 03 task store"]
    S --> DB["PostgreSQL + pgvector"]
    S --> OBJ["Local media or configured object storage"]
    D -->|"07 management health only"| M["07 project HTTP gateway"]
    G -.->|"Configured text or ASR adapters"| X["External providers"]
    AE -.->|"Configured chat, embedding or rerank"| X
```

The portal links independent UIs and shows HTTP or business readiness where available. 04, 05 and 06 share one business API. 01 consumes the shared catalog and authorized knowledge snapshot. 07 is a separate MCP/HTTP platform with its own example clients. 08 has a static page and local tools.

### 02 → 05 → 04 → 01

```mermaid
flowchart LR
    C["02 Approved draft, optional artwork and SKU"] -->|"Generated delivery"| A["05 Receipt and asset review"]
    A -->|"Submit approved delivery"| K["04 Review knowledge text"]
    K -->|"Publish version"| S["Trusted snapshot"]
    S --> O["01 Customer-service citation"]
```

### 03 → 05 → 04 → 01

```mermaid
flowchart LR
    C["03 Exported MP4 and exact SKU"] -->|"Clip bytes and receipt"| A["05 Media review and download"]
    A -->|"Submit approved delivery"| K["04 Add and approve customer-facing text"]
    K -->|"Publish version"| S["Trusted snapshot"]
    S --> O["01 Customer-service citation"]
```

[Architecture diagrams and decisions](docs/public/ARCHITECTURE.md) · [ER model and API contracts](docs/public/DATA_MODEL.md) · [Identity, service accounts and review boundaries](docs/security/RBAC_PERMISSION_MATRIX.md)

## Eight modules

| Module | Where to start and what to show |
| --- | --- |
| [01 AI Customer Service](01-ai-customer-service/customer-service/README.md) · 8000 | Ask an exact-SKU product question, open the versioned citation, then query price and stock. Source entries include the unified Agent graph, tool registry and local RAG. |
| [02 Content Operations Agent](02-content-agent/README.md) · 3002 | Generate candidate topics, select one, review or revise a draft and deliver to 05. The Vue UI exposes checkpointed LangGraph decisions. |
| [03 Live Clipping Agent](03-live-clipping-agent/README.md) · 3003 | Inspect transcript timestamps, export an MP4/ZIP from the source and deliver one clip by SKU. ASR, analysis, export and transfer have separate failure boundaries. |
| [04 Data Platform](04-data-platform/README_CN.md) · 3004 | Review incoming knowledge, add usable text and publish or withdraw a version. ETL, staging, distillation and student-related tools use the shared backend. |
| [05 Asset Center](05-ai-asset-center/README_CN.md) · 3005 | Read a receipt and download its file. Review media before sending it to 04. Storage and governance state are tracked separately. |
| [06 Sales Assessment](06-sales-assessment/README_CN.md) · 3006 | Draft one question from approved knowledge. Compare the reviewer preview and candidate view. AI grading and human review have distinct records. |
| [07 MCP and Agent Platform](07-mcp-agent-platform/README_CN.md) · 3007 | Check model, retrieval, memory and prompt service health. Protected tool calls use an independent project key and process-local accounting. |
| [08 Training and Fine-tuning](08-model-finetuning/README_CN.md) · 3008 | Inspect deterministic dataset splits and manifests, evaluate supplied predictions and read the LoRA reference pipeline. The status page does not train or serve a model. |

Port 3000 is the standard portal. The guided demo uses isolated loopback ports and starts five modules. See [all eight independent launch paths](docs/deployment/LOCAL_DEVELOPMENT.md#independent-module-setup--八模块独立启动).

## Stack and runtime mechanics

| Technology | Where and why |
| --- | --- |
| Python, FastAPI, Pydantic, SQLAlchemy | HTTP boundaries, schema validation and persistence. HTTPX handles service calls. |
| React, TypeScript, Vue 3, Vite | React for 03–06, Vue 3 for 02. 01 and the management/status pages include lightweight web interfaces. |
| LangGraph | 01's bounded model/tool loop and 02's checkpointed content workflow. Human interruptions resume against the same task or thread. |
| PostgreSQL, pgvector, SQLite | Shared business schema and optional vector retrieval, 02 flow checkpoints, and SQLite for 01 local state and the isolated 03 demo task store. |
| FAISS, BM25Plus, RRF and reranking | 01 filters eligible knowledge by role and product scope, fuses dense and lexical results, then optionally reranks. Final citations are validated separately from search candidates. |
| FFmpeg.wasm, native FFmpeg, SSE | Audio extraction and browser export, server-side media tools, and real-time task progress. |
| MCP and project HTTP gateway | 07 routes requests to model, retrieval, memory and prompt services on configured ports. 01 has its own tool bridge. |
| ASR, OpenAI-compatible chat and channel-specific adapters | Enable transcription, drafting, assessment, embeddings, reranking or vision when configured. Offline modes are explicit in the guided demo. |

SSO on the local portal uses a one-time code for participating UIs. Role and system access checks are enforced by API dependencies. The delivery services use scoped accounts. Idempotency keys and payload digests protect retries. Budget limits, usage ledgers, provenance, and selected audit events exist at different layers, with different durability. [Control details](docs/security/RBAC_PERMISSION_MATRIX.md)

## Quickstart

Install Python 3.11, uv, Node.js 22.12+ with npm, and PostgreSQL tools with pgvector. Follow the [dependency installation and isolated setup](docs/deployment/LOCAL_DEVELOPMENT.md#five-module-offline-quickstart--五模块离线快速启动). From the repository root:

```bash
bash scripts/interview_demo.sh --check
bash scripts/interview_demo.sh
```

Open the address printed in the terminal and sign in with the temporary credentials. Try **03 clip delivery → 05 asset approval → 04 publication → 01 citation → 06 question preview**. Use Ctrl+C to stop the launcher. The 03 fixture starts from a completed task, 01 returns a deterministic excerpt, and 06 uses a template. Real providers are independently configured and can incur costs. See the [provider and test setup](docs/deployment/LOCAL_DEVELOPMENT.md).

## What has been verified

- **Offline business path:** A clean source archive using already installed dependencies passed seven browser checks, covering navigation, delivery hashes, downloads, publication, 01 citations and 06 role separation.
- **Historical real calls on synthetic data:** A cited 01 answer, 02 text plus delivery with offline artwork, a 35.553-second 03 real-ASR and export path, and a 06 source-linked single-question draft. Embedding and rerank checks were at adapter level.
- **Targeted regression:** 19 selected 01 tests, four frontend TypeScript checks and three preparation-phase unit tests were recorded before this documentation update.

[Evidence by scope and reproduction commands](docs/public/VERIFICATION.md). The latest real ASR request was rejected with `Arrearage`. There is no public CI workflow, fully verified clean-machine installation, production-scale benchmark or completed GPU fine-tuning evidence.

![Customer service evidence panel with a published knowledge citation](docs/screenshots/offline-citation.png)

[Actual run gallery and screenshot scope](docs/screenshots/README.md)

## Source map, trade-offs and roadmap

- `01-*` through `08-*` hold module UIs, services and guides. `shared/ai-sale-suite/backend/` owns the common APIs, catalog, permissions and workflows.
- `infrastructure/postgres/migrations/` records shared schema evolution. `scripts/` includes standalone launchers, the isolated demo, smoke checks and bounded verification entry points. `tests/` covers cross-module contracts.
- Reviewed media and knowledge text are separate. Current inventory must be fresh even when an authorized, published document is unchanged. Combining them would hide failure and invalidate evidence. [Design decisions and roadmap](docs/public/ARCHITECTURE.md#engineering-decisions--工程取舍)

Planned work covers clean-machine setup and CI, representative evaluation, long-media stress tests, durable quotas, and production security, recovery and GPU validation.

## Licensing and provenance

The root [MIT license](LICENSE) applies to original contributions, Copyright © 2026 Zhaoliang Hao. Reused code is covered by its existing notices or the recorded authorization. [Source manifest and third-party boundaries](docs/SOURCE_MANIFEST.md)
