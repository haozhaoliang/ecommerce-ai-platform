# Product Knowledge Governance Platform

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/04-knowledge-governance/)

![knowledge lifecycle](../../portfolio/artwork/04-overview-en.svg)

Asset metadata and approved knowledge body have separate publication paths.

[Historical synthetic records · review and publication states](../../screenshots/04-knowledge-publication.png)

### Use case and design

- **Target users** · Product data stewards, knowledge reviewers and support knowledge operators
- **Business problem** · Raw assets and customer-facing text need distinct review gates. Publication, withdrawal and consumption require explicit versions and permissions.
- **Engineering approach** · Store sources and published versions in the shared API layer, enforce reviewer privileges, and expose distinct read paths for 01 and 06.

**How to reproduce this workflow** · Submit from 05, add verified synthetic text in 04, approve and publish. Confirm the version in the final 01 citation.

**Engineering contribution** · Extended SKU linkage, publication snapshots, withdrawal validation and reviewer entry points.

**Recorded engineering results** · The isolated browser verification checked the publication of reviewed synthetic text and the knowledge ID and version returned by 01.

**Known limits** · Review evidence uses synthetic records. An 01 snapshot requires an authorized consumer and version check.

#### What each technology does

| Technology | Role in project 04 |
| --- | --- |
| [FastAPI / SQLAlchemy](../../../docs/projects/04-knowledge-governance/diagrams/intake-and-review.mmd) | Separate intake, review, publication and withdrawal actions on the shared API. |
| [PostgreSQL](../../../docs/projects/04-knowledge-governance/diagrams/knowledge-er.mmd) | Store product, SKU, submitted source, article and version with traceable relationships. |
| [RBAC / Human Review](../../../docs/projects/04-knowledge-governance/diagrams/publication-state.mmd) | A reviewer approves usable customer text. Approval and publication are distinct. |
| [Trusted Snapshot / 01](../../../docs/projects/04-knowledge-governance/diagrams/consumer-sync.mmd) | Authorized snapshots contain published verified usable knowledge. 01 rechecks the version before answering. |
| [Shared Data Layer / 06](../../../docs/projects/04-knowledge-governance/diagrams/assessment-consumer.mmd) | 06 queries approved knowledge through the shared data layer and records quiz-level sources. |

![Knowledge lifecycle and version boundary](../../portfolio/artwork/04-publication-en.svg)

![Two consumers of one knowledge source](../../portfolio/artwork/04-consumers-en.svg)
<!-- /portfolio -->

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../04-data-platform/README_CN.md)

Teams need a traceable transition from a source asset to reviewed customer-facing knowledge and a revocable version.

## Shortest demo

Run 04 with the shared backend, review synthetic material received from 05, publish checked text and inspect the downstream snapshot.

![Product Knowledge Governance Platform running example](../../screenshots/04-knowledge-publication.png)

## Technical architecture and execution

<details>
<summary>Open the original figures and Mermaid source</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### Shared product and knowledge entities

Solid relationships denote modeled foreign keys. asset_ids is JSON and published_knowledge_id is a tracked reference, not a declared foreign key. Files stay in storage; KnowledgeDocument stores reviewed text.

[Mermaid](diagrams/knowledge-er.mmd) · [SVG](diagrams/knowledge-er.svg) · [catalog.py](../../../shared/ai-sale-suite/backend/app/models/catalog.py) · [commerce_flow.py L23](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L23) · [chat.py L288](../../../shared/ai-sale-suite/backend/app/models/chat.py#L288)

![Shared product and knowledge entities](diagrams/knowledge-er.svg)

<details>
<summary>View native Mermaid</summary>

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

### Knowledge intake, cleanup and gated approval

Direct document intake can clean text and deduplicate on Idempotency-Key. Delivery submission and model-assisted extraction are distinct paths. A video delivery starts with metadata; review must supply text that is usable independently.

[Mermaid](diagrams/intake-and-review.mmd) · [SVG](diagrams/intake-and-review.svg) · [commerce_flow.py L49](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L49) · [asset_governance.py L115](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L115) · [rag_distiller.py](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [test_stage9_backflow.py](../../../tests/test_stage9_backflow.py)

![Knowledge intake, cleanup and gated approval](diagrams/intake-and-review.svg)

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

### Publication, withdrawal and consumer freshness

The snapshot includes published, verified articles with usable content. In Integrated mode 01 validates complete and rebuilds its local index when the data differs, then checks current article version again at Finish.

[Mermaid](diagrams/publication-state.mmd) · [SVG](diagrams/publication-state.svg) · [commerce_flow.py L161](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L161) · [commerce_flow.py L185](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [commerce_flow.py L233](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L233) · [commerce_flow.py L251](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L251) · [application.py L38](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [agent.py L485](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L485)

![Publication, withdrawal and consumer freshness](diagrams/publication-state.svg)

<details>
<summary>View native Mermaid</summary>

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

## Roles and stack

data admins, reviewers and downstream consumers. React, FastAPI, SQLAlchemy, PostgreSQL, pgvector.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Code and contracts

[`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) · [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py)

UI :3004; shared :8004; PostgreSQL/pgvector; reviewed identity and migrations.

## Engineering trade-offs

- Source and SKU are linked
- Reviewer verifies publishable facts
- Approved version reaches verified snapshot
- Consumer eligibility is removed

- Reviewer verifies publishable facts.
- Consumer eligibility is removed.

## Evidence and contributions

Synthetic browser and contract checks cover publication, withdrawal and downstream consumption. Historical VLM and distillation are separate scoped observations.

Reused ai-sale governance and UI; platform changes cover SKU linkage, publication and withdrawal integration.

See the architecture dossier for failure boundaries, alternatives and supporting code.
