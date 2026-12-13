# 人机协同式电商内容运营 Agent

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/02-content-operations-agent/)

![双审核与恢复](../../portfolio/artwork/02-overview-zh.svg)

选题和审稿是两个独立关口，文本和图片 Provider 分别配置。

[离线文本 Provider · 选题审核](../../screenshots/02-topic-review.png)

### 业务场景与设计

- **目标用户** · 商品内容运营、编辑与审批人员
- **业务痛点** · 模型生成文案需要人工选题、审稿和返工。页面刷新或服务重启后，待审状态仍需可恢复。
- **解决方案与选型** · 用 LangGraph 主图和选题子图分离阶段，PostgreSQL Checkpoint 保存等待中的 Interrupt，文本和图片 Provider 各自配置。

**如何复现此流程** · 在 02 独立配置中提交一个选题方向。选中候选后查看稿件审查；批准前检查下游交付入口。

**个人工程贡献** · 复用既有内容图和界面，集成服务身份、SKU 交付和调用用量记录。

**已有工程验证** · 历史真实文本 Provider 跑通过选题、写稿、审稿和 05 交付；配图使用离线模式。

**已知限制** · 截图验证离线文本 Provider 下的选题关口。

#### 技术栈各负责什么

| 技术 | 在 02 中的职责 |
| --- | --- |
| [Vue 3 / FastAPI](../../../docs/projects/02-content-operations-agent/diagrams/system.mmd) | 提交选题方向、人工操作和 resume 请求，界面接收状态与 SSE 更新。 |
| [LangGraph](../../../docs/projects/02-content-operations-agent/diagrams/langgraph.mmd) | 主图负责编排。选题子图把结构化候选转换成已选题目，再进入写稿。 |
| [Interrupt / Command](../../../docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | 选题和审稿各暂停一次。恢复时校验操作、所有者和等待状态，再传入 resume 值。 |
| [PostgreSQL / AsyncPostgresSaver](../../../docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | 按带所有者前缀的 thread_id 持久化检查点，沿原线程恢复。 |
| [Text / Image Provider](../../../docs/projects/02-content-operations-agent/diagrams/system.mmd) | 文本模型生成选题和文案，图像 Provider 单独配置；获批后才进入配图与交付。 |
| [HTTP API / Service Identity](../../../docs/projects/02-content-operations-agent/diagrams/asset-delivery.mmd) | 使用内容服务身份和目标 SKU 提交获批产物，保存 05 返回的交付回执。 |

![LangGraph 主图与双审核](../../portfolio/artwork/02-workflow-zh.svg)

![Checkpoint 与 Resume](../../portfolio/artwork/02-checkpoint-zh.svg)
<!-- /portfolio -->

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../02-content-agent/README.md)

运营需要在模型生成过程中调整主题与文风，并能在确认后把同版本内容交付给素材中心。

## 最短操作路径

启动 02、独立 PostgreSQL 和共享认证，设置文本与图片为离线。选择候选主题、审阅草稿。交付用例额外配置商品和 SKU 及专用身份。

![人机协同式电商内容运营 Agent running example](../../screenshots/02-topic-review.png)

## 技术架构与执行机制

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### 内容运营工作流与运行组件

Vue 经 8002 的 FastAPI 操作工作流，登录使用共享认证，检查点写入 PostgreSQL。05 交付使用独立服务身份，文本和图像提供方分别配置。

[Mermaid](diagrams/system.mmd) · [SVG](diagrams/system.svg) · [workflow.py](../../../02-content-agent/app/api/v1/workflow.py) · [utils.py L24](../../../02-content-agent/app/graph/utils.py#L24) · [llm_service.py](../../../02-content-agent/app/services/llm_service.py) · [image_service.py](../../../02-content-agent/app/services/image_service.py) · [delivery.py](../../../02-content-agent/app/graph/nodes/delivery.py)

![内容运营工作流与运行组件](diagrams/system.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

### LangGraph 主图、选题子图与反馈回路

选题子图继承主图的检查点。驳回用 Command 跳回 write_draft 并传递 review_feedback。选题与审稿是人工控制点。

[Mermaid](diagrams/langgraph.mmd) · [SVG](diagrams/langgraph.svg) · [workflow.py L22](../../../02-content-agent/app/graph/workflow.py#L22) · [topic_selection.py L63](../../../02-content-agent/app/graph/subgraphs/topic_selection.py#L63) · [writer.py](../../../02-content-agent/app/graph/nodes/writer.py) · [visualizer.py](../../../02-content-agent/app/graph/nodes/visualizer.py)

![LangGraph 主图、选题子图与反馈回路](diagrams/langgraph.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

### Interrupt、thread_id 与 PostgreSQL 恢复

状态接口与 SSE 从现有图状态或事件读取中断信息。恢复使用同一所有者范围的 thread，并通过 Command(resume=...) 重新进入中断节点。

[Mermaid](diagrams/checkpoint-resume.mmd) · [SVG](diagrams/checkpoint-resume.svg) · [workflow.py L314](../../../02-content-agent/app/api/v1/workflow.py#L314) · [workflow.py L779](../../../02-content-agent/app/api/v1/workflow.py#L779) · [utils.py L24](../../../02-content-agent/app/graph/utils.py#L24)

![Interrupt、thread_id 与 PostgreSQL 恢复](diagrams/checkpoint-resume.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

</details>

## 角色与技术栈

运营人员、审稿人、素材审核人员. Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 代码与契约

[`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) · [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) · [`utils.py`](../../../02-content-agent/app/graph/utils.py) · [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) · [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py)

start/state/resume 以 thread_id 定位状态；可选 product_id、sku_id、delivery_version；resume 使用 select_topic、approve、reject。

## 工程难点

- **工作流与 Agent**。外层 LangGraph 是有模型节点的确定性业务流程，人工节点不是独立决策 Agent。
- **检查点**。PostgreSQL 保存线程状态，thread_id 标记中断位置。
- **选题中断**。先写候选再 interrupt 等待用户选择，避免系统替用户确认。
- **人工驳回**。Command 根据拒绝和反馈跳回 write_draft。

- **人工驳回后需要继续同一草稿**。通过 checkpoint 和 Command 回到写作节点并携带反馈。
- **文案审核通过与商品素材入库是不同动作**。版本与 SKU 同时传给专用交付节点，进入 05 待审核。

## 证据范围与贡献

公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。

xiaohongshu_v2-main。复用图和界面，平台集成服务身份、SKU 交付和用量台账。

驳回回草稿节点；缺 product/SKU 其中一项拒绝；无服务身份不匿名交付；显式离线用量独立记录。
