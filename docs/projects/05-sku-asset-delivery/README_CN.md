# 企业数字素材管理与交付系统

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../05-ai-asset-center/README_CN.md)

多个业务入口重复重试时不能产生多套素材，文件与 SKU、审核状态及来源需可核对。

## 角色与技术栈

运营、视频剪辑及素材审核员. React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

用 03 已完成任务交付合成 MP4，查看 pending/draft 收据，下载比较摘要；审批后可送 04。

![企业数字素材管理与交付系统 running example](../../screenshots/05-clip-asset-review.png)

## 架构与业务流程

```mermaid
flowchart LR
    N0["Scoped delivery and SKU"] -->|"request"| N1["Shared asset receiver"]
    N1["Shared asset receiver"] -->|"validation"| N2["Receipt and digest check"]
    N2["Receipt and digest check"] -->|"dispatch"| N3["Storage and approval"]
```

```mermaid
flowchart LR
    N0["源任务 / Source task"] -->|"input"| N1["收据校验 / Receipt gate"]
    N1["收据校验 / Receipt gate"] -->|"state"| N2["素材审核 / Asset review"]
    N2["素材审核 / Asset review"] -->|"result"| N3["知识待审 / Knowledge queue"]
```

## 代码与契约

[`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) · [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py)

generated 与 clips 接收交付；回执记录 SKU、版本、摘要、素材 ID 和审核状态；submit-knowledge 创建 04 待审。

## 工程难点

- **稳定键**。视频键由任务、切片序号和 SKU 派生，用于识别业务投递。
- **内容摘要**。摘要使用实际 MP4 字节，区别相同业务键下的不同内容。
- **回执**。回执持久化交付版本、SKU、来源和素材引用。
- **本地存储**。本地测试用可写目录；配置不可用时接收接口拒绝。

- **网络重试重复交付**。同键同文件复用原收据，同键异内容 409。
- **存储缺失导致 503**。用明确错误避免出现只有治理记录而无可用文件的半成功。

## 证据范围与贡献

历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。

ai-sale-course-main。保留原素材和存储功能，平台扩展跨入口收据、幂等、服务身份及 04 送审。

同标识异内容 409；空文件与存储不可用受接口校验；素材批准后仍需知识正文审核。
