# Architecture and technical deep dive / 企业商品知识治理与发布平台

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

商品说明和来源可能混杂。必须审核经核对的正文，发布、撤回均应及时影响客服和考核消费。 Teams need a traceable transition from a source asset to reviewed customer-facing knowledge and a revocable version.

## Runtime and contracts

React, FastAPI, SQLAlchemy, PostgreSQL, pgvector. UI :3004; shared :8004; PostgreSQL/pgvector; reviewed identity and migrations.. documents/review、publish、withdraw；GET /api/commerce-flow/knowledge/snapshot 返回 complete 与 documents。

[`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) · [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py)

## Architecture

```mermaid
flowchart LR
    N0["Review request and role"] -->|"request"| N1["Shared governance API"]
    N1["Shared governance API"] -->|"validation"| N2["Knowledge document"]
    N2["Knowledge document"] -->|"dispatch"| N3["Verified snapshot"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["待审资料 / Pending document"] -->|"input"| N1["正文审核 / Text review"]
    N1["正文审核 / Text review"] -->|"state"| N2["发布与快照 / Publish and snapshot"]
    N2["发布与快照 / Publish and snapshot"] -->|"result"| N3["撤回 / Withdrawal"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Review request and role
    participant K as Shared governance API
    participant G as Knowledge document
    participant S as Verified snapshot
    C->>K: Submit
    K->>G: Require approved text
    alt Eligible
        G-->>K: Validated state
        K->>S: Publish or withdraw
        S-->>K: Result or reference
        K-->>C: Publish version or block
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Review request and role" as Input
    state "Shared governance API" as Check
    state "Knowledge document" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Work --> Check: Review and resubmit
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

空正文不能发布；未审批、拒绝和撤回都不进入可信快照；缺迁移要按 SQL 版本升级。

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 来源和正文 | 交付标识和视频元数据可追溯，独立正文决定客服可用内容。 | 拿只有 MP4 摘要的记录测试批准。 |
| 权限 | knowledge.public 门控可信快照，知识审核权限独立。 | 比较匿名、审核用户和消费身份。 |
| 去重 | 兼容旧资料的可空幂等键用于防重复导入。 | 核对迁移、ORM 和旧数据。 |

## Technical Deep Dive

### 来源和正文

交付标识和视频元数据可追溯，独立正文决定客服可用内容。

讨论与验证。拿只有 MP4 摘要的记录测试批准。

### 知识生命周期

pending、approved、published 和 withdrawn 由服务端约束。

讨论与验证。解释为什么不能从 pending 直接发布。

### 版本

知识发布模型维护 ID 和版本，消费侧以版本核对引用。

讨论与验证。在 01 的证据面板查看 ID 和版本。

### 权限

knowledge.public 门控可信快照，知识审核权限独立。

讨论与验证。比较匿名、审核用户和消费身份。

### 撤回

撤回使知识失去已发布且已验证资格，保留来源以供审计。

讨论与验证。撤回后重取快照，确认无原版本。

### 完整快照

complete 代表消费方能据此同步完整可信集合。

讨论与验证。缺 complete 时观察失败关闭。

### 去重

兼容旧资料的可空幂等键用于防重复导入。

讨论与验证。核对迁移、ORM 和旧数据。

### 检索分层

共享 pgvector 适配器和 01本地 FAISS 是不同边界。

讨论与验证。分别说明向量探针对哪一端生效。

### 提炼

有配置时可用模型辅助产出候选，后续人工审批继续执行。

讨论与验证。区分规则回退和真实模型结果。

### 迁移

结构变更走项目迁移文件，不能通过丢弃旧数据处理。

讨论与验证。以审核列表缺列为排查例。

## Engineering cases / 工程案例

### 素材元数据容易被误当成客服知识

- 实现。发布前验证可独立用于回答的正文，原来源与版本继续保留。
- 证据。commerce_flow.py；离线 04 补写、审批及发布检查。
- 限制。正文质量仍须人工判断。

### 撤回后客服可能沿用历史快照

- 实现。共享快照排除撤回记录，消费方同步失败不能引用旧证据。
- 证据。commerce_flow.py 与 01 application.py，历史回流测试。
- 限制。公开环境未做多实例压测。

## Evidence and implementation limits

已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。 Synthetic browser and contract checks cover publication, withdrawal and downstream consumption. Historical VLM and distillation are separate scoped observations.

ai-sale-course-main 与共享前端。平台扩展 SKU 关联、发布快照、撤回验证与前端入口。 Reused ai-sale governance and UI; platform changes cover SKU linkage, publication and withdrawal integration.
