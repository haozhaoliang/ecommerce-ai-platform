# Architecture and technical deep dive / 人机协同式电商内容运营 Agent

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

运营需要在模型生成过程中调整主题与文风，并能在确认后把同版本内容交付给素材中心。 Campaign teams need to choose the topic, review generated copy and control exactly which version is delivered against a SKU.

## Runtime and contracts

Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX. 02 frontend :3002; API :8002; PostgreSQL checkpointer; shared /api/auth; 05 API for delivery.. start/state/resume 以 thread_id 定位状态；可选 product_id、sku_id、delivery_version；resume 使用 select_topic、approve、reject。

[`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) · [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) · [`utils.py`](../../../02-content-agent/app/graph/utils.py) · [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) · [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py)

## Architecture

```mermaid
flowchart LR
    N0["Operator / scoped session"] -->|"request"| N1["LangGraph and checkpoints"]
    N1["LangGraph and checkpoints"] -->|"validation"| N2["Human decision"]
    N2["Human decision"] -->|"dispatch"| N3["Asset API"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["主题输入 / Topic request"] -->|"input"| N1["人工选题 / Topic selection"]
    N1["人工选题 / Topic selection"] -->|"state"| N2["编辑与复核 / Draft review"]
    N2["编辑与复核 / Draft review"] -->|"result"| N3["素材交付 / Asset delivery"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Operator / scoped session
    participant K as LangGraph and checkpoints
    participant G as Human decision
    participant S as Asset API
    C->>K: Submit
    K->>G: Require approval
    alt Eligible
        G-->>K: Validated state
        K->>S: Deliver only when SKU is set
        S-->>K: Result or reference
        K-->>C: Completed draft or receipt
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Operator / scoped session" as Input
    state "LangGraph and checkpoints" as Check
    state "Human decision" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Work --> Check: Reject and revise
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

驳回回草稿节点；缺 product/SKU 其中一项拒绝；无服务身份不匿名交付；显式离线用量独立记录。

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 工作流与 Agent | 外层 LangGraph 是有模型节点的确定性业务流程，人工节点不是独立决策 Agent。 | 指出 topic_selection 子图与主图边界。 |
| 人工驳回 | Command 根据拒绝和反馈跳回 write_draft。 | 跟踪同一线程两轮草稿。 |
| 图像策略 | 图片和文本提供方分别显式设置，文本通过不代表真实图像已生成。 | 检查离线用量台账。 |

## Technical Deep Dive

### 工作流与 Agent

外层 LangGraph 是有模型节点的确定性业务流程，人工节点不是独立决策 Agent。

讨论与验证。指出 topic_selection 子图与主图边界。

### 检查点

PostgreSQL 保存线程状态，thread_id 标记中断位置。

讨论与验证。观察恢复前后的 state 响应。

### 选题中断

先写候选再 interrupt 等待用户选择，避免系统替用户确认。

讨论与验证。区分 topic 子图里的 interrupt 与主图审稿。

### 人工驳回

Command 根据拒绝和反馈跳回 write_draft。

讨论与验证。跟踪同一线程两轮草稿。

### 身份

注册与登录代理共享 auth，02 用匹配的签名配置读取共享 token。

讨论与验证。启动独立共享服务后才测试注册。

### 线程隔离

工作流接口基于绑定身份定位线程。

讨论与验证。尝试用第二个合成账号访问其他线程，应被拒。

### 图像策略

图片和文本提供方分别显式设置，文本通过不代表真实图像已生成。

讨论与验证。检查离线用量台账。

### 交付前提

交付同时需要 Product ID 和 SKU ID，缺两者表示未请求。

讨论与验证。验证无交付配置也能走选题。

### 服务身份

交付节点换取短期 bearer 并请求 05，匿名路径不可用。

讨论与验证。缺身份时观察明确失败。

### 工作流重放

交付使用线程、SKU、版本等稳定标识，服务端判断相同内容与冲突。

讨论与验证。复用结果而非重新生成并重复入库。

## Engineering cases / 工程案例

### 人工驳回后需要继续同一草稿

- 实现。通过 checkpoint 和 Command 回到写作节点并携带反馈。
- 证据。graph/workflow.py；已有离线状态恢复记录。
- 限制。不同进程持久化需要同一可访问 PostgreSQL。

### 文案审核通过与商品素材入库是不同动作

- 实现。版本与 SKU 同时传给专用交付节点，进入 05 待审核。
- 证据。graph/nodes/delivery.py；历史真实文本到 05。
- 限制。图片通道依然需要独立验收。

## Evidence and implementation limits

公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。 The screenshot shows the offline topic gate. A historical real-text run delivered after human review while keeping artwork offline.

xiaohongshu_v2-main。复用图和界面，平台集成服务身份、SKU 交付和用量台账。 Reused the recorded content-agent baseline; platform contributions include scoped delivery, SKU linkage and provider usage tracking.
