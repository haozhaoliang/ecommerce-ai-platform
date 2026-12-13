# AI Sales Training and Assessment

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/06-sales-assessment/)

![reviewer and candidate](../../portfolio/artwork/06-overview-en.svg)

Source references are quiz-level. Candidate access is enforced by the detail and start endpoints.

[Offline synthetic quiz · draft pending review](../../screenshots/06-assessment-draft.png)

### Use case and design

- **Target users** · Sales trainers, quiz reviewers and candidates
- **Business problem** · Drafts need approved knowledge. Candidate access must hide answer keys. Model grading and human decisions need separate records.
- **Engineering approach** · Select verified knowledge and retain quiz-level sources. Check preview, start and grading permissions separately.

**How to reproduce this workflow** · Generate one offline question. Review the source and answer key, then use the candidate role to check the start restriction.

**Engineering contribution** · Added published source linkage, draft review state and permission-checked previews.

**Recorded engineering results** · Offline browser evidence covers draft creation, source preview and candidate access. An earlier authorized run saved a real-generated question pending review.

**Known limits** · The capture verifies the review gate in offline mode. Grading accuracy and consistency have no representative benchmark.

#### What each technology does

| Technology | Role in project 06 |
| --- | --- |
| [FastAPI / Shared PostgreSQL](../../../docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | Use the shared knowledge layer for cited quiz drafts and persist quizzes and attempts. |
| [Structured JSON / Prompt](../../../docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | Configured Provider output is parsed as JSON. Offline mode uses an explicit template. |
| [Source References](../../../docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | Retain quiz-level source references for authorized reviewer preview. |
| [RBAC / Candidate Boundary](../../../docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | Enforce separate detail and start checks. Filter candidate fields and block unapproved starts. |
| [LLM Grading / Human Review](../../../docs/projects/06-sales-assessment/diagrams/grading-evidence.mmd) | AI grading is optional. Human review is independent and stores a separate result. |

![Knowledge-grounded generation and review](../../portfolio/artwork/06-generation-en.svg)

![Reviewer and candidate access boundaries](../../portfolio/artwork/06-roles-en.svg)
<!-- /portfolio -->

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../06-sales-assessment/README_CN.md)

Sales teams need source-linked draft questions, reviewer-only answer previews and a separate candidate lifecycle.

## Shortest demo

Generate one question from published synthetic knowledge; compare the reviewer preview and candidate permissions.

![AI Sales Training and Assessment running example](../../screenshots/06-assessment-draft.png)

## Technical architecture and execution

<details>
<summary>Open the original figures and Mermaid source</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### Source-constrained quiz generation

Generation saves quiz-level source_refs from published verified articles, not a reference per question. Offline templates are explicit. The real path parses the model response as JSON and has its own configuration and failure states.

[Mermaid](diagrams/grounded-generation.mmd) · [SVG](diagrams/grounded-generation.svg) · [quiz.py L89](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L89) · [quiz.py L42](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L42) · [quiz.py L118](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L118) · [chat.py L360](../../../shared/ai-sale-suite/backend/app/models/chat.py#L360)

![Source-constrained quiz generation](diagrams/grounded-generation.svg)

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
  U["Reviewer · POST /api/quiz/generate<br/>category, count, product_code"] --> ACL{"assessment permission and valid product?"}
  ACL -->|rejected| ERR["401 / 403 / 404 / 422"]:::error
  ACL -->|valid| Q["Select KnowledgeArticle<br/>published + verified + category/Product scope"]
  Q --> TRUST{"Any trusted source?"}
  TRUST -->|no| EMPTY["422 · no ungrounded draft"]:::error
  TRUST -->|yes| MODE{"quiz_offline_mode"}
  MODE -->|yes| TEMPLATE["Deterministic template"]
  MODE -->|no| CHAT["Configured chat provider<br/>reference answer and JSON question array"]:::llm
  CHAT -->|"invalid or failed"| E["Generation failure"]:::error
  CHAT --> DB
  TEMPLATE --> DB[("Quiz, pending_review<br/>questions, source_refs and generation_mode")]:::data
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### Reviewer preview and candidate start

Server-side gates are checked on detail and start. A candidate receives filtered question fields and cannot start pending or rejected quizzes. Legacy records with null review_status retain compatibility.

[Mermaid](diagrams/preview-and-start.mmd) · [SVG](diagrams/preview-and-start.svg) · [quiz.py L82](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L82) · [quiz.py L227](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L227) · [quiz.py L271](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L271) · [test_quiz_preview_permissions.py](../../../tests/test_quiz_preview_permissions.py)

![Reviewer preview and candidate start](diagrams/preview-and-start.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
sequenceDiagram
  actor R as Reviewer
  actor S as Candidate
  participant Q as Quiz API
  participant D as Shared PostgreSQL
  R->>Q: GET /api/quiz/{id}
  Q->>D: Read quiz and check review privilege
  Q-->>R: Full preview and available source refs
  R->>Q: POST review with approve or reject
  Q->>D: Store review outcome and actor
  S->>Q: GET quiz detail or POST start
  alt Pending or rejected
    Q-->>S: 403 preview or 409 start
  else Candidate can access
    Q-->>S: Filtered questions, no answer key
    opt Start
      Q->>D: Create answering attempt with owner
    end
  end
```

</details>

### Quiz review and grading lifecycles

AI scoring is an optional configured call based on reference answers and a prompt rubric. Human review may act on submitted answers directly and writes independent fields. Representative accuracy and consistency have not been measured.

[Mermaid](diagrams/assessment-lifecycle.mmd) · [SVG](diagrams/assessment-lifecycle.svg) · [quiz.py L158](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L158) · [quiz.py L300](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L300) · [quiz.py L330](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L330) · [quiz.py L372](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L372) · [quiz.py L200](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L200)

![Quiz review and grading lifecycles](diagrams/assessment-lifecycle.svg)

<details>
<summary>View native Mermaid</summary>

```mermaid
stateDiagram-v2
  state Quiz {
    [*] --> pending_review: new quiz
    pending_review --> approved: review approves
    pending_review --> rejected: review rejects
    rejected --> approved: later approval
  }
  approved --> answering: authorized candidate starts
  state Attempt {
    answering --> submitted: complete nonduplicate answers
    submitted --> ai_graded: configured LLM grading parses JSON
    submitted --> human_reviewed: human review without LLM
    ai_graded --> human_reviewed: store separate human outcome
    human_reviewed --> human_reviewed: authorized correction
  }
  note right of ai_graded
    LLM errors leave the score unsaved.
    Attempt access is owner or permitted reviewer.
  end note
```

</details>

</details>

## Roles and stack

training owners, reviewers and sales learners. React, FastAPI, PostgreSQL, Pydantic, optional chat assessment.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Code and contracts

[`quiz.py`](../../../shared/ai-sale-suite/backend/app/routers/quiz.py) · [`quiz.py`](../../../shared/ai-sale-suite/backend/app/services/quiz.py) · [`QuizPreview.tsx`](../../../06-sales-assessment/frontend/src/components/QuizPreview.tsx) · [`0008_stage10_quiz_source_review.sql`](../../../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) · [`test_quiz_preview_permissions.py`](../../../tests/test_quiz_preview_permissions.py)

UI :3006; shared backend :8004; schema migrations; approved synthetic knowledge and role identities.

## Engineering trade-offs

- Filter verified product knowledge
- Offline template or configured model
- Reviewer sees protected preview
- Approval and ownership checks

- Offline template or configured model.
- Approval and ownership checks.

## Evidence and contributions

Offline browser evidence covers reviewer and candidate isolation. Earlier real generation saved one source-linked draft.

Reused the recorded assessment baseline. Added published source linkage, draft review and permission-checked previews.

See the architecture dossier for failure boundaries, alternatives and supporting code.
