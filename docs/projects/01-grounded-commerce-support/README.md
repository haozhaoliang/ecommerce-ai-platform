# Grounded Commerce Support Agent

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/01-grounded-commerce-support/)

![answer loop](../../portfolio/artwork/01-overview-en.svg)

Published knowledge and live inventory have different freshness rules. Direct price or stock questions use product_facts in Integrated mode.

[Offline browser · published synthetic citation](../../screenshots/offline-citation.png)

### Use case and design

- **Target users** · Commerce support agents and knowledge operators
- **Business problem** · Product explanations need traceable versions. Price and inventory have separate freshness rules and can become stale.
- **Engineering approach** · Use LangGraph for bounded tool execution, SKU-scoped hybrid retrieval and a separate commerce API. Validate permission, freshness and citations before answering.

**How to reproduce this workflow** · Publish the synthetic product description, ask about the exact SKU, and open the final citation to check ID and version.

**Engineering contribution** · Integrated authorized snapshots, live commerce tools, evidence validation and isolated verification.

**Recorded engineering results** · Published evidence covers retrieval ablations, final knowledge citations and fact freshness. Earlier real Chat acceptance used a separately authorized synthetic run.

**Known limits** · General conversation reference resolution is unverified. The retrieval benchmark uses 120 synthetic queries.

