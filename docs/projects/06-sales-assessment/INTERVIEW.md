# Interview guide / AI 销售培训与智能考核系统

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

题目应该来自已发布知识，并在允许考生开考之前供审核人核对参考答案。 ai-sale-course-main。保留共享考核功能；平台扩展商品知识来源、审核状态与待复核预览。 离线浏览器验证草稿与考生排除，历史真实单题保存含来源。另有历史 AI 评分和人工复核样本。

## 3 分钟项目介绍

按角色（培训负责人、审核员、考生）、实际运行路径、一个可重现异常和验证证据展开。发布一条合成商品知识，生成一题并核对知识来源，再切换考生确认看不到待复核内容。 复盘 待复核列表不能预览题目 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#reviewer-preview-and-candidate-start)。以 POST /api/quiz/generate、GET /api/quiz/{id}、review、start、attempt submit/ai-grade/human-review。 为入口，沿着 [`quiz.py`](../../../shared/ai-sale-suite/backend/app/routers/quiz.py) · [`quiz.py`](../../../shared/ai-sale-suite/backend/app/services/quiz.py) · [`QuizPreview.tsx`](../../../06-sales-assessment/frontend/src/components/QuizPreview.tsx) · [`0008_stage10_quiz_source_review.sql`](../../../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) · [`test_quiz_preview_permissions.py`](../../../tests/test_quiz_preview_permissions.py) 说明代码责任、状态门禁及降级。最后交代 历史来源字段缺失如实显示；考生无复核预览，待复核记录不可提前开考；AI 分数和人工结论分开。

## 20 道实现与验证题

### 1. 出题范围的实现和边界是什么？

