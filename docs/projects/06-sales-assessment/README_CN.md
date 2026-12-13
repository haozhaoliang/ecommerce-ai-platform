# AI 销售培训与智能考核系统

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/06-sales-assessment/)

![审核员与考生双视角](../../portfolio/artwork/06-overview-zh.svg)

来源记录属于试卷级。详情和开考接口分别约束考生权限。

[离线合成试卷 · 草稿待复核](../../screenshots/06-assessment-draft.png)

### 业务场景与设计

- **目标用户** · 销售培训负责人、出题复核人和考生
- **业务痛点** · 出题素材必须来自已发布知识，考生不能提前看到参考答案，模型评分与人工结论也需分开。
- **解决方案与选型** · 从共享数据层选择已验证知识并保存试卷级来源。独立校验预览、开考和评分权限。

**如何复现此流程** · 用合成商品生成一道离线题。复核员查看来源与参考答案，再换考生视角检查提前开考限制。

**个人工程贡献** · 扩展商品知识约束出题、复核状态和权限保护的试卷预览。

**已有工程验证** · 离线浏览器验收覆盖草稿、来源和考生权限。历史授权运行另验证保存一题真实生成的待复核试卷。

**已知限制** · 截图验证离线模式的复核关口。评分准确率和一致性暂无代表性基准。

#### 技术栈各负责什么

| 技术 | 在 06 中的职责 |
| --- | --- |
| [FastAPI / Shared PostgreSQL](../../../docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | 从共享已发布知识中准备有来源的试卷，保存试卷与作答。 |
| [Structured JSON / Prompt](../../../docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | 真实 Provider 按结构约束生成，离线模式使用明确选择的模板。 |
| [Source References](../../../docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | 来源保存到试卷层级，审核员在权限允许时可以预览已保存来源。 |
| [RBAC / Candidate Boundary](../../../docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | 详情和开考分别校验。考生可见题目经过裁剪，待审或拒绝时不能开始。 |
| [LLM Grading / Human Review](../../../docs/projects/06-sales-assessment/diagrams/grading-evidence.mmd) | 模型评分为可配置能力，人工可独立复核，结果保存到独立字段。 |

![从知识约束出题到人工复核](../../portfolio/artwork/06-generation-zh.svg)

![审核员和考生的两条权限路径](../../portfolio/artwork/06-roles-zh.svg)
<!-- /portfolio -->

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../06-sales-assessment/README_CN.md)

题目应该来自已发布知识，并在允许考生开考之前供审核人核对参考答案。

## 最短操作路径

发布一条合成商品知识，生成一题并核对知识来源，再切换考生确认看不到待复核内容。

![AI 销售培训与智能考核系统 running example](../../screenshots/06-assessment-draft.png)

## 技术架构与执行机制

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### 已发布知识约束的试卷生成

生成路径保存已发布且已验证的试卷级来源，未逐题绑定。离线模式明确选模板。真实路径解析模型 JSON 输出并独立报告配置或生成失败。

[Mermaid](diagrams/grounded-generation.mmd) · [SVG](diagrams/grounded-generation.svg) · [quiz.py L89](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L89) · [quiz.py L42](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L42) · [quiz.py L118](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L118) · [chat.py L360](../../../shared/ai-sale-suite/backend/app/models/chat.py#L360)

![已发布知识约束的试卷生成](diagrams/grounded-generation.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

### 复核预览、答案隔离与开考权限

详情和开考接口各自做服务端检查。考生权限下只返回裁剪过的题目字段，待审或拒绝试卷不能开考。review_status=NULL 的历史记录保留既有兼容行为。

[Mermaid](diagrams/preview-and-start.mmd) · [SVG](diagrams/preview-and-start.svg) · [quiz.py L82](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L82) · [quiz.py L227](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L227) · [quiz.py L271](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L271) · [test_quiz_preview_permissions.py](../../../tests/test_quiz_preview_permissions.py)

![复核预览、答案隔离与开考权限](diagrams/preview-and-start.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

### 试卷审核与作答评分状态

AI 评判是可选 Provider 调用，使用参考答案和提示词评分规则。人工可直接复核已提交答案，写入独立评分字段。尚未评估有代表性的评分准确率和一致性。

[Mermaid](diagrams/assessment-lifecycle.mmd) · [SVG](diagrams/assessment-lifecycle.svg) · [quiz.py L158](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L158) · [quiz.py L300](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L300) · [quiz.py L330](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L330) · [quiz.py L372](../../../shared/ai-sale-suite/backend/app/routers/quiz.py#L372) · [quiz.py L200](../../../shared/ai-sale-suite/backend/app/services/quiz.py#L200)

![试卷审核与作答评分状态](diagrams/assessment-lifecycle.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

## 角色与技术栈

培训负责人、审核员、考生. React, FastAPI, PostgreSQL, Pydantic, optional chat assessment.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 代码与契约

[`quiz.py`](../../../shared/ai-sale-suite/backend/app/routers/quiz.py) · [`quiz.py`](../../../shared/ai-sale-suite/backend/app/services/quiz.py) · [`QuizPreview.tsx`](../../../06-sales-assessment/frontend/src/components/QuizPreview.tsx) · [`0008_stage10_quiz_source_review.sql`](../../../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) · [`test_quiz_preview_permissions.py`](../../../tests/test_quiz_preview_permissions.py)

POST /api/quiz/generate、GET /api/quiz/{id}、review、start、attempt submit/ai-grade/human-review。

## 工程难点

- **出题范围**。商品知识出题要求有效商品编码，来源为已发布可信知识。
- **来源粒度**。保存的来源引用按试卷记录解读，不能据此声明每题都有独立证据。
- **生成模式**。离线模板和 LLM 来源、模式分别记账。
- **审核状态**。新题先草稿，只有批准后才能进入考生路径。

- **待复核列表不能预览题目**。在待复核行增加受权限控制的试卷预览，考生仍不得开考或访问答案。
- **需要按审核知识生成试卷**。记录发布来源和生成模式，真实模型仅生成草稿。

## 证据范围与贡献

离线浏览器验证草稿与考生排除，历史真实单题保存含来源。另有历史 AI 评分和人工复核样本。

ai-sale-course-main。保留共享考核功能；平台扩展商品知识来源、审核状态与待复核预览。

历史来源字段缺失如实显示；考生无复核预览，待复核记录不可提前开考；AI 分数和人工结论分开。
