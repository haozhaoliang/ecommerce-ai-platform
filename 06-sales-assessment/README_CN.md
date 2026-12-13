# 06 Sales Assessment / AI 销售考核

[部署](../docs/deployment/LOCAL_DEVELOPMENT.md) · [权限](../docs/security/RBAC_PERMISSION_MATRIX.md) · [验收](../docs/public/VERIFICATION.md)

## 业务与流程 / Workflow

培训负责人按商品出题，并在批准前核对题干、选项、答案或评分要点、已保存的知识来源。考生作答与审核员预览是分开的操作，AI 评判与人工结论分别保存。React/TypeScript 前端使用共享 FastAPI 和 PostgreSQL 后端。

| 源码 | 关键职责 |
| --- | --- |
| [QuizView.tsx](frontend/src/components/QuizView.tsx) | 出题、复核入口和页面状态 |
| [quiz router](../shared/ai-sale-suite/backend/app/routers/quiz.py) | `POST /api/quiz/generate`、`GET /api/quiz/{quiz_id}`、审核、开考和作答接口 |
| [quiz service](../shared/ai-sale-suite/backend/app/services/quiz.py) | 真实评估适配、草稿与评分辅助 |
| [quiz migration](../infrastructure/postgres/migrations/0008_stage10_quiz_source_review.sql) | 来源、生成模式和审核状态字段 |
| [preview regression](../tests/test_quiz_preview_permissions.py) | 待复核详情、考生隔离和历史字段缺失 |

商品知识出题接收商品编码和题数，使用已发布、已验证知识并保存引用标识和版本。返回草稿与 `pending_review` 状态。复核人有权在批准前查看答案及来源，考生不能通过此入口预览或提前开考。历史记录缺失来源会按缺失显示。服务端检查试卷审核状态和作答归属。

Use the [isolated demo](../README.md#quickstart) and create one question from the published synthetic product. `QUIZ_OFFLINE_MODE=1` selects template generation and avoids chat calls. The browser run checked draft source preview and candidate exclusion. Earlier real generation saved one source-linked draft. A separate historical synthetic case exercised AI grading and human review. This is limited workflow evidence. No claim of grading accuracy over a representative dataset is made.

独立启动时先准备共享后端，再从本模块 `frontend` 运行 `npm ci`、`npm run dev`，打开 3006 的考核入口。生产或真实评分需独立配置与评估。

The generation contract accepts the category, product code and question count. It saves question and knowledge snapshots in the draft. Reviewer access controls the detailed preview. The candidate start endpoint checks approval separately, and attempt read/write checks the owner. An older quiz can lack provenance fields. The UI flags missing source information and retains the stored questions.
