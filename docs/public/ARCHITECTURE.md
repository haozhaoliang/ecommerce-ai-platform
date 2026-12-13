# Runtime architecture and design decisions / 运行架构与设计决策

[English README](../../README.md) · [中文首页](../../README_CN.md) · [Data contracts](DATA_MODEL.md) · [Security](../security/RBAC_PERMISSION_MATRIX.md) · [Evidence](VERIFICATION.md)

## Layers / 分层

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

### Platform runtime and integration boundaries

The portal is a status and entry point, not the traffic proxy for every backend. 04–06 have separate UIs and one shared backend. Solid lines are implemented calls or local links; dotted links indicate optional mode, health, or configured integration. 08 is a static entry and offline CLI. 07 has separate example clients. The additional provider diagram details the independent network boundaries.

[Mermaid](diagrams/runtime-topology.mmd) · [SVG](diagrams/runtime-topology.svg) · [server.py](../../portal/server.py) · [app.js](../../portal/app.js) · [main.py](../../shared/ai-sale-suite/backend/app/main.py) · [application.py L38](../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [config.yaml](../../07-mcp-agent-platform/gateway/config.yaml) · [prepare_sft.py L73](../../08-model-finetuning/prepare_sft.py#L73)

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

### Provider configuration per runtime

Bindings differ by runtime. 02 configures text and artwork independently, 03 chooses ASR and analysis, and shared services only call remote adapters for the configured operation. 07’s LLM Gateway serves its own authorized clients. The isolated demo does not require real model keys.

[Mermaid](diagrams/provider-boundaries.mmd) · [SVG](diagrams/provider-boundaries.svg) · [providers.py](../../01-ai-customer-service/customer-service/app/enterprise/providers.py) · [llm_service.py](../../02-content-agent/app/services/llm_service.py) · [transcriber.py L350](../../03-live-clipping-agent/backend/app/services/transcriber.py#L350) · [quiz.py L118](../../shared/ai-sale-suite/backend/app/services/quiz.py#L118) · [server.py L75](../../07-mcp-agent-platform/shared/llm_gateway/server.py#L75) · [interview_demo.py](../../scripts/interview_demo.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  subgraph Runtime["Application-level adapters"]
    A["01 Agent"] --> C["Configured chat and independent retrieval adapters"]
    B["02 content"] --> D["Text mode + image mode"]
    W["03 worker"] --> ASR["Groq or native Bailian ASR<br/>configured analysis LLM"]
    S["Shared backend"] --> Q["Configured quiz / distillation / vision<br/>optional retrieval adapters"]
  end
  subgraph Gateway["Separate 07 path"]
    EX["07 example clients"] --> GW["Project-scoped HTTP Gateway"]
    GW --> L["MCP LLM Gateway<br/>chat and embedding endpoints"]
  end
  C & D & ASR & Q & L -. "explicit module configuration" .-> P["External providers"]:::llm
  OFF["Isolated demo: mock, local retrieval and prepared clips"]:::control
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

## 01 Agent and evidence / 客服执行与证据

[Actual Agent graph and citation checks](../projects/01-grounded-commerce-support/ARCHITECTURE.md#function-calling-and-real-graph-edges).

## Knowledge retrieval / 可信知识检索

[Hybrid retrieval and scope-first rewriting](../projects/01-grounded-commerce-support/ARCHITECTURE.md#hybrid-retrieval-and-grounded-answer).

## Cross-module lineage / 两条跨模块链路

### 02 → 05 → 04 → 01 · generated content

Generated receipt and assets enter pending review. Every referenced asset must be approved before creating a pending knowledge document. Publishing the reviewed text is separate.

[Mermaid](diagrams/content-to-support.mmd) · [SVG](diagrams/content-to-support.svg) · [delivery.py](../../02-content-agent/app/graph/nodes/delivery.py) · [asset_governance.py L36](../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L36) · [asset_governance.py L115](../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L115) · [commerce_flow.py L185](../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [application.py L38](../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38)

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

### 03 → 05 → 04 → 01 · browser-exported media

The clip bytes and their receipt remain assets. Customer-facing facts enter the knowledge snapshot only after a human supplies and approves usable text.

[Mermaid](diagrams/clip-to-support.mmd) · [SVG](diagrams/clip-to-support.svg) · [delivery.py L98](../../03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L257](../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [commerce_flow.py L49](../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L49) · [agent.py L485](../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L485)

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

### 04 → 06 · shared source and access rules

06 reads published knowledge through the shared data layer, without calling an independent 04 service or the 01 snapshot endpoint.

[Mermaid](diagrams/knowledge-to-assessment.mmd) · [SVG](diagrams/knowledge-to-assessment.svg) · [commerce_flow.py L185](../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [quiz.py L89](../../shared/ai-sale-suite/backend/app/routers/quiz.py#L89) · [quiz.py L42](../../shared/ai-sale-suite/backend/app/services/quiz.py#L42) · [quiz.py L227](../../shared/ai-sale-suite/backend/app/routers/quiz.py#L227) · [quiz.py L271](../../shared/ai-sale-suite/backend/app/routers/quiz.py#L271)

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

## Engineering decisions / 工程取舍

| Decision | Consequence |
| --- | --- |
| Share the catalog, identity and governance backend for 04–06 | Reuse migrations and permissions while keeping the three frontends independently runnable. Backend changes need cross-module regression coverage. |
| Retain independent 02 graph state and 03 task state | Workflow checkpoints, task lifecycle and asset publication can fail independently. Use a stable delivery receipt at the boundary. |
| Separate generated files from customer-facing text | 05 can verify bytes while 04 owns knowledge suitability, versioning and withdrawal. |
| Separate final citations from candidate hits | A reviewer can inspect what the answer actually cited. A candidate hit alone gives no guarantee that the model used it. |
| Bind inventory freshness at the business evidence boundary | A stale inventory source yields an unknown value while a current price can survive. Repeating a lookup or changing quote quantity cannot refresh the original source. |
| Use isolated synthetic data for first run | Reusable workflow evidence, permission checks and file checks without keys or inherited database state. Model quality needs separate validation. |

| 决策 | 对应取舍 |
| --- | --- |
| 04–06 共享业务后端 | 统一迁移和权限，保留独立前端，共享改动需要联合回归。 |
| 02 和 03 保留独立状态 | 检查点、任务处理、素材发布可独立失败，以稳定收据衔接。 |
| 文件与正文分离 | 05 验证文件，04 控制正文、版本与撤回。 |
| 最终引用与检索候选分离 | 读者能直接核对答案引用，候选命中不代表模型最终采用。 |
| 校验库存时效 | 库存过期时保留有效售价，同源重试和改用报价无法刷新库存数据。 |
| 首次演示使用隔离合成数据 | 可复验业务、权限和文件契约，模型效果单列验证。 |

## Roadmap / 路线图

Future work includes clean-machine installation and CI, representative retrieval and answer evaluation, long-media stress tests, persistent cross-instance quotas, independent security and recovery testing, and reproducible GPU evaluation. These are goals without completed evidence in this release.

后续计划为干净环境安装与 CI、具有代表性的检索及回答评测、长媒体压力测试、跨实例持久配额、安全与恢复演练，以及可复现的 GPU 评测。当前发布没有这些能力的完整验收证据。
