# Business data model and contracts / 业务数据模型与契约

This diagram shows implemented relationships for catalog, delivery and knowledge. A dotted line for traceability represents a stored reference, not a foreign key. IDs in the commerce-flow tables are UUID-style strings, while published knowledge IDs are integers.

```mermaid
erDiagram
    SUPPLIER |o--o{ PRODUCT : supplies
    PRODUCT ||--o{ SKU : has
    SKU ||--o{ PRICE : prices_by_period
    SKU ||--o{ INVENTORY : observes_by_location
    SKU ||--o{ MEDIA_ASSET : binds
    PRODUCT ||--o{ KNOWLEDGE_DOCUMENT : documents
    SKU |o--o{ KNOWLEDGE_DOCUMENT : scopes
    PRODUCT ||--o{ GENERATED_DELIVERY : relates
    SKU ||--o{ GENERATED_DELIVERY : targets
    KNOWLEDGE_DOCUMENT |o--o{ GENERATED_DELIVERY : receives
    KNOWLEDGE_DOCUMENT }o..o| KNOWLEDGE_ARTICLE : references_after_publish
```

| Record | Fields and boundaries |
| --- | --- |
| Product / SKU | Product is the family. SKU is the sellable variant with a unique business code. Keep exact SKU identity for price, inventory and asset delivery. |
| Price | SKU, currency, amount, channel, effective interval and source. The API resolves the applicable record at request time. |
| Inventory | SKU and location, on hand, reserved, version and `observed_at`. Availability is the non-negative difference. Consumer freshness is checked independently of price. |
| Media asset / Delivery receipt | SKU-bound metadata and storage reference. Receipt records task, version, payload digest, asset IDs and optional knowledge document ID. Asset IDs in the receipt are JSON references. |
| Knowledge document / article | Submitted and cleaned text, source ref, status, version and reviewer. Publication stores a reference to the resulting knowledge article. A published, verified article is eligible for the trusted snapshot. |
| Conversation / Quiz | Conversation events keep tool calls and knowledge citations for review. Quiz drafts retain source refs, generation mode and review state. These use separate routes and models. |

The code includes a Promotion model. The implemented effective-price contract is the source of truth for price behavior. Orders, checkout and shipping are outside this core public ER diagram.

Product 表示商品主体，SKU 是可售规格。商品知识可关联商品或具体 SKU，售价和库存按准确 SKU 读取。素材收据绑定摘要、素材引用与审核来源。已发布文章的版本和来源可追溯，收据中的 JSON 标识及知识文章引用不应误读为 ORM 外键。价格、库存与知识有不同的生效和审核规则。

## Main endpoints / 核心接口

| Contract | Host | Purpose |
| --- | --- | --- |
| `GET /api/catalog/skus/{identifier}` | Shared 8004 | Product/SKU facts by ID or SKU code |
| `GET /api/catalog/skus/{identifier}/availability` | Shared 8004 | Live inventory evidence |
| `GET /api/catalog/skus/{identifier}/effective-price` | Shared 8004 | Effective price for the SKU |
| `GET /api/catalog/products/search` | Shared 8004 | Catalog search |
| `POST /api/asset-governance/generated` | Shared 8004 | 02 text and asset metadata delivery |
| `POST /api/asset-governance/clips` | Shared 8004 | 03 MP4 delivery with an exact SKU |
| `POST /api/asset-governance/generated/{delivery_id}/submit-knowledge` | Shared 8004 | Approved asset delivery enters the 04 queue |
| `POST /api/commerce-flow/documents/{id}/review` | Shared 8004 | Approve or reject incoming knowledge |
| `POST /api/commerce-flow/documents/{id}/publish` · `/withdraw` | Shared 8004 | Publish approved knowledge or withdraw published knowledge |
| `GET /api/commerce-flow/knowledge/snapshot` | Shared 8004 | Deterministic trusted snapshot, `complete` and `documents`, with ID/version/source and SKU information |
| `POST /api/commerce-flow/conversations` | Shared 8004 | Store conversation and model/tool evidence for review |
| `POST /api/v1/workflow/start` · `POST /api/v1/workflow/resume/{thread_id}` | 02 8002 | Start and resume the checkpointed workflow |
| `GET /api/tasks/{task_id}` · `GET /api/tasks/{task_id}/progress` | 03 8003 | Task state and SSE progress |
| `POST /api/quiz/generate` · `GET /api/quiz/{id}` | Shared 8004 | Source-linked draft and permission-aware details |

02 generated delivery accepts `Idempotency-Key`; the 03 proxy derives a stable key from task, clip and SKU. An identical retry returns the receipt. A collision with a different payload returns conflict. Withdrawn, rejected and pending documents are excluded from the trusted snapshot. See the [catalog model](../../shared/ai-sale-suite/backend/app/models/catalog.py), [commerce-flow model](../../shared/ai-sale-suite/backend/app/models/commerce_flow.py), and [migrations](../../infrastructure/postgres/migrations).
