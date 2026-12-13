# Architecture and technical deep dive / 企业数字素材管理与交付系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

多个业务入口重复重试时不能产生多套素材，文件与 SKU、审核状态及来源需可核对。 Asset ingestion must tolerate repeated transfers and keep the stored bytes, SKU and source task independently verifiable.

## Runtime and contracts

React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage. UI :3005; shared API :8004; PostgreSQL; writable local or configured object storage.. generated 与 clips 接收交付；回执记录 SKU、版本、摘要、素材 ID 和审核状态；submit-knowledge 创建 04 待审。

[`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) · [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py)

## Architecture

```mermaid
flowchart LR
    N0["Scoped delivery and SKU"] -->|"request"| N1["Shared asset receiver"]
    N1["Shared asset receiver"] -->|"validation"| N2["Receipt and digest check"]
    N2["Receipt and digest check"] -->|"dispatch"| N3["Storage and approval"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["源任务 / Source task"] -->|"input"| N1["收据校验 / Receipt gate"]
    N1["收据校验 / Receipt gate"] -->|"state"| N2["素材审核 / Asset review"]
    N2["素材审核 / Asset review"] -->|"result"| N3["知识待审 / Knowledge queue"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Scoped delivery and SKU
    participant K as Shared asset receiver
    participant G as Receipt and digest check
    participant S as Storage and approval
    C->>K: Submit
    K->>G: Check stable key and SHA-256
    alt Eligible
        G-->>K: Validated state
        K->>S: Store bytes and status
        S-->>K: Result or reference
        K-->>C: Receipt or specific rejection
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Scoped delivery and SKU" as Input
    state "Shared asset receiver" as Check
    state "Receipt and digest check" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Work --> Check: Idempotent replay
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

同标识异内容 409；空文件与存储不可用受接口校验；素材批准后仍需知识正文审核。

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 稳定键 | 视频键由任务、切片序号和 SKU 派生，用于识别业务投递。 | 为什么不能只用文件名作为键？ |
| 本地存储 | 本地测试用可写目录；配置不可用时接收接口拒绝。 | 从 503 区分共享后端存活与存储配置。 |
| 真实下载 | 确认下载内容，而非只检查回执文字。 | 用 SHA-256 验证两端字节。 |

## Technical Deep Dive

### 稳定键

视频键由任务、切片序号和 SKU 派生，用于识别业务投递。

讨论与验证。为什么不能只用文件名作为键？

### 内容摘要

摘要使用实际 MP4 字节，区别相同业务键下的不同内容。

讨论与验证。改变字节和保持文件名时返回什么？

### 回执

回执持久化交付版本、SKU、来源和素材引用。

讨论与验证。说明检测重复后返回何种结果。

### 本地存储

本地测试用可写目录；配置不可用时接收接口拒绝。

讨论与验证。从 503 区分共享后端存活与存储配置。

### 事务失败

文件写入与数据库记录有明确异常清理边界。

讨论与验证。用历史故障注入区分文件写失败和数据库失败。

### 权限

03 写文件和登记权限与运营文本服务独立。

讨论与验证。解释为什么 02 身份不能冒充视频服务。

### 真实下载

确认下载内容，而非只检查回执文字。

讨论与验证。用 SHA-256 验证两端字节。

### 治理状态

素材审核通过与发布可信知识是两次判定。

讨论与验证。操作 05 审核然后检查 04 仍待审。

### 来源元数据

切片计划、源任务和摘要保持可追溯。

讨论与验证。缺知识正文时解释为何不能凭元数据回答商品问题。

### 远端存储

本地成功只覆盖当前存储方案。

讨论与验证。说明对象存储部署需要验证的凭证、策略和故障回收。

## Engineering cases / 工程案例

### 网络重试重复交付

- 实现。同键同文件复用原收据，同键异内容 409。
- 证据。asset_governance.py；test_stage5_clip_delivery.py。
- 限制。不保证跨存储提供商的行为一致。

### 存储缺失导致 503

- 实现。用明确错误避免出现只有治理记录而无可用文件的半成功。
- 证据。05 历史本地存储复测及 MP4 下载。
- 限制。真实对象存储接入需要目标环境验收。

## Evidence and implementation limits

历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。 Earlier synthetic checks verified download integrity, replay, conflicting-byte rejection and review gating.

ai-sale-course-main。保留原素材和存储功能，平台扩展跨入口收据、幂等、服务身份及 04 送审。 Reused ai-sale storage and materials code. Added platform-specific receipts, scoped delivery and the review handoff.
