# Grounded Commerce Support Agent

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../01-ai-customer-service/customer-service/README.md)

Support teams need traceable product explanations and a current answer about price and stock. Published knowledge and transactional facts have different lifecycles.

## Roles and stack

shoppers, support operators and knowledge reviewers. FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Publish the synthetic thermos description in 04, ask for the exact SKU in 01 and open the final citation. Standalone uses a synthetic catalog; Integrated requires shared identity, the catalog and an authorized snapshot.

![Grounded Commerce Support Agent running example](../../screenshots/offline-citation.png)

## Architecture and workflow

```mermaid
flowchart LR
    N0["Request within caller identity"] -->|"request"| N1["Runtime and Agent"]
    N1["Runtime and Agent"] -->|"validation"| N2["Registry"]
    N2["Registry"] -->|"dispatch"| N3["Indexed knowledge or catalog"]
```

```mermaid
flowchart LR
    N0["业务判定 / Business gate"] -->|"input"| N1["工具与权限 / Tools and RBAC"]
    N1["工具与权限 / Tools and RBAC"] -->|"state"| N2["可信检索 / Trusted retrieval"]
    N2["可信检索 / Trusted retrieval"] -->|"result"| N3["引用核验 / Citation guard"]
```

## Code and contracts

[`agent.py`](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) · [`rag.py`](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) · [`tools.py`](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py) · [`commerce.py`](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py) · [`application.py`](../../../01-ai-customer-service/customer-service/app/enterprise/application.py)

01 local SQLite; Integrated shared API :8004; optional paid adapters disabled in examples.

## Engineering trade-offs

- agent.py checks direct fact inquiries
- Registry validates schemas and principal
- RAG reads eligible published versions
- Finish binds claims and evidence

- Registry validates schemas and principal.
- Finish binds claims and evidence.

## Evidence and contributions

Earlier provider runs verified a cited synthetic answer. The isolated browser verifies citation IDs and versions. This release adds explicit-SKU regression and a 120-case synthetic retrieval comparison.

Reused the recorded customer-service baseline. Platform work adds business APIs, snapshot integration, evidence validation and isolated verification.

See the architecture dossier for failure boundaries, alternatives and supporting code.
