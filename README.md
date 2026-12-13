# E-Commerce AI Platform

![E-Commerce AI Platform · Enterprise AI Operations](docs/design/assets/platform.svg)

[![Offline verification](https://github.com/haozhaoliang/ecommerce-ai-platform/actions/workflows/verification.yml/badge.svg)](https://github.com/haozhaoliang/ecommerce-ai-platform/actions/workflows/verification.yml)

[中文](README_CN.md) · [Quickstart](#quickstart) · [Architecture](docs/public/ARCHITECTURE.md) · [Verification](docs/public/VERIFICATION.md) · [Screenshots](docs/screenshots/README.md) · [Visual design](docs/design/DESIGN_SYSTEM.md) · [Releases](https://github.com/haozhaoliang/ecommerce-ai-platform/releases)

Eight applications turn e-commerce content and replay clips into reviewed, SKU-linked knowledge. Customer service can cite a specific published version and query current price and stock from the business API. Sales assessment drafts questions from approved knowledge and keeps review separate from delivery to candidates.

**Verified assets** · 8 project dossiers · 44 technical diagrams · 120 synthetic retrieval cases · 7 offline browser workflow checks. [Evidence](docs/evaluation/DELIVERY.md)

<!-- portfolio:home -->
[**Open the product portfolio**](https://haozhaoliang.github.io/ecommerce-ai-platform/en/)

![Eight-project system map](docs/portfolio/artwork/platform-en.svg)

<details>
<summary>Platform topology and cross-project handoffs</summary>

![Platform runtime and integration boundaries](docs/portfolio/artwork/platform-runtime-topology-en.svg)

![02 → 05 → 04 → 01 · content to citations](docs/portfolio/artwork/platform-content-to-support-en.svg)

![03 → 05 → 04 → 01 · video to citations](docs/portfolio/artwork/platform-clip-to-support-en.svg)

![04 → 06 · shared knowledge and exam access](docs/portfolio/artwork/platform-knowledge-to-assessment-en.svg)

![Model Providers and offline boundaries](docs/portfolio/artwork/platform-provider-boundaries-en.svg)

</details>

## Project links

- [01 Grounded Commerce Support](#01-grounded-commerce-support) · [README](docs/projects/01-grounded-commerce-support/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/01-grounded-commerce-support/)

- [02 Content Operations Agent](#02-content-operations-agent) · [README](docs/projects/02-content-operations-agent/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/02-content-operations-agent/)

- [03 Livestream Video Intelligence](#03-livestream-video-intelligence) · [README](docs/projects/03-livestream-clipping/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/03-livestream-clipping/)

- [04 Product Knowledge Governance](#04-product-knowledge-governance) · [README](docs/projects/04-knowledge-governance/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/04-knowledge-governance/)

- [05 Digital Asset Delivery](#05-digital-asset-delivery) · [README](docs/projects/05-sku-asset-delivery/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/05-sku-asset-delivery/)

- [06 AI Sales Assessment](#06-ai-sales-assessment) · [README](docs/projects/06-sales-assessment/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/06-sales-assessment/)

- [07 MCP Tool and Model Gateway](#07-mcp-tool-and-model-gateway) · [README](docs/projects/07-mcp-tool-gateway/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/07-mcp-tool-gateway/)

- [08 SFT Data and Offline Evaluation](#08-sft-data-and-offline-evaluation) · [README](docs/projects/08-sft-data-and-evaluation/README.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/en/08-sft-data-and-evaluation/)

## Technical flows

### 01 Grounded Commerce Support

Published knowledge and live inventory have different freshness rules. Direct price or stock questions use product_facts in Integrated mode.

![Support architecture](docs/portfolio/artwork/01-overview-en.svg)

#### What each technology does

| Technology | Role in project 01 |
| --- | --- |
| [FastAPI / SQLite](01-ai-customer-service/customer-service/app/enterprise/application.py) | Serve sessions and tasks and persist local checkpoints. Integrated reads commerce facts from the shared API. |
| [LangGraph / Function Calling](01-ai-customer-service/customer-service/app/enterprise/agent.py) | model selects an allowed tool and execute checks ownership, constraints and budgets before returning its result. |
| [SKU / Query Rewrite](01-ai-customer-service/customer-service/app/enterprise/rag.py) | Intersect the explicit SKU scope before optional rewrite. Keep the original query and skip rewriting on empty scope. |
| [FAISS / BM25Plus](01-ai-customer-service/customer-service/app/enterprise/rag.py) | For each query, retrieve dense semantic candidates with FAISS and then lexical candidates with BM25Plus. |
| [RRF / Rerank](docs/projects/01-grounded-commerce-support/diagrams/rrf-rerank.mmd) | Fuse ranked candidates with RRF, use configured scoring and deduplicate, then recheck the knowledge version. |
| [Context Budget / Citation Validation](01-ai-customer-service/customer-service/app/enterprise/agent.py) | Assemble evidence within the token budget and validate the selected, authorized citations before finishing. |
| [product_facts / observed_at](docs/projects/01-grounded-commerce-support/diagrams/trusted-evidence.mmd) | Read current price and location availability. If inventory observations are stale, keep valid price and report the stock gap. |

![Hybrid Agent · tool execution loop](docs/portfolio/artwork/01-agent-en.svg)

![Knowledge index · parent/child chunks](docs/portfolio/artwork/01-index-en.svg)

![Hybrid RAG · retrieval and citations](docs/portfolio/artwork/01-rag-en.svg)

![RRF and reranking · formula and results](docs/portfolio/artwork/01-fusion-en.svg)

![Live price and stock · product_facts](docs/portfolio/artwork/01-facts-en.svg)

[Source-traced figures](docs/projects/01-grounded-commerce-support/ARCHITECTURE.md)

### 02 Content Operations Agent

The selection and editorial gates are separate. Text and image Provider configurations are separate.

![Content Operations Agent](docs/portfolio/artwork/02-overview-en.svg)

#### What each technology does

| Technology | Role in project 02 |
| --- | --- |
| [Vue 3 / FastAPI](docs/projects/02-content-operations-agent/diagrams/system.mmd) | Send topic direction and human actions to FastAPI, then show state and SSE updates. |
| [LangGraph](docs/projects/02-content-operations-agent/diagrams/langgraph.mmd) | The main graph sequences work. A topic subgraph turns structured candidates into a selected topic. |
| [Interrupt / Command](docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | Pause separately at topic selection and draft review. Validate ownership, action and pending state before resume. |
| [PostgreSQL / AsyncPostgresSaver](docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | Persist checkpoints under an owner-prefixed thread_id and resume the same thread. |
| [Text / Image Provider](docs/projects/02-content-operations-agent/diagrams/system.mmd) | Text and image Providers are configured separately. Approved work proceeds to visuals and delivery. |
| [HTTP API / Service Identity](docs/projects/02-content-operations-agent/diagrams/asset-delivery.mmd) | Deliver approved output for the target SKU using the content service identity, then retain 05’s receipt. |

![LangGraph workflow and two review gates](docs/portfolio/artwork/02-workflow-en.svg)

![Checkpoint and Resume](docs/portfolio/artwork/02-checkpoint-en.svg)

[Source-traced figures](docs/projects/02-content-operations-agent/ARCHITECTURE.md)

### 03 Livestream Video Intelligence

Persisted task status is authoritative for terminal refresh. Other modules receive an uploaded asset receipt.

![Livestream Video Intelligence](docs/portfolio/artwork/03-overview-en.svg)

#### What each technology does

| Technology | Role in project 03 |
| --- | --- |
| [React / WORKERFS](docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | Mount the source video in the browser and prepare audio plus the start offset. |
| [FastAPI / SQLAlchemy](docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | Store uploaded audio, create a task, and persist worker progress and clip plans. |
| [ASR / 时间戳](docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | Transcribe chunks, merge segment offsets and align media timing when needed. |
| [LLM / 切片计划](docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | Generate proposals via configured chat or offline analysis, then validate them against transcript timing. |
| [SSE / EventSource](docs/projects/03-livestream-clipping/diagrams/sse-progress.mmd) | Read task progress once per second. Refresh task details at completion and poll after stream errors. |
| [FFmpeg.wasm / fflate](docs/projects/03-livestream-clipping/diagrams/export-delivery.mmd) | Export MP4 in the browser and download it or deliver the bytes with a SKU to 05. |

![Browser, worker and Provider boundaries](docs/portfolio/artwork/03-media-en.svg)

![Timestamp alignment and task completion](docs/portfolio/artwork/03-timing-en.svg)

[Source-traced figures](docs/projects/03-livestream-clipping/ARCHITECTURE.md)

### 04 Product Knowledge Governance

Asset metadata and approved knowledge body have separate publication paths.

![Product Knowledge Governance](docs/portfolio/artwork/04-overview-en.svg)

#### What each technology does

| Technology | Role in project 04 |
| --- | --- |
| [FastAPI / SQLAlchemy](docs/projects/04-knowledge-governance/diagrams/intake-and-review.mmd) | Separate intake, review, publication and withdrawal actions on the shared API. |
| [PostgreSQL](docs/projects/04-knowledge-governance/diagrams/knowledge-er.mmd) | Store product, SKU, submitted source, article and version with traceable relationships. |
| [RBAC / Human Review](docs/projects/04-knowledge-governance/diagrams/publication-state.mmd) | A reviewer approves usable customer text. Approval and publication are distinct. |
| [Trusted Snapshot / 01](docs/projects/04-knowledge-governance/diagrams/consumer-sync.mmd) | Authorized snapshots contain published verified usable knowledge. 01 rechecks the version before answering. |
| [Shared Data Layer / 06](docs/projects/04-knowledge-governance/diagrams/assessment-consumer.mmd) | 06 queries approved knowledge through the shared data layer and records quiz-level sources. |

![Knowledge lifecycle and version boundary](docs/portfolio/artwork/04-publication-en.svg)

![Two consumers of one knowledge source](docs/portfolio/artwork/04-consumers-en.svg)

[Source-traced figures](docs/projects/04-knowledge-governance/ARCHITECTURE.md)

### 05 Digital Asset Delivery

Asset approval and knowledge submission are separate actions. File writes and database persistence have a compensation boundary.

![Digital Asset Delivery](docs/portfolio/artwork/05-overview-en.svg)

#### What each technology does

| Technology | Role in project 05 |
| --- | --- |
| [FastAPI / Multipart](docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | Accept exported MP4 bytes with task, clip and SKU metadata. |
| [Service Identity / SKU](docs/projects/05-sku-asset-delivery/diagrams/producer-auth.mmd) | 02 and 03 use independent service identities. Intake verifies SKU and file. |
| [SHA-256](docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | Hash the business identity for idempotency and the file bytes independently. |
| [Object Storage / PostgreSQL](docs/projects/05-sku-asset-delivery/diagrams/delivery-er.mmd) | Use configured local or object storage. Persist material, asset, receipt and audit in a transaction. |
| [Rollback / Compensation](docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | Roll back, remove the new object and reread the winning receipt on unique-key contention. |
| [Human Review / 04](docs/projects/05-sku-asset-delivery/diagrams/asset-review.mmd) | An asset is reviewed before a separate submission to 04 for knowledge review. |

![Clip delivery and idempotency](docs/portfolio/artwork/05-intake-en.svg)

![Storage, transaction and compensation](docs/portfolio/artwork/05-compensation-en.svg)

[Source-traced figures](docs/projects/05-sku-asset-delivery/ARCHITECTURE.md)

### 06 AI Sales Assessment

Source references are quiz-level. Candidate access is enforced by the detail and start endpoints.

![AI Sales Assessment](docs/portfolio/artwork/06-overview-en.svg)

#### What each technology does

| Technology | Role in project 06 |
| --- | --- |
| [FastAPI / Shared PostgreSQL](docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | Use the shared knowledge layer for cited quiz drafts and persist quizzes and attempts. |
| [Structured JSON / Prompt](docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | Configured Provider output is parsed as JSON. Offline mode uses an explicit template. |
| [Source References](docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | Retain quiz-level source references for authorized reviewer preview. |
| [RBAC / Candidate Boundary](docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | Enforce separate detail and start checks. Filter candidate fields and block unapproved starts. |
| [LLM Grading / Human Review](docs/projects/06-sales-assessment/diagrams/grading-evidence.mmd) | AI grading is optional. Human review is independent and stores a separate result. |

![Knowledge-grounded generation and review](docs/portfolio/artwork/06-generation-en.svg)

![Reviewer and candidate access boundaries](docs/portfolio/artwork/06-roles-en.svg)

[Source-traced figures](docs/projects/06-sales-assessment/ARCHITECTURE.md)

### 07 MCP Tool and Model Gateway

HTTP and the catalog stdio adapter have separate call paths. The quota tracker counts in-process by project and day.

![MCP Tool and Model Gateway](docs/portfolio/artwork/07-overview-en.svg)

#### What each technology does

| Technology | Role in project 07 |
| --- | --- |
| [FastAPI / Gateway :8007](docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | Expose discovery, calls and public health. Authenticate protected requests first. |
| [X-API-Key / QuotaTracker](docs/projects/07-mcp-tool-gateway/diagrams/auth-and-quota.mmd) | Bind project identity and track daily process-local usage when Chat reports it. |
| [FastMCP / Streamable HTTP](docs/projects/07-mcp-tool-gateway/diagrams/http-tool-sequence.mmd) | Open per-operation sessions to configured downstream MCP servers. |
| [LLM Gateway / Prompt Hub](docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | 9001 uses separately configured Chat and Embedding. 9004 reads JSON prompt templates. |
| [Chroma / SQLite](docs/projects/07-mcp-tool-gateway/diagrams/service-data-paths.mmd) | 9002 uses per-project Chroma collections. 9003 keys SQLite memory by project and session. |
| [FastMCP / stdio](docs/projects/07-mcp-tool-gateway/diagrams/stdio-catalog.mmd) | The independent read-only catalog adapter runs as a subprocess and can use the shared catalog API. |

![HTTP gateway and four MCP services](docs/portfolio/artwork/07-topology-en.svg)

![Project identity, isolation and quota](docs/portfolio/artwork/07-authorization-en.svg)

[Source-traced figures](docs/projects/07-mcp-tool-gateway/ARCHITECTURE.md)

### 08 SFT Data and Offline Evaluation

A session hash assigns groups deterministically. Export verification and prediction scoring are separate commands.

![SFT Data and Offline Evaluation](docs/portfolio/artwork/08-overview-en.svg)

#### What each technology does

| Technology | Role in project 08 |
| --- | --- |
| [Python / SQLAlchemy](docs/projects/08-sft-data-and-evaluation/diagrams/dataset-architecture.mmd) | Read authorized records with an explicit session prefix and a human approval gate. |
| [Regex / SHA-256](docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | Apply rule-based PII redaction, then deduplicate canonical messages by hash. |
| [Session Hash / Grouped Split](docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | Use a session ID or record ID for deterministic grouped splits. |
| [JSONL / Manifest](docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | Write three JSONL splits with file hashes, counts, group information and version. |
| [Leakage Check](docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | Check exact duplicates and session overlaps across splits; semantic leakage requires separate analysis. |
| [EM / 字符 F1](docs/projects/08-sft-data-and-evaluation/diagrams/prediction-metrics.mmd) | Normalize whitespace and measure exact match plus character multiset overlap on existing predictions. |

![SFT data preparation and grouped splitting](docs/portfolio/artwork/08-split-en.svg)

![Dataset integrity and offline scoring](docs/portfolio/artwork/08-evaluation-en.svg)

[Source-traced figures](docs/projects/08-sft-data-and-evaluation/ARCHITECTURE.md)
<!-- /portfolio -->

## Why this exists

In a typical e-commerce team, campaign drafts, live clips, product manuals and customer conversations live in different systems. Operators need to know which SKU and source an answer refers to, reviewers need a way to keep unapproved material out of customer-facing search, and a support agent needs live inventory even when its knowledge index is unchanged. This platform integrates those workflows around a shared catalog, service permissions and traceable publication.

| Engineering highlight | What to inspect |
| --- | --- |
| Governed content lineage | A delivery receipt links source task, SKU, checksum and asset. A reviewer turns approved material into published knowledge. The final answer links to an ID and version. |
| Business facts with freshness | Pricing and stock are verified separately. A stale inventory response can leave price usable while inventory remains unconfirmed. |
| Stateful human review | 02 can pause at selection and draft review and resume from PostgreSQL checkpoints. 04 and 06 enforce their own review gates on the server. |
| Isolated reproduction | A first-run launcher creates temporary identities and data stores and reuses a synthetic MP4. It exercises real HTTP contracts without external model calls. |

## Eight projects

<p>
<a href="docs/projects/01-grounded-commerce-support/README.md"><img src="docs/design/assets/card-01.svg" alt="01 可信商品客服 Agent / Grounded Commerce Support" width="400"></a>
<a href="docs/projects/02-content-operations-agent/README.md"><img src="docs/design/assets/card-02.svg" alt="02 人机协同内容运营 / Content Operations Agent" width="400"></a>
<a href="docs/projects/03-livestream-clipping/README.md"><img src="docs/design/assets/card-03.svg" alt="03 直播视频分析与切片 / Livestream Video Intelligence" width="400"></a>
<a href="docs/projects/04-knowledge-governance/README.md"><img src="docs/design/assets/card-04.svg" alt="04 商品知识治理 / Product Knowledge Governance" width="400"></a>
<a href="docs/projects/05-sku-asset-delivery/README.md"><img src="docs/design/assets/card-05.svg" alt="05 数字素材管理与交付 / Digital Asset Delivery" width="400"></a>
<a href="docs/projects/06-sales-assessment/README.md"><img src="docs/design/assets/card-06.svg" alt="06 AI 销售培训与考核 / AI Sales Assessment" width="400"></a>
<a href="docs/projects/07-mcp-tool-gateway/README.md"><img src="docs/design/assets/card-07.svg" alt="07 MCP 工具与模型网关 / MCP Tool and Model Gateway" width="400"></a>
<a href="docs/projects/08-sft-data-and-evaluation/README.md"><img src="docs/design/assets/card-08.svg" alt="08 SFT 数据与离线评估 / SFT Data and Offline Evaluation" width="400"></a>
</p>

<details>
<summary>Text index and stack / 文本索引与技术栈</summary>

| ID | 中文项目 | English project | Core stack |
| --- | --- | --- | --- |
| 01 | [企业级可信智能客服系统](docs/projects/01-grounded-commerce-support/README_CN.md) | [Grounded Commerce Support Agent](docs/projects/01-grounded-commerce-support/README.md) | FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking |
| 02 | [人机协同式电商内容运营 Agent](docs/projects/02-content-operations-agent/README_CN.md) | [Human-in-the-Loop Content Operations Agent](docs/projects/02-content-operations-agent/README.md) | Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX |
| 03 | [AI 直播视频分析与智能切片工作台](docs/projects/03-livestream-clipping/README_CN.md) | [AI-Powered Livestream Video Intelligence](docs/projects/03-livestream-clipping/README.md) | React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE |
| 04 | [企业商品知识治理与发布平台](docs/projects/04-knowledge-governance/README_CN.md) | [Product Knowledge Governance Platform](docs/projects/04-knowledge-governance/README.md) | React, FastAPI, SQLAlchemy, PostgreSQL, pgvector |
| 05 | [企业数字素材管理与交付系统](docs/projects/05-sku-asset-delivery/README_CN.md) | [Digital Asset Management and Delivery](docs/projects/05-sku-asset-delivery/README.md) | React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage |
| 06 | [AI 销售培训与智能考核系统](docs/projects/06-sales-assessment/README_CN.md) | [AI Sales Training and Assessment](docs/projects/06-sales-assessment/README.md) | React, FastAPI, PostgreSQL, Pydantic, optional chat assessment |
| 07 | [企业 MCP 工具与模型服务网关](docs/projects/07-mcp-tool-gateway/README_CN.md) | [Enterprise MCP Tool and Model Gateway](docs/projects/07-mcp-tool-gateway/README.md) | FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite |
| 08 | [大模型 SFT 数据工程与离线评估系统](docs/projects/08-sft-data-and-evaluation/README_CN.md) | [LLM SFT Data Engineering and Offline Evaluation](docs/projects/08-sft-data-and-evaluation/README.md) | Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1 |

</details>

The standalone portal runs on 3000. 04–06 share an API. The guided demo covers five modules. [Independent setup](docs/deployment/LOCAL_DEVELOPMENT.md) · [AI capabilities](docs/architecture/AI_CAPABILITY_MATRIX.md) · [Interview assets](docs/portfolio/PROJECT_INDEX.md)

## Product walkthrough

The local portal shows each module’s availability. The second image shows a synthetic, offline 01 citation.

<table>
<tbody>
  <tr>
    <td width="50%"><img src="docs/screenshots/portal-module-status.png" alt="Local portal showing module status" width="560"></td>
    <td width="50%"><img src="docs/screenshots/offline-citation.png" alt="Offline customer workspace showing the cited synthetic article" width="560"></td>
  </tr>
</tbody>
</table>

[Full run gallery and scope](docs/screenshots/README.md)

## Layered architecture and business flows

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order.

### Platform runtime and integration boundaries

The portal is a status and entry point, not the traffic proxy for every backend. 04–06 have separate UIs and one shared backend. Solid lines are implemented calls or local links; dotted links indicate optional mode, health, or configured integration. 08 is a static entry and offline CLI. 07 has separate example clients. The additional provider diagram details the independent network boundaries.

[Mermaid](docs/public/diagrams/runtime-topology.mmd) · [SVG](docs/public/diagrams/runtime-topology.svg) · [server.py](portal/server.py) · [app.js](portal/app.js) · [main.py](shared/ai-sale-suite/backend/app/main.py) · [application.py L38](01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [config.yaml](07-mcp-agent-platform/gateway/config.yaml) · [prepare_sft.py L73](08-model-finetuning/prepare_sft.py#L73)

![Platform runtime and integration boundaries](docs/public/diagrams/runtime-topology.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  PORT["Portal :3000 · navigation, status<br/>local SSO via shared identity"]:::control
  PORT --> UI["01 Customer workspace"]
  PORT --> FLOW["02 Vue content · 03 React clipping"]
  PORT --> OPS["04 Knowledge · 05 Assets<br/>06 Assessment"]
  PORT --> TOOLS["07 management and 08 static status"]
  UI --> AG["01 Agent + local FAISS/BM25Plus<br/>configured chat / embed / rerank"]
  FLOW --> WORK["02 LangGraph API · PostgreSQL checkpoints<br/>03 Task API · ASR + plan store"]
  AG -->|"catalog + authorized snapshot"| SH["Shared API :8004<br/>identity, catalog, assets, knowledge, quiz"]:::control
  WORK -->|"separate 02/03 service identities"| SH
  OPS --> SH
  SH --> PG[("PostgreSQL + pgvector")]:::data
  SH --> OBJ["Local files or configured TOS"]:::data
  TOOLS -. "07 health only" .-> GW["07 HTTP Gateway :8007<br/>9001 LLM · 9002 RAG<br/>9003 Memory · 9004 Prompt"]
  CLI["08 offline export + evaluation CLI"] -. "authorized export reads" .-> PG
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### 02 → 05 → 04 → 01 · generated content

Generated receipt and assets enter pending review. Every referenced asset must be approved before creating a pending knowledge document. Publishing the reviewed text is separate.

[Mermaid](docs/public/diagrams/content-to-support.mmd) · [SVG](docs/public/diagrams/content-to-support.svg) · [delivery.py](02-content-agent/app/graph/nodes/delivery.py) · [asset_governance.py L36](shared/ai-sale-suite/backend/app/routers/asset_governance.py#L36) · [asset_governance.py L115](shared/ai-sale-suite/backend/app/routers/asset_governance.py#L115) · [commerce_flow.py L185](shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [application.py L38](01-ai-customer-service/customer-service/app/enterprise/application.py#L38)

![02 → 05 → 04 → 01 · generated content](docs/public/diagrams/content-to-support.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
sequenceDiagram
  actor O as 02 Operator
  participant W as LangGraph workflow
  participant A as Shared 05 asset API
  actor R as Reviewer
  participant K as 04 shared knowledge API
  participant C as 01 Integrated runtime
  O->>W: Select topic and approve draft
  W->>A: Scoped login then POST /api/asset-governance/generated
  Note over W,A: task ID, Product, SKU, version, text and image refs
  A-->>W: Pending asset receipt
  R->>A: Review each referenced asset
  R->>A: POST /generated/{id}/submit-knowledge
  A->>K: Shared database creates KnowledgeDocument pending
  R->>K: Review text then publish version
  C->>K: Authorized GET /api/commerce-flow/knowledge/snapshot
  K-->>C: Complete verified documents with ID/version
  C->>C: Index eligible knowledge and validate selected citations
```

</details>

### 03 → 05 → 04 → 01 · browser-exported media

The clip bytes and their receipt remain assets. Customer-facing facts enter the knowledge snapshot only after a human supplies and approves usable text.

[Mermaid](docs/public/diagrams/clip-to-support.mmd) · [SVG](docs/public/diagrams/clip-to-support.svg) · [delivery.py L98](03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L257](shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [commerce_flow.py L49](shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L49) · [agent.py L485](01-ai-customer-service/customer-service/app/enterprise/agent.py#L485)

![03 → 05 → 04 → 01 · browser-exported media](docs/public/diagrams/clip-to-support.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
sequenceDiagram
  participant B as 03 browser
  participant P as 03 delivery proxy
  participant A as 05 shared receiver
  actor R as Asset and knowledge reviewer
  participant K as 04 knowledge API
  participant C as 01 consumer
  B->>B: Use plan and original video to export MP4
  B->>P: POST /api/delivery/clips
  P->>P: Match SKU and completed task clip
  P->>A: Scoped login then forward multipart bytes
  A-->>P: Receipt, digest and pending asset
  R->>A: Download, approve and submit knowledge
  A->>K: Shared database creates pending reference
  R->>K: Add usable text, approve, then publish
  C->>K: Fetch verified published snapshot
  K-->>C: Text and source lineage, ID/version
  C->>C: Validate citation against active version at Finish
```

</details>

### 04 → 06 · shared source and access rules

06 reads published knowledge through the shared data layer, without calling an independent 04 service or the 01 snapshot endpoint.

[Mermaid](docs/public/diagrams/knowledge-to-assessment.mmd) · [SVG](docs/public/diagrams/knowledge-to-assessment.svg) · [commerce_flow.py L185](shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [quiz.py L89](shared/ai-sale-suite/backend/app/routers/quiz.py#L89) · [quiz.py L42](shared/ai-sale-suite/backend/app/services/quiz.py#L42) · [quiz.py L227](shared/ai-sale-suite/backend/app/routers/quiz.py#L227) · [quiz.py L271](shared/ai-sale-suite/backend/app/routers/quiz.py#L271)

![04 → 06 · shared source and access rules](docs/public/diagrams/knowledge-to-assessment.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
sequenceDiagram
  actor R as 04 knowledge reviewer
  participant S as Shared API and PostgreSQL
  actor T as 06 trainer or reviewer
  actor C as Candidate
  R->>S: POST review then publish
  S->>S: Persist verified KnowledgeArticle
  T->>S: POST /api/quiz/generate with product and count
  S->>S: Select published verified article rows
  alt Knowledge available
    S-->>T: pending_review quiz with quiz-level source_refs
    T->>S: Inspect protected preview, then approve
    C->>S: POST quiz start
    S-->>C: Owned attempt and questions without answers
  else No eligible knowledge
    S-->>T: 422, no draft
  end
```

</details>

[Figure review](docs/public/DIAGRAM_REVIEW.md) · [Data model](docs/public/DATA_MODEL.md) · [Service identities](docs/security/RBAC_PERMISSION_MATRIX.md)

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

[Evidence by scope and reproduction commands](docs/public/VERIFICATION.md). The latest real ASR request was rejected with `Arrearage`. The current [release checks](docs/evaluation/DELIVERY.md) include fresh dependency installation on the tested macOS host, scoped offline browser coverage, and CI links. Production benchmarks and completed GPU fine-tuning remain unverified.

[Actual run gallery and screenshot scope](docs/screenshots/README.md)

## Source map, trade-offs and roadmap

- `01-*` through `08-*` hold module UIs, services and guides. `shared/ai-sale-suite/backend/` owns the common APIs, catalog, permissions and workflows.
- `infrastructure/postgres/migrations/` records shared schema evolution. `scripts/` includes standalone launchers, the isolated demo, smoke checks and bounded verification entry points. `tests/` covers cross-module contracts.
- Reviewed media and knowledge text are separate. Current inventory must be fresh even when an authorized, published document is unchanged. Combining them would hide failure and invalidate evidence. [Design decisions and roadmap](docs/public/ARCHITECTURE.md#engineering-decisions--工程取舍)

Planned work covers clean-machine setup and CI, representative evaluation, long-media stress tests, durable quotas, and production security, recovery and GPU validation.

## Licensing and provenance

The root [MIT license](LICENSE) applies to original contributions, Copyright © 2026 Zhaoliang Hao. Reused code is covered by its existing notices or the recorded authorization. [Source manifest and third-party boundaries](docs/SOURCE_MANIFEST.md)

<!-- portfolio:gallery -->
## Runtime gallery

[02 · Offline text provider · topic selection gate](docs/screenshots/02-topic-review.png)

[03 · Historical synthetic media · delivery receipt and SKU](docs/screenshots/clip-delivery.png)

[05 · Historical synthetic clip · pending review and checksum](docs/screenshots/05-clip-asset-review.png)

[04 · Historical synthetic records · review and publication states](docs/screenshots/04-knowledge-publication.png)

[01 · Offline browser · published synthetic citation](docs/screenshots/offline-citation.png)

[06 · Offline synthetic quiz · draft pending review](docs/screenshots/06-assessment-draft.png)

[07 · Runtime health capture · four MCP services](docs/screenshots/07-mcp-health.png)

[08 · Offline status screen · pipeline entry](docs/screenshots/08-training-status.png)

![Local portal status](docs/screenshots/portal-module-status.png)
<!-- /portfolio -->
