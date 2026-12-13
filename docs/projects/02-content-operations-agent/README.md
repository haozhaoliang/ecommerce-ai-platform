# Human-in-the-Loop Content Operations Agent

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../02-content-agent/README.md)

Campaign teams need to choose the topic, review generated copy and control exactly which version is delivered against a SKU.

## Roles and stack

operators, editors and asset reviewers. Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Run 02 with disposable PostgreSQL and isolated shared authentication. Enable text and image offline modes, choose a topic and review the draft. Delivery also requires product/SKU IDs and scoped credentials.

![Human-in-the-Loop Content Operations Agent running example](../../screenshots/02-topic-review.png)

## Architecture and workflow

```mermaid
flowchart LR
    N0["Operator / scoped session"] -->|"request"| N1["LangGraph and checkpoints"]
    N1["LangGraph and checkpoints"] -->|"validation"| N2["Human decision"]
    N2["Human decision"] -->|"dispatch"| N3["Asset API"]
```

```mermaid
flowchart LR
    N0["主题输入 / Topic request"] -->|"input"| N1["人工选题 / Topic selection"]
    N1["人工选题 / Topic selection"] -->|"state"| N2["编辑与复核 / Draft review"]
    N2["编辑与复核 / Draft review"] -->|"result"| N3["素材交付 / Asset delivery"]
```

## Code and contracts

[`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) · [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) · [`utils.py`](../../../02-content-agent/app/graph/utils.py) · [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) · [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py)

02 frontend :3002; API :8002; PostgreSQL checkpointer; shared /api/auth; 05 API for delivery.

## Engineering trade-offs

- FastAPI workflow start
- interrupt waits for selection
- approve or loop to draft
- delivery node sends approved version

- interrupt waits for selection.
- delivery node sends approved version.

## Evidence and contributions

The screenshot shows the offline topic gate. A historical real-text run delivered after human review while keeping artwork offline.

Reused the recorded content-agent baseline; platform contributions include scoped delivery, SKU linkage and provider usage tracking.

See the architecture dossier for failure boundaries, alternatives and supporting code.