商品知识出题要求有效商品编码，来源为已发布可信知识。 建议沿 [`quiz.py`](../../../shared/ai-sale-suite/backend/app/routers/quiz.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「出题范围」的验收或反例？

没有合格来源应怎么响应？ 记录输入、所走分支及实际状态。商品知识出题要求有效商品编码，来源为已发布可信知识。

### 3. 来源粒度的实现和边界是什么？

保存的来源引用按试卷记录解读，不能据此声明每题都有独立证据。 建议沿 [`quiz.py`](../../../shared/ai-sale-suite/backend/app/services/quiz.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「来源粒度」的验收或反例？

解释怎样验证或扩展逐题绑定。 记录输入、所走分支及实际状态。保存的来源引用按试卷记录解读，不能据此声明每题都有独立证据。

### 5. 生成模式的实现和边界是什么？

离线模板和 LLM 来源、模式分别记账。 建议沿 [`QuizPreview.tsx`](../../../06-sales-assessment/frontend/src/components/QuizPreview.tsx) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「生成模式」的验收或反例？

历史 real 与本轮 offline 如何区别？ 记录输入、所走分支及实际状态。离线模板和 LLM 来源、模式分别记账。

### 7. 审核状态的实现和边界是什么？

新题先草稿，只有批准后才能进入考生路径。 建议沿 [`0008_stage10_quiz_source_review.sql`](../../../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「审核状态」的验收或反例？

对 pending_review 调 start 应拒绝。 记录输入、所走分支及实际状态。新题先草稿，只有批准后才能进入考生路径。

### 9. 审核预览的实现和边界是什么？

审核员可在批准前看到题干、答案和已有来源。 建议沿 [`test_quiz_preview_permissions.py`](../../../tests/test_quiz_preview_permissions.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「审核预览」的验收或反例？

考生调用相同详情的结果有何不同？ 记录输入、所走分支及实际状态。审核员可在批准前看到题干、答案和已有来源。

### 11. 作答归属的实现和边界是什么？

保存 attempt owner 并限制跨账号读取和写入。 建议沿 [`quiz.py`](../../../shared/ai-sale-suite/backend/app/routers/quiz.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「作答归属」的验收或反例？

为什么隐藏按钮不足以保护答案？ 记录输入、所走分支及实际状态。保存 attempt owner 并限制跨账号读取和写入。

### 13. 评分口径的实现和边界是什么？

模型作为辅助评判，人工可以另行复核。 建议沿 [`quiz.py`](../../../shared/ai-sale-suite/backend/app/services/quiz.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「评分口径」的验收或反例？

少量合成题不能推断总体一致性。 记录输入、所走分支及实际状态。模型作为辅助评判，人工可以另行复核。

### 15. 异常状态的实现和边界是什么？

答案提交需要完整题号与合法状态。 建议沿 [`QuizPreview.tsx`](../../../06-sales-assessment/frontend/src/components/QuizPreview.tsx) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「异常状态」的验收或反例？

半提交内容不能直接进入评分。 记录输入、所走分支及实际状态。答案提交需要完整题号与合法状态。

### 17. 迁移的实现和边界是什么？

quiz 来源和审核字段由既有迁移定义。 建议沿 [`0008_stage10_quiz_source_review.sql`](../../../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「迁移」的验收或反例？

环境缺 review_status 时为什么优先迁移？ 记录输入、所走分支及实际状态。quiz 来源和审核字段由既有迁移定义。

### 19. 旧记录的实现和边界是什么？

缺少字段对应“缺失”展示，不补造来源。 建议沿 [`test_quiz_preview_permissions.py`](../../../tests/test_quiz_preview_permissions.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「旧记录」的验收或反例？

历史试卷只提供已有内容。 记录输入、所走分支及实际状态。缺少字段对应“缺失”展示，不补造来源。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

UI :3006; shared backend :8004; schema migrations; approved synthetic knowledge and role identities. 发布一条合成商品知识，生成一题并核对知识来源，再切换考生确认看不到待复核内容。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

审核员可在批准前看到题干、答案和已有来源。 POST /api/quiz/generate、GET /api/quiz/{id}、review、start、attempt submit/ai-grade/human-review。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

保存的来源引用按试卷记录解读，不能据此声明每题都有独立证据。 答案提交需要完整题号与合法状态。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

历史来源字段缺失如实显示；考生无复核预览，待复核记录不可提前开考；AI 分数和人工结论分开。 quiz 来源和审核字段由既有迁移定义。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

为什么隐藏按钮不足以保护答案？ 离线浏览器验证草稿与考生排除，历史真实单题保存含来源。另有历史 AI 评分和人工复核样本。

## 5 道故障及决策追问

### 26. 如何复盘「待复核列表不能预览题目」？

在待复核行增加受权限控制的试卷预览，考生仍不得开考或访问答案。 可核对 QuizPreview.tsx；test_quiz_preview_permissions.py。 历史试卷可能没有来源字段。

### 27. 如何复盘「需要按审核知识生成试卷」？

记录发布来源和生成模式，真实模型仅生成草稿。 可核对 quiz.py；历史真实 1 题与离线复验。 无代表性评分准确率结论。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

UI :3006; shared backend :8004; schema migrations; approved synthetic knowledge and role identities. 接着核对契约与身份。POST /api/quiz/generate、GET /api/quiz/{id}、review、start、attempt submit/ai-grade/human-review。

### 29. 如何向面试官解释截图与真实调用证据的范围？

离线浏览器验证草稿与考生排除，历史真实单题保存含来源。另有历史 AI 评分和人工复核样本。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

历史来源字段缺失如实显示；考生无复核预览，待复核记录不可提前开考；AI 分数和人工结论分开。 历史试卷只提供已有内容。

## 容易受到质疑的内容和补强建议

离线浏览器验证草稿与考生排除，历史真实单题保存含来源。另有历史 AI 评分和人工复核样本。 复习「作答归属」的对照实验与「需要按审核知识生成试卷」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

来源保存在试卷级别。服务端分别保护复核预览和开考，尚未验证代表性评分准确率。

Provenance is quiz-level. Protected review and start paths are separate; representative grading accuracy remains unevaluated.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
