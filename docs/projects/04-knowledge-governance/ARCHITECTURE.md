# Architecture and technical deep dive / 企业商品知识治理与发布平台

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

商品说明和来源可能混杂。必须审核经核对的正文，发布、撤回均应及时影响客服和考核消费。 Teams need a traceable transition from a source asset to reviewed customer-facing knowledge and a revocable version.

## Runtime and contracts

React, FastAPI, SQLAlchemy, PostgreSQL, pgvector. UI :3004; shared :8004; PostgreSQL/pgvector; reviewed identity and migrations.. documents/review、publish、withdraw；GET /api/commerce-flow/knowledge/snapshot 返回 complete 与 documents。

[`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) · [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### Shared product and knowledge entities

Solid relationships denote modeled foreign keys. asset_ids is JSON and published_knowledge_id is a tracked reference, not a declared foreign key. Files stay in storage; KnowledgeDocument stores reviewed text.

实线表示 ORM 外键关系。asset_ids 是 JSON 标识集合，published_knowledge_id 是关联引用而非声明的外键。素材文件由存储服务管理，KnowledgeDocument 保存治理正文。

[Mermaid](diagrams/knowledge-er.mmd) · [SVG](diagrams/knowledge-er.svg) · [catalog.py](../../../shared/ai-sale-suite/backend/app/models/catalog.py) · [commerce_flow.py L23](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L23) · [chat.py L288](../../../shared/ai-sale-suite/backend/app/models/chat.py#L288)

```mermaid
---
config:
  themeCSS: ".edgeLabel text{fill:#162636!important}.edgeLabel rect{fill:#EDF4F8!important;opacity:1}"
---
erDiagram
  PRODUCT ||--o{ SKU : has
  PRODUCT ||--o{ KNOWLEDGE_DOCUMENT : owns
  SKU |o--o{ KNOWLEDGE_DOCUMENT : optional_scope
  SKU ||--o{ MEDIA_ASSET : labels
  SKU ||--o{ GENERATED_DELIVERY : receives
  KNOWLEDGE_DOCUMENT |o--o{ GENERATED_DELIVERY : linked_document_fk
  GENERATED_DELIVERY }o..o{ MEDIA_ASSET : asset_ids_json
  KNOWLEDGE_DOCUMENT |o..o| KNOWLEDGE_ARTICLE : published_id_reference
  KNOWLEDGE_DOCUMENT {
    string id PK
    string product_id FK
    string sku_id FK
    string status
    string dedup_key UK
    int version
    int published_knowledge_id
  }
  KNOWLEDGE_ARTICLE {
    int id PK
    string status
    boolean is_verified
    int version
    string source_ref
  }
```

### Knowledge intake, cleanup and gated approval

Direct document intake can clean text and deduplicate on Idempotency-Key. Delivery submission and model-assisted extraction are distinct paths. A video delivery starts with metadata; review must supply text that is usable independently.

直接导入接口清洗正文，并可用 Idempotency-Key 去重。交付送审与模型辅助提炼是独立入口。视频资料初始只有元数据，审批需要填写可独立使用的知识正文。

[Mermaid](diagrams/intake-and-review.mmd) · [SVG](diagrams/intake-and-review.svg) · [commerce_flow.py L49](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L49) · [asset_governance.py L115](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L115) · [rag_distiller.py](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [test_stage9_backflow.py](../../../tests/test_stage9_backflow.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  DOC["Direct document import<br/>Product + optional SKU + raw text"] --> CLEAN["_clean_text; optional dedup lookup"]:::control
  CLEAN -->|"new key"| ST[("KnowledgeDocument · pending")]:::data
  CLEAN -->|"same dedup key"| OLD["Return existing record"]
  DEL["05 submit-knowledge<br/>all referenced assets approved"] --> LINK["Record delivery, source, SKU and version"]
  LINK --> ST
  DIST["Separate RagDistiller<br/>configured provider or rule fallback"]:::llm --> DOUT["Distilled output; outside this commerce publish route"]
  ST --> RV["04 reviewer reviews or adds usable text"]
  RV --> D{"Decision and usable body"}
  D -->|"approve, text present"| AP["approved"]
  D -->|"video metadata only"| FAIL["Approval blocked"]:::error
  D -->|reject| REJ["rejected"]
  AP --> PUB["Explicit publish creates verified article"]
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Publication, withdrawal and consumer freshness

The snapshot includes published, verified articles with usable content. In Integrated mode 01 validates complete and rebuilds its local index when the data differs, then checks current article version again at Finish.

快照只返回已发布、已验证且有可用正文的文章。01 Integrated 读取时检查 complete，数据变化时重建本地索引，并在 Finish 复查文章版本。

[Mermaid](diagrams/publication-state.mmd) · [SVG](diagrams/publication-state.svg) · [commerce_flow.py L161](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L161) · [commerce_flow.py L185](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [commerce_flow.py L233](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L233) · [commerce_flow.py L251](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L251) · [application.py L38](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [agent.py L485](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L485)

```mermaid
stateDiagram-v2
  [*] --> Pending: import or approved asset submitted
  Pending --> Approved: reviewer accepts body
  Pending --> Rejected: reviewer rejects
  Rejected --> Approved: reviewer reconsiders with valid body
  Approved --> Published: POST publish creates verified article
  Published --> Withdrawn: POST withdraw clears verified
  state Published {
    [*] --> SnapshotEligible
    SnapshotEligible --> SnapshotEligible: knowledge.public reads complete snapshot
  }
  state Withdrawn {
    [*] --> SnapshotExcluded
    SnapshotExcluded --> SnapshotExcluded: later consumers cannot cite withdrawn version
  }
```

### 01 trusted snapshot synchronization

This sequence represents 01 authorization and synchronization. The 06 generation path is shown separately because both 04 and 06 use the same database and 06 does not consume this HTTP snapshot.

该图展示 01 的授权读取和同步。06 与 04 同库直接查文章，路径见下一图，不经此快照接口。

[Mermaid](diagrams/consumer-sync.mmd) · [SVG](diagrams/consumer-sync.svg) · [commerce_flow.py L250](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L250) · [application.py L38](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [agent.py L485](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L485) · [test_stage9_backflow.py](../../../tests/test_stage9_backflow.py)

```mermaid
sequenceDiagram
  participant U as 04 Reviewer
  participant S as Shared knowledge API
  participant P as PostgreSQL articles
  participant A as 01 Integrated Application
  participant F as Local versioned RAG index
  U->>S: Approve then POST publish
  S->>P: Commit published verified article
  A->>S: GET /api/commerce-flow/knowledge/snapshot
  S->>P: Filter published, verified and usable
  S-->>A: complete and documents with versions
  alt Complete and authorized
    A->>F: Rebuild when contents or embedding change
    A->>S: Finish rechecks authoritative snapshot
  else Missing snapshot or version withdrawn
    A->>A: Reject stale evidence and stop old citation
  end
```

### 04 publication to 06 consumption

06 queries the shared KnowledgeArticle table through its quiz service. It carries published source IDs and versions on the quiz, with no per-question attribution guarantee.

06 的 quiz 服务从共享 KnowledgeArticle 表读取发布知识。试卷保存来源 ID 和版本，未保证逐题绑定来源。

[Mermaid](diagrams/assessment-consumer.mmd) · [SVG](diagrams/assessment-consumer.svg) · [commerce_flow.py L185](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [quiz.py L42](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L42) · [quiz.py L89](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L89) · [test_stage10a_quiz_integration.py](../../../tests/test_stage10a_quiz_integration.py)

```mermaid
sequenceDiagram
  participant R as 04 Reviewer
  participant P as Shared PostgreSQL
  participant Q as 06 generate_quiz
  participant K as Quiz knowledge selection
  R->>P: Publish reviewed article through shared API
  Q->>K: Product scope and category
  K->>P: Read published and verified KnowledgeArticle
  alt Eligible sources
    P-->>K: IDs, version and reviewed body
    K-->>Q: Approved knowledge context
    Q->>P: Store pending_review draft and quiz-level source_refs
  else No trusted sources
    Q-->>Q: Reject generation with 422
  end
```

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 来源和正文 | 交付标识和视频元数据可追溯，独立正文决定客服可用内容。 | 拿只有 MP4 摘要的记录测试批准。 |
| 权限 | knowledge.public 门控可信快照，知识审核权限独立。 | 比较匿名、审核用户和消费身份。 |
| 去重 | 兼容旧资料的可空幂等键用于防重复导入。 | 核对迁移、ORM 和旧数据。 |

## Technical Deep Dive

### 来源和正文

交付标识和视频元数据可追溯，独立正文决定客服可用内容。

讨论与验证。拿只有 MP4 摘要的记录测试批准。

### 知识生命周期

pending、approved、published 和 withdrawn 由服务端约束。

讨论与验证。解释为什么不能从 pending 直接发布。

### 版本

知识发布模型维护 ID 和版本，消费侧以版本核对引用。

讨论与验证。在 01 的证据面板查看 ID 和版本。

### 权限

knowledge.public 门控可信快照，知识审核权限独立。

讨论与验证。比较匿名、审核用户和消费身份。

### 撤回

撤回使知识失去已发布且已验证资格，保留来源以供审计。

讨论与验证。撤回后重取快照，确认无原版本。

### 完整快照

complete 代表消费方能据此同步完整可信集合。

讨论与验证。缺 complete 时观察失败关闭。

### 去重

兼容旧资料的可空幂等键用于防重复导入。

讨论与验证。核对迁移、ORM 和旧数据。

### 检索分层

共享 pgvector 适配器和 01本地 FAISS 是不同边界。

讨论与验证。分别说明向量探针对哪一端生效。

### 提炼

有配置时可用模型辅助产出候选，后续人工审批继续执行。

讨论与验证。区分规则回退和真实模型结果。

### 迁移

结构变更走项目迁移文件，不能通过丢弃旧数据处理。

讨论与验证。以审核列表缺列为排查例。

## Engineering cases / 工程案例

### 素材元数据容易被误当成客服知识

- 实现。发布前验证可独立用于回答的正文，原来源与版本继续保留。
- 证据。commerce_flow.py；离线 04 补写、审批及发布检查。
- 限制。正文质量仍须人工判断。

### 撤回后客服可能沿用历史快照

- 实现。共享快照排除撤回记录，消费方同步失败不能引用旧证据。
- 证据。commerce_flow.py 与 01 application.py，历史回流测试。
- 限制。公开环境未做多实例压测。

## Evidence and implementation limits

已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。 Synthetic browser and contract checks cover publication, withdrawal and downstream consumption. Historical VLM and distillation are separate scoped observations.

ai-sale-course-main 与共享前端。平台扩展 SKU 关联、发布快照、撤回验证与前端入口。 Reused ai-sale governance and UI; platform changes cover SKU linkage, publication and withdrawal integration.
