# Human-in-the-Loop Content Operations Agent

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/02-content-operations-agent/)

![editorial gates](../../portfolio/artwork/02-overview-en.svg)

The selection and editorial gates are separate. Text and image Provider configurations are separate.

[Offline text provider · topic selection gate](../../screenshots/02-topic-review.png)

### Use case and design

- **Target users** · Product content operators, editors and reviewers
- **Business problem** · Generated content needs topic selection, editorial approval and revisions. Pending decisions need durable workflow state.
- **Engineering approach** · Separate topic selection from the main LangGraph workflow. PostgreSQL checkpoints persist pending interrupts. Text and image Providers are independently configured.

**How to reproduce this workflow** · Start a topic in the standalone 02 configuration. Select a candidate, inspect draft review and check the delivery gate before approval.

**Engineering contribution** · Reused the recorded content graph and UI. Integrated service identity, SKU delivery and usage records.

**Recorded engineering results** · An earlier real text Provider run exercised topic selection, drafting, review and delivery to 05 with offline artwork.

**Known limits** · The capture verifies the topic gate with an offline text provider.

#### What each technology does

| Technology | Role in project 02 |
| --- | --- |
| [Vue 3 / FastAPI](../../../docs/projects/02-content-operations-agent/diagrams/system.mmd) | Send topic direction and human actions to FastAPI, then show state and SSE updates. |
| [LangGraph](../../../docs/projects/02-content-operations-agent/diagrams/langgraph.mmd) | The main graph sequences work. A topic subgraph turns structured candidates into a selected topic. |
| [Interrupt / Command](../../../docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | Pause separately at topic selection and draft review. Validate ownership, action and pending state before resume. |
| [PostgreSQL / AsyncPostgresSaver](../../../docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | Persist checkpoints under an owner-prefixed thread_id and resume the same thread. |
| [Text / Image Provider](../../../docs/projects/02-content-operations-agent/diagrams/system.mmd) | Text and image Providers are configured separately. Approved work proceeds to visuals and delivery. |
| [HTTP API / Service Identity](../../../docs/projects/02-content-operations-agent/diagrams/asset-delivery.mmd) | Deliver approved output for the target SKU using the content service identity, then retain 05’s receipt. |

![LangGraph workflow and two review gates](../../portfolio/artwork/02-workflow-en.svg)

![Checkpoint and Resume](../../portfolio/artwork/02-checkpoint-en.svg)
<!-- /portfolio -->

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../02-content-agent/README.md)

Campaign teams need to choose the topic, review generated copy and control exactly which version is delivered against a SKU.

## Shortest demo

Run 02 with disposable PostgreSQL and isolated shared authentication. Enable text and image offline modes, choose a topic and review the draft. Delivery also requires product/SKU IDs and scoped credentials.

![Human-in-the-Loop Content Operations Agent running example](../../screenshots/02-topic-review.png)

## Technical architecture and execution

<details>
<summary>Open the original figures and Mermaid source</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### Content workflow and runtime components

The Vue client uses FastAPI on port 8002. 02 accepts shared authentication; graph checkpoints live in PostgreSQL. The 05 delivery call uses separate service credentials; text and images have independent providers.

[Mermaid](diagrams/system.mmd) · [SVG](diagrams/system.svg) · [workflow.py](../../../02-content-agent/app/api/v1/workflow.py) · [utils.py L24](../../../02-content-agent/app/graph/utils.py#L24) · [llm_service.py](../../../02-content-agent/app/services/llm_service.py) · [image_service.py](../../../02-content-agent/app/services/image_service.py) · [delivery.py](../../../02-content-agent/app/graph/nodes/delivery.py)

![Content workflow and runtime components](diagrams/system.svg)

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
  UI["Vue 3 · topics, drafts and review"] --> API["FastAPI /api/v1/workflow<br/>start, state, resume"]
  API --> AUTH["Shared /api/auth · current user"]
  API --> GP["LangGraph main graph · AgentState<br/>owner-scoped thread_id"]
  GP <--> DB[("PostgreSQL · AsyncPostgresSaver")]:::data
  subgraph Providers["Provider modes"]
    TXT["Planner + writer → text provider<br/>configured chat or explicit offline"]:::llm
    IMG["Visual extraction → image node<br/>independent IMAGE_PROVIDER"]:::llm
  end
  GP --> TXT & IMG
  GP --> GATE{"Approved and Product + SKU set?"}
  GATE -->|not requested| DONE["Complete without delivery"]
  GATE -->|approved| SV["Scoped 02 service login"]
  SV --> ASSET["05 /api/asset-governance/generated"]
  GATE -->|partial IDs| BAD["Reject incomplete delivery identity"]:::error
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### Concrete main graph and topic subgraph

The topic subgraph inherits the main checkpointer. Reject returns a Command to write_draft with review_feedback. Human selection and editing are workflow control points.

[Mermaid](diagrams/langgraph.mmd) · [SVG](diagrams/langgraph.svg) · [workflow.py L22](../../../02-content-agent/app/graph/workflow.py#L22) · [topic_selection.py L63](../../../02-content-agent/app/graph/subgraphs/topic_selection.py#L63) · [writer.py](../../../02-content-agent/app/graph/nodes/writer.py) · [visualizer.py](../../../02-content-agent/app/graph/nodes/visualizer.py)

![Concrete main graph and topic subgraph](diagrams/langgraph.svg)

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
  S(["START"]) --> PLAN
  subgraph Topics["topic_selection compiled subgraph"]
    PLAN["plan_topics · structured candidates"]:::llm --> PICK["human_select_topic · interrupt"]:::control
    PICK -->|"selection resumes"| TS["Subgraph END · selected_topic"]
  end
  TS --> W["write_draft · text LLM"]:::llm
  W --> R["human_review · interrupt"]:::control
  R -->|"reject + review_feedback"| W
  R -->|approve| X["extract_visuals"]
  X --> I["generate_images · real or offline"]
  I --> D["deliver_assets · SKU and approval check"]
  D --> E(["END"])
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### Interrupt and PostgreSQL resume

Read state and stream resume extract interrupt information either from LangGraph state or streamed events. Resume reuses the owner-scoped thread and re-enters the interrupted node with Command(resume=...).

[Mermaid](diagrams/checkpoint-resume.mmd) · [SVG](diagrams/checkpoint-resume.svg) · [workflow.py L314](../../../02-content-agent/app/api/v1/workflow.py#L314) · [workflow.py L779](../../../02-content-agent/app/api/v1/workflow.py#L779) · [utils.py L24](../../../02-content-agent/app/graph/utils.py#L24)

![Interrupt and PostgreSQL resume](diagrams/checkpoint-resume.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
sequenceDiagram
  actor U as Editor
  participant API as 02 FastAPI
  participant L as LangGraph
  participant PG as AsyncPostgresSaver
  U->>API: Start with topic_direction
  API->>L: ainvoke with owner-prefixed thread_id
  L->>PG: Persist graph and interrupt state
  L-->>API: Topic or draft review interrupt
  API-->>U: thread_id and interrupt details
  U->>API: Resume thread and send choice or feedback
  API->>API: Check thread and supported action
  API->>PG: Load state for same thread_id
  alt Valid pending interrupt
    API->>L: Command with resume value
    L->>L: Resume selection or route review decision
    L->>PG: Persist resulting checkpoint
    L-->>U: Updated state or SSE events
  else Invalid owner or action
    API-->>U: Reject resume
  end
```

</details>

</details>

## Roles and stack

operators, editors and asset reviewers. Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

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
