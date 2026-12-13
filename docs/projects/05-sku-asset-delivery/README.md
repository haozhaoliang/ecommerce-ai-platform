# Digital Asset Management and Delivery

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../05-ai-asset-center/README_CN.md)

Asset ingestion must tolerate repeated transfers and keep the stored bytes, SKU and source task independently verifiable.

## Roles and stack

producers, editors and asset reviewers. React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Deliver the prepared MP4 from 03, open the pending receipt in 05 and compare download and receipt digests.

![Digital Asset Management and Delivery running example](../../screenshots/05-clip-asset-review.png)

## Architecture and workflow

```mermaid
flowchart LR
    N0["Scoped delivery and SKU"] -->|"request"| N1["Shared asset receiver"]
    N1["Shared asset receiver"] -->|"validation"| N2["Receipt and digest check"]
    N2["Receipt and digest check"] -->|"dispatch"| N3["Storage and approval"]
```

```mermaid
flowchart LR
    N0["源任务 / Source task"] -->|"input"| N1["收据校验 / Receipt gate"]
    N1["收据校验 / Receipt gate"] -->|"state"| N2["素材审核 / Asset review"]
    N2["素材审核 / Asset review"] -->|"result"| N3["知识待审 / Knowledge queue"]
```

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
