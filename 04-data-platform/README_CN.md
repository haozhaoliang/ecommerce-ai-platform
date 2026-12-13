# 04 Data Platform / AI 数据中台

[部署](../docs/deployment/LOCAL_DEVELOPMENT.md) · [数据契约](../docs/public/DATA_MODEL.md) · [验收](../docs/public/VERIFICATION.md)

## 业务与架构 / Business flow

04 为客服和考核准备可信资料，复用共享 FastAPI 后端、SQLAlchemy 和 PostgreSQL/pgvector。React/TypeScript 管理页可处理清洗、暂存、商品知识、学员和训练数据相关工作。核心商品链路从 05 接单，审核正文、批准、发布、撤回。学员与名单处理是独立功能。

04 separates preparation and review from publication. For video-derived records, the reviewer writes or verifies customer-facing text before approval. A playable file and its provenance are retained as source evidence.

| 源码 | 关键职责 |
| --- | --- |
| [Knowledge review UI](frontend/src/components/KnowledgeReviewView.tsx) | 商品知识正文、审核与发布交互 |
| [commerce_flow.py](../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) | 文档入库、列表、审核、发布、撤回、快照与搜索 |
| [commerce_flow models](../shared/ai-sale-suite/backend/app/models/commerce_flow.py) | `KnowledgeDocument`、来源引用、状态和版本 |
| [embedding](../shared/ai-sale-suite/backend/app/services/commerce_embedding.py), [reranker](../shared/ai-sale-suite/backend/app/services/commerce_reranker.py) | 商品知识检索适配，和 01 本地索引分开 |
| [ETL](../shared/ai-sale-suite/backend/app/services/etl.py), [distiller](../shared/ai-sale-suite/backend/app/services/rag_distiller.py) | 数据整理、提炼内容，产物仍需审核 |

输入为商品、可选 SKU、正文与来源。输出为受状态约束的文档和已发布知识版本。通过 `/api/commerce-flow/documents` 管理文档，只有已发布且已验证的记录进入 `/api/commerce-flow/knowledge/snapshot`。拒绝、撤回和缺正文都应按后端约束处理。使用 `knowledge.review` 等服务端权限，拒绝未授权访问。

## 启动与验收 / Run and evidence

优先从[隔离演示](../README_CN.md#首次体验)打开「商品知识审核」。手动启动时，按[共享后端配置](../docs/deployment/LOCAL_DEVELOPMENT.md)准备 8004，再从本模块 `frontend` 运行 `npm ci`、`npm run dev`，通过前端导航进入知识列表。历史浏览器证据覆盖批准、发布和撤回，早期真实验收验证过合成名单 VLM 与知识提炼。公开演示不随附真实聊天库或客户数据。旧数据库缺字段需按仓库迁移升级，不能仅靠重启服务。

For a standalone walkthrough, start 04 with the shared backend, open the knowledge-review queue and compare pending, approved and published states. The trusted snapshot is a read-only response and requires `knowledge.public`. The backend checks that usable text exists before a video-derived entry can be approved or published. A verified article can be withdrawn without deleting the source record. Older databases need their migrations before the UI can read the current schema.
