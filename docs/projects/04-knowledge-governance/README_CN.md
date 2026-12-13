# 企业商品知识治理与发布平台

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../04-data-platform/README_CN.md)

商品说明和来源可能混杂。必须审核经核对的正文，发布、撤回均应及时影响客服和考核消费。

## 角色与技术栈

数据管理员、知识审核员、客服和考核消费者. React, FastAPI, SQLAlchemy, PostgreSQL, pgvector.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

启动 04 和共享后端，从 05 接收合成资料，补正文、批准、发布，再查看 01 引用或执行撤回。

![企业商品知识治理与发布平台 running example](../../screenshots/04-knowledge-publication.png)

## 架构与业务流程

```mermaid
flowchart LR
    N0["Review request and role"] -->|"request"| N1["Shared governance API"]
    N1["Shared governance API"] -->|"validation"| N2["Knowledge document"]
    N2["Knowledge document"] -->|"dispatch"| N3["Verified snapshot"]
```

```mermaid
flowchart LR
    N0["待审资料 / Pending document"] -->|"input"| N1["正文审核 / Text review"]
    N1["正文审核 / Text review"] -->|"state"| N2["发布与快照 / Publish and snapshot"]
    N2["发布与快照 / Publish and snapshot"] -->|"result"| N3["撤回 / Withdrawal"]
```

## 代码与契约

[`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) · [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py)

documents/review、publish、withdraw；GET /api/commerce-flow/knowledge/snapshot 返回 complete 与 documents。

## 工程难点

- **来源和正文**。交付标识和视频元数据可追溯，独立正文决定客服可用内容。
- **知识生命周期**。pending、approved、published 和 withdrawn 由服务端约束。
- **版本**。知识发布模型维护 ID 和版本，消费侧以版本核对引用。
- **权限**。knowledge.public 门控可信快照，知识审核权限独立。

- **素材元数据容易被误当成客服知识**。发布前验证可独立用于回答的正文，原来源与版本继续保留。
- **撤回后客服可能沿用历史快照**。共享快照排除撤回记录，消费方同步失败不能引用旧证据。

## 证据范围与贡献

已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。

ai-sale-course-main 与共享前端。平台扩展 SKU 关联、发布快照、撤回验证与前端入口。

空正文不能发布；未审批、拒绝和撤回都不进入可信快照；缺迁移要按 SQL 版本升级。
