# Architecture and technical deep dive / AI 销售培训与智能考核系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

题目应该来自已发布知识，并在允许考生开考之前供审核人核对参考答案。 Sales teams need source-linked draft questions, reviewer-only answer previews and a separate candidate lifecycle.

## Runtime and contracts

React, FastAPI, PostgreSQL, Pydantic, optional chat assessment. UI :3006; shared backend :8004; schema migrations; approved synthetic knowledge and role identities.. POST /api/quiz/generate、GET /api/quiz/{id}、review、start、attempt submit/ai-grade/human-review。

[`quiz.py`](../../../shared/ai-sale-suite/backend/app/routers/quiz.py) · [`quiz.py`](../../../shared/ai-sale-suite/backend/app/services/quiz.py) · [`QuizPreview.tsx`](../../../06-sales-assessment/frontend/src/components/QuizPreview.tsx) · [`0008_stage10_quiz_source_review.sql`](../../../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) · [`test_quiz_preview_permissions.py`](../../../tests/test_quiz_preview_permissions.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### Source-constrained quiz generation

Generation saves quiz-level source_refs from published verified articles, not a reference per question. Offline templates are explicit. The real path parses the model response as JSON and has its own configuration and failure states.

生成路径保存已发布且已验证的试卷级来源，未逐题绑定。离线模式明确选模板。真实路径解析模型 JSON 输出并独立报告配置或生成失败。

[Mermaid](diagrams/grounded-generation.mmd) · [SVG](diagrams/grounded-generation.svg) · [quiz.py L89](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L89) · [quiz.py L42](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L42) · [quiz.py L118](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L118) · [chat.py L360](../../../shared/ai-sale-suite/backend/app/models/chat.py#L360)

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

### Reviewer preview and candidate start

Server-side gates are checked on detail and start. A candidate receives filtered question fields and cannot start pending or rejected quizzes. Legacy records with null review_status retain compatibility.

详情和开考接口各自做服务端检查。考生权限下只返回裁剪过的题目字段，待审或拒绝试卷不能开考。review_status=NULL 的历史记录保留既有兼容行为。

[Mermaid](diagrams/preview-and-start.mmd) · [SVG](diagrams/preview-and-start.svg) · [quiz.py L82](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L82) · [quiz.py L227](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L227) · [quiz.py L271](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L271) · [test_quiz_preview_permissions.py](../../../tests/test_quiz_preview_permissions.py)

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

### Quiz review and grading lifecycles

AI scoring is an optional configured call based on reference answers and a prompt rubric. Human review may act on submitted answers directly and writes independent fields. Representative accuracy and consistency have not been measured.

AI 评判是可选 Provider 调用，使用参考答案和提示词评分规则。人工可直接复核已提交答案，写入独立评分字段。尚未评估有代表性的评分准确率和一致性。

[Mermaid](diagrams/assessment-lifecycle.mmd) · [SVG](diagrams/assessment-lifecycle.svg) · [quiz.py L158](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L158) · [quiz.py L300](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L300) · [quiz.py L330](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L330) · [quiz.py L372](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L372) · [quiz.py L200](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L200)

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

### Rubric input, parser and human review

The server builds model input from questions, reference answers and the candidate’s answers, then stores parsed evaluations and an aggregate separately from human fields. This is a prompt rubric, with no calibrated independent judge claim.

服务端将题干、参考答案及考生答案组装后送评分 Provider，保存解析出的评判及总分。人工字段独立。现有提示词评分规则没有完成独立裁判校准。

[Mermaid](diagrams/grading-evidence.mmd) · [SVG](diagrams/grading-evidence.svg) · [quiz.py L200](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L200) · [quiz.py L330](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L330) · [quiz.py L372](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L372)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  A["Submitted attempt"] --> B{"Requested evaluation mode"}
  B -->|"AI grade: quiz.take + attempt access"| P["Map answers by question_id<br/>combine question and reference answer"]
  P --> L["Configured chat + prompt rubric<br/>per-question score and feedback"]:::llm
  L --> J{"Valid items and exact question ID coverage?"}
  J -->|"no"| ERR["Fail grading; preserve submitted state"]:::error
  J -->|"yes"| AI["Persist ai_evaluation_json / ai_total_score"]
  B -->|"assessment.review"| H["Reviewer supplies human_score and human_feedback"]:::control
  AI --> H
  H --> V[("human_reviewed · separate fields + audit")]:::data
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 出题范围 | 商品知识出题要求有效商品编码，来源为已发布可信知识。 | 没有合格来源应怎么响应？ |
| 审核状态 | 新题先草稿，只有批准后才能进入考生路径。 | 对 pending_review 调 start 应拒绝。 |
| 评分口径 | 模型作为辅助评判，人工可以另行复核。 | 少量合成题不能推断总体一致性。 |

## Technical Deep Dive

### 出题范围

商品知识出题要求有效商品编码，来源为已发布可信知识。

讨论与验证。没有合格来源应怎么响应？

### 来源粒度

保存的来源引用按试卷记录解读，不能据此声明每题都有独立证据。

讨论与验证。解释怎样验证或扩展逐题绑定。

### 生成模式

离线模板和 LLM 来源、模式分别记账。

讨论与验证。历史 real 与本轮 offline 如何区别？

### 审核状态

新题先草稿，只有批准后才能进入考生路径。

讨论与验证。对 pending_review 调 start 应拒绝。

### 审核预览

审核员可在批准前看到题干、答案和已有来源。

讨论与验证。考生调用相同详情的结果有何不同？

### 作答归属

保存 attempt owner 并限制跨账号读取和写入。

讨论与验证。为什么隐藏按钮不足以保护答案？

### 评分口径

模型作为辅助评判，人工可以另行复核。

讨论与验证。少量合成题不能推断总体一致性。

### 异常状态

答案提交需要完整题号与合法状态。

讨论与验证。半提交内容不能直接进入评分。

### 迁移

quiz 来源和审核字段由既有迁移定义。

讨论与验证。环境缺 review_status 时为什么优先迁移？

### 旧记录

缺少字段对应“缺失”展示，不补造来源。

讨论与验证。历史试卷只提供已有内容。

## Engineering cases / 工程案例

### 待复核列表不能预览题目

- 实现。在待复核行增加受权限控制的试卷预览，考生仍不得开考或访问答案。
- 证据。QuizPreview.tsx；test_quiz_preview_permissions.py。
- 限制。历史试卷可能没有来源字段。

### 需要按审核知识生成试卷

- 实现。记录发布来源和生成模式，真实模型仅生成草稿。
- 证据。quiz.py；历史真实 1 题与离线复验。
- 限制。无代表性评分准确率结论。

## Evidence and implementation limits

离线浏览器验证草稿与考生排除，历史真实单题保存含来源。另有历史 AI 评分和人工复核样本。 Offline browser evidence covers reviewer and candidate isolation. Earlier real generation saved one source-linked draft.

ai-sale-course-main。保留共享考核功能；平台扩展商品知识来源、审核状态与待复核预览。 Reused the recorded assessment baseline. Added published source linkage, draft review and permission-checked previews.
