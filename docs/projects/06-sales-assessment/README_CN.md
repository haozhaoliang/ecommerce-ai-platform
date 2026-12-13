# AI 销售培训与智能考核系统

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../06-sales-assessment/README_CN.md)

题目应该来自已发布知识，并在允许考生开考之前供审核人核对参考答案。

## 角色与技术栈

培训负责人、审核员、考生. React, FastAPI, PostgreSQL, Pydantic, optional chat assessment.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

发布一条合成商品知识，生成一题并核对知识来源，再切换考生确认看不到待复核内容。

![AI 销售培训与智能考核系统 running example](../../screenshots/06-assessment-draft.png)

## 架构与业务流程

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
