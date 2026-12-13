# Architecture and technical deep dive / AI 销售培训与智能考核系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

题目应该来自已发布知识，并在允许考生开考之前供审核人核对参考答案。 Sales teams need source-linked draft questions, reviewer-only answer previews and a separate candidate lifecycle.

## Runtime and contracts

React, FastAPI, PostgreSQL, Pydantic, optional chat assessment. UI :3006; shared backend :8004; schema migrations; approved synthetic knowledge and role identities.. POST /api/quiz/generate、GET /api/quiz/{id}、review、start、attempt submit/ai-grade/human-review。

[`quiz.py`](../../../shared/ai-sale-suite/backend/app/routers/quiz.py) · [`quiz.py`](../../../shared/ai-sale-suite/backend/app/services/quiz.py) · [`QuizPreview.tsx`](../../../06-sales-assessment/frontend/src/components/QuizPreview.tsx) · [`0008_stage10_quiz_source_review.sql`](../../../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) · [`test_quiz_preview_permissions.py`](../../../tests/test_quiz_preview_permissions.py)

## Architecture

```mermaid
flowchart LR
    N0["Product or assessment request"] -->|"request"| N1["Assessment API"]
    N1["Assessment API"] -->|"validation"| N2["Source and status checks"]
    N2["Source and status checks"] -->|"dispatch"| N3["Quiz / attempt records"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["发布知识 / Published sources"] -->|"input"| N1["生成草稿 / Draft generation"]
    N1["生成草稿 / Draft generation"] -->|"state"| N2["人工复核 / Human review"]
    N2["人工复核 / Human review"] -->|"result"| N3["考生作答 / Candidate attempt"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Product or assessment request
    participant K as Assessment API
    participant G as Source and status checks
    participant S as Quiz / attempt records
    C->>K: Submit
    K->>G: Require approved quiz for start
    alt Eligible
        G-->>K: Validated state
        K->>S: Respect attempt ownership
        S-->>K: Result or reference
        K-->>C: Draft, preview or attempt
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Product or assessment request" as Input
    state "Assessment API" as Check
    state "Source and status checks" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Work --> Check: Human review
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

历史来源字段缺失如实显示；考生无复核预览，待复核记录不可提前开考；AI 分数和人工结论分开。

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