[Full SKU, rewrite and rerank ablations](https://haozhaoliang.github.io/ecommerce-ai-platform/en/01-grounded-commerce-support/#experiment) · [JSON](../../evaluation/retrieval-offline.json)

#### What each technology does

| Technology | Role in project 01 |
| --- | --- |
| [FastAPI / SQLite](../../../01-ai-customer-service/customer-service/app/enterprise/application.py) | Serve sessions and tasks and persist local checkpoints. Integrated reads commerce facts from the shared API. |
| [LangGraph / Function Calling](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) | model selects an allowed tool and execute checks ownership, constraints and budgets before returning its result. |
| [SKU / Query Rewrite](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) | Intersect the explicit SKU scope before optional rewrite. Keep the original query and skip rewriting on empty scope. |
| [FAISS / BM25Plus](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) | For each query, retrieve dense semantic candidates with FAISS and then lexical candidates with BM25Plus. |
| [RRF / Rerank](../../../docs/projects/01-grounded-commerce-support/diagrams/rrf-rerank.mmd) | Fuse ranked candidates with RRF, use configured scoring and deduplicate, then recheck the knowledge version. |
| [Context Budget / Citation Validation](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) | Assemble evidence within the token budget and validate the selected, authorized citations before finishing. |
| [product_facts / observed_at](../../../docs/projects/01-grounded-commerce-support/diagrams/trusted-evidence.mmd) | Read current price and location availability. If inventory observations are stale, keep valid price and report the stock gap. |

![Hybrid Agent · tool execution loop](../../portfolio/artwork/01-agent-en.svg)

![Knowledge index · parent/child chunks](../../portfolio/artwork/01-index-en.svg)

![Hybrid RAG · retrieval and citations](../../portfolio/artwork/01-rag-en.svg)

![RRF and reranking · formula and results](../../portfolio/artwork/01-fusion-en.svg)

![Live price and stock · product_facts](../../portfolio/artwork/01-facts-en.svg)
<!-- /portfolio -->


[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../01-ai-customer-service/customer-service/README.md)

Support teams need traceable product explanations and a current answer about price and stock. Published knowledge and transactional facts have different lifecycles.

## Shortest demo

Publish the synthetic thermos description in 04, ask for the exact SKU in 01 and open the final citation. Standalone uses a synthetic catalog; Integrated requires shared identity, the catalog and an authorized snapshot.

![Grounded Commerce Support Agent running example](../../screenshots/offline-citation.png)

## Original figures and source trace

<details>
<summary>Expand the original source-traced technical figures</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### Hybrid Agent and service boundary

Hybrid Auto starts reactive and can upgrade through request_plan. The direct-facts gate removes purchase tools in Integrated mode, while the model still chooses among registered tools.

[Mermaid](diagrams/hybrid-agent.mmd) · [SVG](diagrams/hybrid-agent.svg) · [agent.py L108](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L108) · [agent.py L158](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L158) · [tools.py L115](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L115) · [application.py L49](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L49) · [context.py L7](../../../01-ai-customer-service/customer-service/app/context.py#L7)

![Hybrid Agent and service boundary](diagrams/hybrid-agent.svg)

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
  U["Owned session + message<br/>Application.new_task"] --> CTX["build_context · bounded history<br/>sanitize inherited evidence"]
  CTX --> M
  subgraph Runtime["One Agent · LangGraph"]
    M["model · filtered schemas<br/>context and token preflight"]:::llm --> X["execute · Registry.validate<br/>owner, deadline, tool ceiling"]:::tool
    X -->|knowledge, facts or memory| T["Bounded tool result<br/>or structured error"]:::tool
    T --> M
    X -->|request_plan| PL["Hybrid Auto:<br/>record plan and upgrade route"]
    PL --> M
    X -->|finish| V["verify + guard_business"]:::control
    V -->|valid| END["Persist answer and citations"]
    V -->|"bounded correction"| M
  end
  P["Configured or mock<br/>chat Provider"]:::llm -. "chat" .-> M
  CTX -. "task ID" .-> S[("SQLite checkpoint")]:::data
  M -->|"cancel, deadline<br/>or budget"| F["Incomplete"]:::error
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### Hybrid retrieval and grounded answer

The Integrated consumer fetches complete authorized knowledge before retrieval. FAISS and BM25Plus run one after the other in the per-query loop. Only validated final citations are returned as answer evidence.

[Mermaid](diagrams/hybrid-rag.mmd) · [SVG](diagrams/hybrid-rag.svg) · [application.py L38](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [rag.py L137](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L137) · [agent.py L527](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L527) · [test_rag_explicit_scope.py](../../../tests/test_rag_explicit_scope.py)

![Hybrid retrieval and grounded answer](diagrams/hybrid-rag.svg)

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
  Q["Original query and optional exact sku_code"] --> SNAP["Integrated: validate complete snapshot<br/>Standalone: local verified index"]
  SNAP --> ACL["Filter published + verified document version<br/>audience, optional document_id and product_id"]:::control
  ACL --> SKU{"Known SKU in original query?<br/>Explicit SKU intersects matched scope"}
  SKU -->|empty| EMPTY["Return no items; skip enhancement"]:::error
  SKU -->|eligible| EXP["Keep original query<br/>optionally append 1–3 validated variants"]
  EXP --> D["For each query: embed → FAISS IndexFlatIP<br/>top 20 eligible chunks"]:::data
  D --> S["Same query: BM25Plus over eligible chunks<br/>top 20 lexical ranks"]:::data
  D --> R["RRF sum; take first 15 candidates"]
  S --> R
  R --> RR["Configured remote scorer or offline overlap<br/>filter scores; deduplicate parent_id"]
  RR --> CUR{"CURRENT still matches snapshot?"}
  CUR -->|no| STALE["409 knowledge_version_changed"]:::error
  CUR -->|yes| CTX["Parent text and citation enter bounded tool context"]
  CTX --> LL["Chat model selects Finish evidence"]:::llm
  LL --> V["Revalidate evidence and citations"]:::control
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### Scope-first query enhancement

The optional Agent enhancement callback sends the current tool query and mode prompt, without adding the full dialogue as rewrite input. Standalone diagnostics without an enhancement callback cannot request this path. General conversation reference resolution remains unverified.

[Mermaid](diagrams/query-rewrite.mmd) · [SVG](diagrams/query-rewrite.svg) · [agent.py L268](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L268) · [rag.py L137](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L137) · [tools.py L27](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L27) · [test_rag_explicit_scope.py](../../../tests/test_rag_explicit_scope.py)

![Scope-first query enhancement](diagrams/query-rewrite.svg)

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
  IN["Knowledge(query, enhancement, sku_code)"] --> FILTER["Scope original query before any model call"]:::control
  FILTER --> F{"Role/version/scope intersection empty?"}
  F -->|yes| NONE["No hits · no rewrite request"]:::error
  F -->|no| MODE{"Enhancement mode"}
  MODE -->|none default| ORIGINAL["Queries = original only"]
  MODE -->|"rewrite / multi_query / hyde"| READY{"Enhancement callback available?"}
  READY -->|no| E["enhancement_provider_required"]:::error
  READY -->|yes| L["Agent.call: mode prompt + original tool query<br/>shares deadline and LLM call budget"]:::llm
  L --> CHECK{"JSON list of 1–3 nonempty strings<br/>each at most 1000 chars"}
  CHECK -->|"invalid output or provider failure"| BAD["Tool error · no silent substitution"]:::error
  CHECK -->|valid| KEEP["Queries = original + validated variants"]
  ORIGINAL --> SEARCH["Search only original eligible chunks"]
  KEEP --> SEARCH
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

</details>

## Roles and stack

shoppers, support operators and knowledge reviewers. FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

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
