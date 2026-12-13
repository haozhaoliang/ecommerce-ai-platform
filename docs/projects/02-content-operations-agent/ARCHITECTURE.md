# Architecture and technical deep dive / 人机协同式电商内容运营 Agent

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

运营需要在模型生成过程中调整主题与文风，并能在确认后把同版本内容交付给素材中心。 Campaign teams need to choose the topic, review generated copy and control exactly which version is delivered against a SKU.

## Runtime and contracts

Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX. 02 frontend :3002; API :8002; PostgreSQL checkpointer; shared /api/auth; 05 API for delivery.. start/state/resume 以 thread_id 定位状态；可选 product_id、sku_id、delivery_version；resume 使用 select_topic、approve、reject。

[`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) · [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) · [`utils.py`](../../../02-content-agent/app/graph/utils.py) · [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) · [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### Content workflow and runtime components

The Vue client uses FastAPI on port 8002. 02 accepts shared authentication; graph checkpoints live in PostgreSQL. The 05 delivery call uses separate service credentials; text and images have independent providers.

Vue 经 8002 的 FastAPI 操作工作流，登录使用共享认证，检查点写入 PostgreSQL。05 交付使用独立服务身份，文本和图像提供方分别配置。

[Mermaid](diagrams/system.mmd) · [SVG](diagrams/system.svg) · [workflow.py](../../../02-content-agent/app/api/v1/workflow.py) · [utils.py L24](../../../02-content-agent/app/graph/utils.py#L24) · [llm_service.py](../../../02-content-agent/app/services/llm_service.py) · [image_service.py](../../../02-content-agent/app/services/image_service.py) · [delivery.py](../../../02-content-agent/app/graph/nodes/delivery.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  UI["Vue 3 · topics, drafts and review"] --> API["FastAPI /api/v1/workflow<br/>start, state, resume"]
  API --> AUTH["Shared /api/auth · current user"]
  API --> GP["LangGraph main graph · AgentState<br/>owner-scoped thread_id"]
  GP <--> DB[("PostgreSQL · AsyncPostgresSaver")]:::data
  subgraph Providers["Provider modes"]
    TXT["Planner + writer → text provider<br/>configured chat or explicit offline"]:::llm
    IMG["Visual extraction → image node<br/>independent IMAGE_PROVIDER"]:::llm
  end
  GP --> TXT & IMG
  GP --> GATE{"Approved and Product + SKU set?"}
  GATE -->|not requested| DONE["Complete without delivery"]
  GATE -->|approved| SV["Scoped 02 service login"]
  SV --> ASSET["05 /api/asset-governance/generated"]
  GATE -->|partial IDs| BAD["Reject incomplete delivery identity"]:::error
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Concrete main graph and topic subgraph

The topic subgraph inherits the main checkpointer. Reject returns a Command to write_draft with review_feedback. Human selection and editing are workflow control points.

选题子图继承主图的检查点。驳回用 Command 跳回 write_draft 并传递 review_feedback。选题与审稿是人工控制点。

[Mermaid](diagrams/langgraph.mmd) · [SVG](diagrams/langgraph.svg) · [workflow.py L22](../../../02-content-agent/app/graph/workflow.py#L22) · [topic_selection.py L63](../../../02-content-agent/app/graph/subgraphs/topic_selection.py#L63) · [writer.py](../../../02-content-agent/app/graph/nodes/writer.py) · [visualizer.py](../../../02-content-agent/app/graph/nodes/visualizer.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  S(["START"]) --> PLAN
  subgraph Topics["topic_selection compiled subgraph"]
    PLAN["plan_topics · structured candidates"]:::llm --> PICK["human_select_topic · interrupt"]:::control
    PICK -->|"selection resumes"| TS["Subgraph END · selected_topic"]
  end
  TS --> W["write_draft · text LLM"]:::llm
  W --> R["human_review · interrupt"]:::control
  R -->|"reject + review_feedback"| W
  R -->|approve| X["extract_visuals"]
  X --> I["generate_images · real or offline"]
  I --> D["deliver_assets · SKU and approval check"]
  D --> E(["END"])
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Interrupt and PostgreSQL resume

Read state and stream resume extract interrupt information either from LangGraph state or streamed events. Resume reuses the owner-scoped thread and re-enters the interrupted node with Command(resume=...).

状态接口与 SSE 从现有图状态或事件读取中断信息。恢复使用同一所有者范围的 thread，并通过 Command(resume=...) 重新进入中断节点。

[Mermaid](diagrams/checkpoint-resume.mmd) · [SVG](diagrams/checkpoint-resume.svg) · [workflow.py L314](../../../02-content-agent/app/api/v1/workflow.py#L314) · [workflow.py L779](../../../02-content-agent/app/api/v1/workflow.py#L779) · [utils.py L24](../../../02-content-agent/app/graph/utils.py#L24)

```mermaid
sequenceDiagram
  actor U as Editor
  participant API as 02 FastAPI
  participant L as LangGraph
  participant PG as AsyncPostgresSaver
  U->>API: Start with topic_direction
  API->>L: ainvoke with owner-prefixed thread_id
  L->>PG: Persist graph and interrupt state
  L-->>API: Topic or draft review interrupt
  API-->>U: thread_id and interrupt details
  U->>API: Resume thread and send choice or feedback
  API->>API: Check thread and supported action
  API->>PG: Load state for same thread_id
  alt Valid pending interrupt
    API->>L: Command with resume value
    L->>L: Resume selection or route review decision
    L->>PG: Persist resulting checkpoint
    L-->>U: Updated state or SSE events
  else Invalid owner or action
    API-->>U: Reject resume
  end
```

### Approved content and delivery identity

05 derives the stable receipt key from task, SKU and version. A repeated payload returns its receipt; changed content for the same key conflicts. Image URLs are references; the receiver does not archive them by fetching remote bytes.

05 以任务、SKU 和版本生成回执键。同键同内容复用回执，内容不同返回冲突。图像 URL 是来源引用，接收端不会抓取远端文件。

[Mermaid](diagrams/asset-delivery.mmd) · [SVG](diagrams/asset-delivery.svg) · [delivery.py](../../../02-content-agent/app/graph/nodes/delivery.py) · [asset_governance.py L36](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L36) · [test_stage3_business_loop.py](../../../tests/test_stage3_business_loop.py)

```mermaid
sequenceDiagram
  participant D as deliver_assets_node
  participant A as Shared authentication
  participant R as 05 generated delivery
  participant P as PostgreSQL receipt and assets
  D->>D: Confirm approved, matched Product and SKU
  opt Delivery requested
    D->>A: POST /api/auth/login · scoped 02 identity
    A-->>D: Access token or explicit failure
    D->>R: POST /api/asset-governance/generated
    Note over D,R: thread_id, SKU, version, draft and image refs
    R->>P: Lookup hash of task, SKU and version
    alt First delivery
      R->>P: Insert receipt and pending/draft assets
      R-->>D: Report pending review
    else Same digest
      R-->>D: Return existing receipt
    else Different digest
      R-->>D: 409 conflict
    end
  end
```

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
