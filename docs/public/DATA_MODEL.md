# Business data model and contracts

## Canonical identifiers

- `product_id`: conceptual product family.
- `sku_id`: canonical sellable variant and required foreign key for price, inventory, promotion scope, assets, generated content, and clip associations.
- External identifiers live in an `external_refs` table and never replace internal IDs.
- IDs are UUIDs; human-readable `product_code` and `sku_code` are unique business keys.

```mermaid
erDiagram
  PRODUCT ||--|{ SKU : has
  SUPPLIER ||--o{ PRODUCT : supplies
  SKU ||--o{ INVENTORY : stocked_at
  SKU ||--o{ PRICE : priced_by_period
  SKU }o--o{ PROMOTION : eligible_for
  CUSTOMER ||--o{ ORDER : places
  ORDER ||--|{ ORDER_ITEM : contains
  SKU ||--o{ ORDER_ITEM : purchased_as
  SKU ||--o{ MEDIA_ASSET : described_by
  CONVERSATION ||--|{ MESSAGE : contains
  CONVERSATION }o--o{ SKU : concerns
  MEDIA_ASSET ||--o{ KNOWLEDGE_SOURCE : reviewed_into
  KNOWLEDGE_SOURCE ||--|{ KNOWLEDGE_CHUNK : chunked_into
```

## Required entities

| Entity | Minimum fields |
|---|---|
| Product | id, code, name, brand, category, supplier_id, status, attributes, version |
| SKU | id, product_id, sku_code, variant attributes, barcode, status |
| Customer | id, external refs, consent flags, masked profile, created_at |
| Order / OrderItem | order status, customer, timestamps; SKU, quantity, captured unit price |
| Inventory | sku_id, location_id, on_hand, reserved, available, version, observed_at |
| Price | sku_id, currency, amount, channel, valid_from, valid_to, source |
| Promotion | rules, time range, status; explicit SKU scope |
| Supplier | code, name, status, public contact metadata |
| MediaAsset | type, object_key, checksum, SKU links, description, tags, review/publish status, provenance |
| Conversation / Message | channel, customer, session status, handoff state; role, content reference, usage, tool trace reference |
| KnowledgeSource / Chunk | source type/id/version, approval record; chunk text, embedding version, citation locator |

## Governance records

`review_task`, `lineage_edge`, `dataset_snapshot`, `agent_run`, `llm_call`, `tool_call`, `prompt_version`, and `model_version` make approvals, sources, cost, retries, and model adoption auditable.

## API contracts

Routes below were verified on 2026-12-10 against the running shared backend OpenAPI (:8004) and the 02/03 router source. There is no platform-wide `/api/v1` namespace; only the 02 content agent uses `/api/v1` internally.

| Contract | Host | Purpose |
|---|---|---|
| `GET /api/catalog/skus/{identifier}` | shared :8004 | Stable product/SKU facts; identifier accepts SKU id or `sku_code` |
| `GET /api/catalog/skus/{identifier}/availability` | shared :8004 | Current inventory, never RAG |
| `GET /api/catalog/skus/{identifier}/effective-price` | shared :8004 | Current price/promotion, never RAG |
| `GET /api/catalog/products/search` | shared :8004 | Read-only product search for the 01 Integrated adapter |
| `POST /api/asset-governance/assets` | shared :8004 | Register asset metadata and SKU links |
| `POST /api/asset-governance/generated` | shared :8004 | 02 generated-content delivery via service identity `svc-content02` (idempotent) |
| `POST /api/asset-governance/clips` | shared :8004 | 03 real MP4 clip delivery with SKU binding (idempotent) |
| `POST /api/materials/upload` | shared :8004 | Material file upload into 05 asset-center storage |
| `POST /api/asset-governance/generated/{delivery_id}/submit-knowledge` | shared :8004 | Submit an approved delivery into the 04 review queue |
| `POST /api/asset-governance/assets/{asset_id}/review` | shared :8004 | Asset governance decision: `approved` / `rejected` |
| `POST /api/commerce-flow/documents/{document_id}/review` | shared :8004 | 04 knowledge document decision: `approved` / `rejected` |
| `POST /api/commerce-flow/documents/{document_id}/publish` | shared :8004 | Publish only `approved` documents as verified knowledge |
| `POST /api/commerce-flow/documents/{document_id}/withdraw` | shared :8004 | Withdraw published knowledge (clears the verified flag immediately) |
| `GET /api/commerce-flow/knowledge/snapshot` | shared :8004 | Trusted knowledge read for 01; only `published` + `is_verified`, deterministic order |
| `POST /api/commerce-flow/conversations` | shared :8004 | Persist conversation and usage metadata |
| `POST /api/v1/workflow/start` | 02 :8002 | Start bounded content-generation workflow |
| `GET /api/v1/workflow/state/{thread_id}` | 02 :8002 | Workflow state and human-in-the-loop resume point |
| `POST /api/v1/workflow/resume/{thread_id}` | 02 :8002 | Resume an interrupted workflow |
| `GET /api/tasks/{task_id}/progress` | 03 :8003 | SSE progress for clipping tasks |

Cross-app mutating deliveries carry an `Idempotency-Key` and are deduplicated via delivery receipts: the same key with the same payload returns the original result, while the same key with different content is rejected as a conflict. Knowledge reads (`snapshot` and `search`) filter on `published` + `is_verified`; pending, rejected, and withdrawn content is excluded. Published knowledge keeps provenance back to the original asset/delivery record; corrections go through review and produce new records rather than mutating published history.
