# Runtime architecture and design decisions / 运行架构与设计决策

[English README](../../README.md) · [中文首页](../../README_CN.md) · [Data contracts](DATA_MODEL.md) · [Security](../security/RBAC_PERMISSION_MATRIX.md) · [Evidence](VERIFICATION.md)

## Layers / 分层

```mermaid
flowchart TB
    U["Operator, reviewer, sales user or customer"] --> P["Portal · entry links and status"]
    P --> A["01 customer workspace"]
    P --> B["02 Vue content and 03 React clipping"]
    P --> C["04 review, 05 assets and 06 assessment"]
    P --> D["07 management and 08 static tools page"]
    A --> AE["01 Agent, catalog adapter and local index"]
    B --> G["02 LangGraph and 03 task API"]
    C --> S["Shared FastAPI · catalog, RBAC, governance and quiz"]
    G -->|"Authenticated asset delivery"| S
    AE -->|"Catalog + trusted snapshot"| S
    G --> W["02 PostgreSQL checkpoints · 03 task store"]
    S --> DB["PostgreSQL + pgvector"]
    S --> OBJ["Local media or configured object storage"]
    D -->|"07 management health only"| M["07 project HTTP gateway"]
    G -.->|"Configured text or ASR adapters"| X["External providers"]
    AE -.->|"Configured chat, embedding or rerank"| X
```

08's status page links no training service. The standard portal and the isolated demo guide are different entry points. 01 runs its own enterprise tool bridge. 07 also has example clients and a separate catalog stdio server, and 01 customer questions do not automatically go through 07.

08 状态页没有训练服务。统一门户和隔离演示导航是两套入口。01 使用自己的工具桥接，07 的示例客户端与 catalog stdio 服务独立运行，01 问答没有默认通过 07。

## 01 Agent and evidence / 客服执行与证据

```mermaid
sequenceDiagram
    actor User
    participant API as 01 API and Application
    participant Agent as Agent graph
    participant Model as Configured chat provider
    participant Tools as Enterprise tools
    participant Data as Shared catalog or trusted index
    User->>API: Open task with authenticated session
    API->>Agent: Run owner-scoped task
    loop Bounded execution
        Agent->>Model: Context and eligible tool schema
        Model-->>Agent: Tool request or structured answer
        opt Tool requested and allowed
            Agent->>Tools: Validate inputs and dispatch
            Tools->>Data: Product facts or knowledge lookup
            Data-->>Tools: Business facts or knowledge candidates
            Tools-->>Agent: Typed evidence or explicit failure
        end
    end
    Agent->>Agent: Validate facts, final citations and task state
    Agent-->>API: Persist outcome, tools and citations
    API-->>User: Answer, partial result or handoff
```

The diagram shows the model-assisted path. Direct price/stock inquiries are restricted to the product-facts path, and the isolated browser mode can return deterministic excerpts. The active graph, including reactive/deliberative paths and interruption state, lives in [agent.py](../../01-ai-customer-service/customer-service/app/enterprise/agent.py).

图展示模型辅助执行。单纯询价查库存受商品事实工具约束，隔离浏览器模式可返回确定性摘录。任务、角色和证据约束在服务端执行。

## Knowledge retrieval / 可信知识检索

```mermaid
flowchart LR
    A["04 approved document with reviewed text"] --> B["Publish version and verification flag"]
    W["Withdraw"] -->|"Clears eligibility"| B
    B --> S["Complete authorized published snapshot"]
    S --> I["01 sync, parent-child chunks and local index"]
    Q["Question, role and product or SKU"] --> F["Eligible chunk scope"]
    I --> F
    F --> D["Dense vector candidates"]
    F --> L["BM25Plus candidates"]
    D --> R["Reciprocal rank fusion"]
    L --> R
    R --> V["Configured rerank or local overlap ranking"]
    V --> E["Candidate evidence and parent context"]
    E --> C["Validated final knowledge ID and version citations"]
```

01 builds a local, versioned index from the authorized complete snapshot. Role and product scope constrain retrieval. Candidates and final citations are distinct. Published knowledge is suitable for stable product explanations. Price and inventory have independent business evidence and freshness rules.

01 从授权的完整快照构建本地版本化索引，按角色及商品范围筛选。候选命中和最终引用分开保存。稳定商品说明使用知识，实时售价和库存依赖独立业务证据与时效检查。

## Cross-module lineage / 两条跨模块链路

```mermaid
flowchart LR
    C["02 Approved draft, optional artwork and SKU"] -->|"Generated delivery"| A["05 Receipt and asset review"]
    A -->|"Submit approved delivery"| K["04 Review knowledge text"]
    K -->|"Publish version"| S["Trusted snapshot"]
    S --> O["01 Customer-service citation"]
```

```mermaid
flowchart LR
    C["03 Exported MP4 and exact SKU"] -->|"Clip bytes and receipt"| A["05 Media review and download"]
    A -->|"Submit approved delivery"| K["04 Add and approve customer-facing text"]
    K -->|"Publish version"| S["Trusted snapshot"]
    S --> O["01 Customer-service citation"]
```

A playable video or approved marketing asset is only a source. 04 approves the text and controls publication separately. The business API stores a receipt with SKU and provenance. For clips it also checks content hashes, preventing changed bytes from silently reusing the same delivery key.

视频可播放、素材已批准只代表来源符合当前审核要求。04 独立审核可用于客服的正文和发布版本。交付收据绑定 SKU 和来源，切片同键异内容会返回冲突。

## Engineering decisions / 工程取舍

| Decision | Consequence |
| --- | --- |
| Share the catalog, identity and governance backend for 04–06 | Reuse migrations and permissions while keeping the three frontends independently runnable. Backend changes need cross-module regression coverage. |
| Retain independent 02 graph state and 03 task state | Workflow checkpoints, task lifecycle and asset publication can fail independently. Use a stable delivery receipt at the boundary. |
| Separate generated files from customer-facing text | 05 can verify bytes while 04 owns knowledge suitability, versioning and withdrawal. |
| Separate final citations from candidate hits | A reviewer can inspect what the answer actually cited. A candidate hit alone gives no guarantee that the model used it. |
| Bind inventory freshness at the business evidence boundary | A stale inventory source yields an unknown value while a current price can survive. Repeating a lookup or changing quote quantity cannot refresh the original source. |
| Use isolated synthetic data for first run | Reusable workflow evidence, permission checks and file checks without keys or inherited database state. Model quality needs separate validation. |

| 决策 | 对应取舍 |
| --- | --- |
| 04–06 共享业务后端 | 统一迁移和权限，保留独立前端，共享改动需要联合回归。 |
| 02 和 03 保留独立状态 | 检查点、任务处理、素材发布可独立失败，以稳定收据衔接。 |
| 文件与正文分离 | 05 验证文件，04 控制正文、版本与撤回。 |
| 最终引用与检索候选分离 | 读者能直接核对答案引用，候选命中不代表模型最终采用。 |
| 校验库存时效 | 库存过期时保留有效售价，同源重试和改用报价无法刷新库存数据。 |
| 首次演示使用隔离合成数据 | 可复验业务、权限和文件契约，模型效果单列验证。 |

## Roadmap / 路线图

Future work includes clean-machine installation and CI, representative retrieval and answer evaluation, long-media stress tests, persistent cross-instance quotas, independent security and recovery testing, and reproducible GPU evaluation. These are goals without completed evidence in this release.

后续计划为干净环境安装与 CI、具有代表性的检索及回答评测、长媒体压力测试、跨实例持久配额、安全与恢复演练，以及可复现的 GPU 评测。当前发布没有这些能力的完整验收证据。
