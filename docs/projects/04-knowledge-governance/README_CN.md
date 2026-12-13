# 企业商品知识治理与发布平台

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/04-knowledge-governance/)

![知识版本生命周期](../../portfolio/artwork/04-overview-zh.svg)

素材元数据和获批知识正文有各自的发布流程。

[历史合成资料 · 审核和发布状态](../../screenshots/04-knowledge-publication.png)

### 业务场景与设计

- **目标用户** · 商品资料管理员、知识审核员和客服知识运营人员
- **业务痛点** · 原素材和可对客使用的知识正文有不同审核要求。发布、撤回和消费需要明确版本与权限。
- **解决方案与选型** · FastAPI 共享层保存原资料与已发布版本，角色控制审核发布；01 查完整快照，06 查询同一共享数据层。

**如何复现此流程** · 从 05 送审后，在 04 填入审核后的合成正文，批准并发布。用 01 的最终引用核对版本。

**个人工程贡献** · 扩展 SKU 关联、发布快照、撤回校验和前端入口。

**已有工程验证** · 五模块浏览器验收检查经审核的合成正文发布，以及 01 返回的知识 ID 和版本。

**已知限制** · 审核证据来自合成资料。01 快照消费需要授权并复查版本。

#### 技术栈各负责什么

| 技术 | 在 04 中的职责 |
| --- | --- |
| [FastAPI / SQLAlchemy](../../../docs/projects/04-knowledge-governance/diagrams/intake-and-review.mmd) | 接收原始资料，审核、发布和撤回使用独立路由。 |
| [PostgreSQL](../../../docs/projects/04-knowledge-governance/diagrams/knowledge-er.mmd) | 保存商品、SKU、原始资料、知识条目与版本，保留来源关系。 |
| [RBAC / Human Review](../../../docs/projects/04-knowledge-governance/diagrams/publication-state.mmd) | 审核员校验可对客使用的正文；批准与发布是两个动作。 |
| [Trusted Snapshot / 01](../../../docs/projects/04-knowledge-governance/diagrams/consumer-sync.mmd) | 仅发布、验证、可用的知识进入授权快照；01 在回答前复查版本。 |
| [Shared Data Layer / 06](../../../docs/projects/04-knowledge-governance/diagrams/assessment-consumer.mmd) | 06 从共享数据层查询获批知识，由测验逻辑保存试卷级来源。 |

![知识状态机与版本边界](../../portfolio/artwork/04-publication-zh.svg)

![一份知识的两条消费路径](../../portfolio/artwork/04-consumers-zh.svg)
<!-- /portfolio -->

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../04-data-platform/README_CN.md)

商品说明和来源可能混杂。必须审核经核对的正文，发布、撤回均应及时影响客服和考核消费。

## 最短操作路径

启动 04 和共享后端，从 05 接收合成资料，补正文、批准、发布，再查看 01 引用或执行撤回。

![企业商品知识治理与发布平台 running example](../../screenshots/04-knowledge-publication.png)

## 技术架构与执行机制

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### 真实商品与知识实体关系

实线表示 ORM 外键关系。asset_ids 是 JSON 标识集合，published_knowledge_id 是关联引用而非声明的外键。素材文件由存储服务管理，KnowledgeDocument 保存治理正文。

[Mermaid](diagrams/knowledge-er.mmd) · [SVG](diagrams/knowledge-er.svg) · [catalog.py](../../../shared/ai-sale-suite/backend/app/models/catalog.py) · [commerce_flow.py L23](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L23) · [chat.py L288](../../../shared/ai-sale-suite/backend/app/models/chat.py#L288)

![真实商品与知识实体关系](diagrams/knowledge-er.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

### 资料导入、清洗与审核门禁

直接导入接口清洗正文，并可用 Idempotency-Key 去重。交付送审与模型辅助提炼是独立入口。视频资料初始只有元数据，审批需要填写可独立使用的知识正文。

[Mermaid](diagrams/intake-and-review.mmd) · [SVG](diagrams/intake-and-review.svg) · [commerce_flow.py L49](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L49) · [asset_governance.py L115](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L115) · [rag_distiller.py](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [test_stage9_backflow.py](../../../tests/test_stage9_backflow.py)

![资料导入、清洗与审核门禁](diagrams/intake-and-review.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

### 发布、撤回与消费端失效

快照只返回已发布、已验证且有可用正文的文章。01 Integrated 读取时检查 complete，数据变化时重建本地索引，并在 Finish 复查文章版本。

[Mermaid](diagrams/publication-state.mmd) · [SVG](diagrams/publication-state.svg) · [commerce_flow.py L161](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L161) · [commerce_flow.py L185](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [commerce_flow.py L233](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L233) · [commerce_flow.py L251](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L251) · [application.py L38](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [agent.py L485](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L485)

![发布、撤回与消费端失效](diagrams/publication-state.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

</details>

## 角色与技术栈

数据管理员、知识审核员、客服和考核消费者. React, FastAPI, SQLAlchemy, PostgreSQL, pgvector.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 代码与契约

[`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) · [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py)

documents/review、publish、withdraw；GET /api/commerce-flow/knowledge/snapshot 返回 complete 与 documents。

## 工程难点

- **来源和正文**。交付标识和视频元数据可追溯，独立正文决定客服可用内容。
- **知识生命周期**。pending、approved、published 和 withdrawn 由服务端约束。
- **版本**。知识发布模型维护 ID 和版本，消费侧以版本核对引用。
- **权限**。knowledge.public 门控可信快照，知识审核权限独立。

- **素材元数据容易被误当成客服知识**。发布前验证可独立用于回答的正文，原来源与版本继续保留。
- **撤回后客服可能沿用历史快照**。共享快照排除撤回记录，消费方同步失败不能引用旧证据。

## 证据范围与贡献

已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。

ai-sale-course-main 与共享前端。平台扩展 SKU 关联、发布快照、撤回验证与前端入口。

空正文不能发布；未审批、拒绝和撤回都不进入可信快照；缺迁移要按 SQL 版本升级。
