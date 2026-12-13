# AI Sales Training and Assessment

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../06-sales-assessment/README_CN.md)

Sales teams need source-linked draft questions, reviewer-only answer previews and a separate candidate lifecycle.

## Roles and stack

training owners, reviewers and sales learners. React, FastAPI, PostgreSQL, Pydantic, optional chat assessment.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Generate one question from published synthetic knowledge; compare the reviewer preview and candidate permissions.

![AI Sales Training and Assessment running example](../../screenshots/06-assessment-draft.png)

## Architecture and workflow

```mermaid
flowchart LR
    N0["Product or assessment request"] -->|"request"| N1["Assessment API"]
    N1["Assessment API"] -->|"validation"| N2["Source and status checks"]
    N2["Source and status checks"] -->|"dispatch"| N3["Quiz / attempt records"]
```

```mermaid
flowchart LR
    N0["发布知识 / Published sources"] -->|"input"| N1["生成草稿 / Draft generation"]
    N1["生成草稿 / Draft generation"] -->|"state"| N2["人工复核 / Human review"]
    N2["人工复核 / Human review"] -->|"result"| N3["考生作答 / Candidate attempt"]
```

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
