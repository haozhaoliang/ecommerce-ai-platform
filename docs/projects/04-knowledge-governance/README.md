# Product Knowledge Governance Platform

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../04-data-platform/README_CN.md)

Teams need a traceable transition from a source asset to reviewed customer-facing knowledge and a revocable version.

## Roles and stack

data admins, reviewers and downstream consumers. React, FastAPI, SQLAlchemy, PostgreSQL, pgvector.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Run 04 with the shared backend, review synthetic material received from 05, publish checked text and inspect the downstream snapshot.

![Product Knowledge Governance Platform running example](../../screenshots/04-knowledge-publication.png)

## Architecture and workflow

```mermaid
flowchart LR
    N0["Review request and role"] -->|"request"| N1["Shared governance API"]
    N1["Shared governance API"] -->|"validation"| N2["Knowledge document"]
    N2["Knowledge document"] -->|"dispatch"| N3["Verified snapshot"]
```

```mermaid
flowchart LR
    N0["待审资料 / Pending document"] -->|"input"| N1["正文审核 / Text review"]
    N1["正文审核 / Text review"] -->|"state"| N2["发布与快照 / Publish and snapshot"]
    N2["发布与快照 / Publish and snapshot"] -->|"result"| N3["撤回 / Withdrawal"]
```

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
