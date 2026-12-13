# Digital Asset Management and Delivery

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/05-sku-asset-delivery/)

![receipt and replay](../../portfolio/artwork/05-overview-en.svg)

Asset approval and knowledge submission are separate actions. File writes and database persistence have a compensation boundary.

[Historical synthetic clip · pending review and checksum](../../screenshots/05-clip-asset-review.png)

### Use case and design

- **Target users** · Digital asset operators, content producers and asset reviewers
- **Business problem** · Retries can create duplicate assets. The receipt must identify the original bytes, and approved media needs a separate knowledge handoff.
- **Engineering approach** · Hash business identity and file bytes separately, distinguish replays from conflicts, and compensate object writes on rollback.

**How to reproduce this workflow** · Open the pending 03 receipt, download the file, verify its digest, approve it and submit it for knowledge review.

**Engineering contribution** · Added cross-module receipts, SKU linkage, scoped delivery and the 04 review handoff.

**Recorded engineering results** · The offline browser check matched the 03 input, the downloaded 05 file and the receipt digest.

**Known limits** · The public capture demonstrates a pending clip receipt, size and checksum.

#### What each technology does

| Technology | Role in project 05 |
| --- | --- |
| [FastAPI / Multipart](../../../docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | Accept exported MP4 bytes with task, clip and SKU metadata. |
| [Service Identity / SKU](../../../docs/projects/05-sku-asset-delivery/diagrams/producer-auth.mmd) | 02 and 03 use independent service identities. Intake verifies SKU and file. |
| [SHA-256](../../../docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | Hash the business identity for idempotency and the file bytes independently. |
| [Object Storage / PostgreSQL](../../../docs/projects/05-sku-asset-delivery/diagrams/delivery-er.mmd) | Use configured local or object storage. Persist material, asset, receipt and audit in a transaction. |
| [Rollback / Compensation](../../../docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | Roll back, remove the new object and reread the winning receipt on unique-key contention. |
| [Human Review / 04](../../../docs/projects/05-sku-asset-delivery/diagrams/asset-review.mmd) | An asset is reviewed before a separate submission to 04 for knowledge review. |

![Clip delivery and idempotency](../../portfolio/artwork/05-intake-en.svg)

![Storage, transaction and compensation](../../portfolio/artwork/05-compensation-en.svg)
<!-- /portfolio -->

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../05-ai-asset-center/README_CN.md)

Asset ingestion must tolerate repeated transfers and keep the stored bytes, SKU and source task independently verifiable.

## Shortest demo

Deliver the prepared MP4 from 03, open the pending receipt in 05 and compare download and receipt digests.

![Digital Asset Management and Delivery running example](../../screenshots/05-clip-asset-review.png)

## Technical architecture and execution

<details>
<summary>Open the original figures and Mermaid source</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### SKU, media and delivery data model

The generated delivery record points to product and SKU and carries a JSON list of asset IDs. For clips the media asset URI points to a Material preview, whose oss_key identifies the object; neither link is a declared FK.

[Mermaid](diagrams/delivery-er.mmd) · [SVG](diagrams/delivery-er.svg) · [commerce_flow.py L47](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L47) · [commerce_flow.py L84](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L84) · [asset_governance.py L325](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L325)

![SKU, media and delivery data model](diagrams/delivery-er.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
---
config:
  themeCSS: ".edgeLabel text{fill:#162636!important}.edgeLabel rect{fill:#EDF4F8!important;opacity:1}"
---
erDiagram
  PRODUCT ||--o{ SKU : has
  PRODUCT ||--o{ GENERATED_DELIVERY : receipt_product
  SKU ||--o{ GENERATED_DELIVERY : receipt_sku
  SKU ||--o{ MEDIA_ASSET : asset_sku
  GENERATED_DELIVERY }o..o{ MEDIA_ASSET : asset_ids_json
  MEDIA_ASSET }o..o| MATERIAL : preview_uri
  MATERIAL }o..o| STORED_OBJECT : oss_key
  GENERATED_DELIVERY {
    string id PK
    string task_id
    string sku_id FK
    string product_id FK
    string payload_digest
    int version
    string document_id FK
  }
  MEDIA_ASSET {
    string id PK
    string sku_id FK
    string review_status
    string publish_status
  }
```

</details>

### MP4 receipt, digest and compensation

After validation, the handler compares the byte digest with the stable task/clip/SKU key. Storage write and database transaction are separate. Rollback and object deletion are compensation and do not guarantee exactly-once semantics.

[Mermaid](diagrams/clip-idempotency.mmd) · [SVG](diagrams/clip-idempotency.svg) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [tos_service.py](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [test_stage5_clip_delivery.py](../../../tests/test_stage5_clip_delivery.py)

![MP4 receipt, digest and compensation](diagrams/clip-idempotency.svg)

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
  IN["Multipart MP4 bound to task, clip, SKU"] --> CHECK{"Identity, SKU, file and storage valid?"}
  CHECK -->|no| ERR["403 / 404 / 413 / 422 / 503"]:::error
  CHECK -->|yes| K["key = SHA-256 JSON(live-clip, task, clip, SKU)<br/>digest = SHA-256(file bytes)"]
  K --> Q{"Existing GeneratedDelivery by key?"}
  Q -->|"same digest"| REPLAY["Return prior receipt · created=false"]
  Q -->|"different digest"| CONFLICT["409 conflict"]:::error
  Q -->|"absent"| STORE["upload_object<br/>local directory or configured TOS"]:::tool
  STORE -->|write fails| NO["500 · no committed receipt"]:::error
  STORE -->|"bytes stored"| TX["DB transaction: Material + MediaAsset<br/>GeneratedDelivery + audit"]
  TX -->|commit| RESULT["Return receipt and file_sha256"]
  TX -->|failure| CL["Rollback + delete new object"]:::control
  CL -->|"unique key race"| REREAD{"Re-read winning receipt"}
  REREAD -->|same digest| REPLAY
  REREAD -->|different or absent| CONFLICT
  CL -->|"other error"| FAIL["Propagate error"]:::error
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### 02 and 03 service identities and intake API

The text path stores content and external image references; it does not copy remote media. The clip path sends actual bytes and checks permissions at the shared receiver. Review is a separate human action.

[Mermaid](diagrams/producer-auth.mmd) · [SVG](diagrams/producer-auth.svg) · [delivery.py](../../../02-content-agent/app/graph/nodes/delivery.py) · [delivery.py L98](../../../03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L36](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L36) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257)

![02 and 03 service identities and intake API](diagrams/producer-auth.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
sequenceDiagram
  participant B as 02 approved content workflow
  participant V as 03 completed task proxy
  participant A as Shared auth
  participant I as Shared 05 intake
  participant D as PostgreSQL and file storage
  B->>A: Login as scoped content service
  A-->>B: Bearer access token
  B->>I: POST /api/asset-governance/generated
  I->>D: Text and image refs, pending assets and receipt
  V->>A: Login as scoped clipping service
  A-->>V: Bearer access token
  V->>I: POST /api/asset-governance/clips
  I->>D: Validated MP4 bytes and transaction
  I-->>V: Receipt and digest
```

</details>

</details>

## Roles and stack

producers, editors and asset reviewers. React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Code and contracts

[`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) · [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py)

UI :3005; shared API :8004; PostgreSQL; writable local or configured object storage.

## Engineering trade-offs

- 02 metadata or 03 MP4
- Check SKU, digest and replay
- Store and review asset
- Explicit handoff to 04

- Check SKU, digest and replay.
- Explicit handoff to 04.

## Evidence and contributions

Earlier synthetic checks verified download integrity, replay, conflicting-byte rejection and review gating.

Reused ai-sale storage and materials code. Added platform-specific receipts, scoped delivery and the review handoff.

See the architecture dossier for failure boundaries, alternatives and supporting code.
