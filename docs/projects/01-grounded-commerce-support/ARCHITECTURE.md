# Architecture and technical deep dive / 企业级可信智能客服系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

客服需要核对商品版本和可售事实。商品手册适合回答规格，售价和库存需要向业务接口查验。 Support teams need traceable product explanations and a current answer about price and stock. Published knowledge and transactional facts have different lifecycles.

## Runtime and contracts

FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking. 01 local SQLite; Integrated shared API :8004; optional paid adapters disabled in examples.. product_facts → SKU、observed_at、price、available；knowledge_search → 版本化来源；finish → evidence_ids、citations、gaps。

[`agent.py`](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) · [`rag.py`](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) · [`tools.py`](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py) · [`commerce.py`](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py) · [`application.py`](../../../01-ai-customer-service/customer-service/app/enterprise/application.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### Hybrid Agent and service boundary

Hybrid Auto starts reactive and can upgrade through request_plan. The direct-facts gate removes purchase tools in Integrated mode, while the model still chooses among registered tools.

Hybrid Auto 从 reactive 开始，模型可通过 request_plan 升级规划。Integrated 直接询价或查库存时会移除采购工具，仍由模型从剩余工具中选择。

[Mermaid](diagrams/hybrid-agent.mmd) · [SVG](diagrams/hybrid-agent.svg) · [agent.py L108](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L108) · [agent.py L158](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L158) · [tools.py L115](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L115) · [application.py L49](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L49) · [context.py L7](../../../01-ai-customer-service/customer-service/app/context.py#L7)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  U["Owned session + message<br/>Application.new_task"] --> CTX["build_context · bounded history<br/>sanitize inherited evidence"]
  CTX --> M
  subgraph Runtime["One Agent · LangGraph"]
    M["model · filtered schemas<br/>context and token preflight"]:::llm --> X["execute · Registry.validate<br/>owner, deadline, tool ceiling"]:::tool
    X -->|knowledge, facts or memory| T["Bounded tool result<br/>or structured error"]:::tool
    T --> M
    X -->|request_plan| PL["Hybrid Auto:<br/>record plan and upgrade route"]
    PL --> M
    X -->|finish| V["verify + guard_business"]:::control
    V -->|valid| END["Persist answer and citations"]
    V -->|"bounded correction"| M
  end
  P["Configured or mock<br/>chat Provider"]:::llm -. "chat" .-> M
  CTX -. "task ID" .-> S[("SQLite checkpoint")]:::data
  M -->|"cancel, deadline<br/>or budget"| F["Incomplete"]:::error
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Hybrid retrieval and grounded answer

The Integrated consumer fetches complete authorized knowledge before retrieval. FAISS and BM25Plus run one after the other in the per-query loop. Only validated final citations are returned as answer evidence.

Integrated 在检索前获取授权完整快照。每个查询变体按代码顺序执行 FAISS，再执行 BM25Plus。最终回答只绑定通过校验的引用。

[Mermaid](diagrams/hybrid-rag.mmd) · [SVG](diagrams/hybrid-rag.svg) · [application.py L38](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [rag.py L137](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L137) · [agent.py L527](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L527) · [test_rag_explicit_scope.py](../../../tests/test_rag_explicit_scope.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  Q["Original query and optional exact sku_code"] --> SNAP["Integrated: validate complete snapshot<br/>Standalone: local verified index"]
  SNAP --> ACL["Filter published + verified document version<br/>audience, optional document_id and product_id"]:::control
  ACL --> SKU{"Known SKU in original query?<br/>Explicit SKU intersects matched scope"}
  SKU -->|empty| EMPTY["Return no items; skip enhancement"]:::error
  SKU -->|eligible| EXP["Keep original query<br/>optionally append 1–3 validated variants"]
  EXP --> D["For each query: embed → FAISS IndexFlatIP<br/>top 20 eligible chunks"]:::data
  D --> S["Same query: BM25Plus over eligible chunks<br/>top 20 lexical ranks"]:::data
  D --> R["RRF sum; take first 15 candidates"]
  S --> R
  R --> RR["Configured remote scorer or offline overlap<br/>filter scores; deduplicate parent_id"]
  RR --> CUR{"CURRENT still matches snapshot?"}
  CUR -->|no| STALE["409 knowledge_version_changed"]:::error
  CUR -->|yes| CTX["Parent text and citation enter bounded tool context"]
  CTX --> LL["Chat model selects Finish evidence"]:::llm
  LL --> V["Revalidate evidence and citations"]:::control
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Scope-first query enhancement

The optional Agent enhancement callback sends the current tool query and mode prompt, without adding the full dialogue as rewrite input. Standalone diagnostics without an enhancement callback cannot request this path. General conversation reference resolution remains unverified.

可选改写回调接收当前工具查询和模式提示词，未把完整对话作为改写输入。没有回调的诊断入口无法启用该路径。通用多轮指代消解尚未验证。

[Mermaid](diagrams/query-rewrite.mmd) · [SVG](diagrams/query-rewrite.svg) · [agent.py L268](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L268) · [rag.py L137](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L137) · [tools.py L27](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L27) · [test_rag_explicit_scope.py](../../../tests/test_rag_explicit_scope.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  IN["Knowledge(query, enhancement, sku_code)"] --> FILTER["Scope original query before any model call"]:::control
  FILTER --> F{"Role/version/scope intersection empty?"}
  F -->|yes| NONE["No hits · no rewrite request"]:::error
  F -->|no| MODE{"Enhancement mode"}
  MODE -->|none default| ORIGINAL["Queries = original only"]
  MODE -->|"rewrite / multi_query / hyde"| READY{"Enhancement callback available?"}
  READY -->|no| E["enhancement_provider_required"]:::error
  READY -->|yes| L["Agent.call: mode prompt + original tool query<br/>shares deadline and LLM call budget"]:::llm
  L --> CHECK{"JSON list of 1–3 nonempty strings<br/>each at most 1000 chars"}
  CHECK -->|"invalid output or provider failure"| BAD["Tool error · no silent substitution"]:::error
  CHECK -->|valid| KEEP["Queries = original + validated variants"]
  ORIGINAL --> SEARCH["Search only original eligible chunks"]
  KEEP --> SEARCH
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Direct facts and model-selected planning

No deterministic decomposition graph exists. direct_facts_inquiry is a narrow lexical restriction for Integrated mode; it does not force one tool or resolve arbitrary references.

源码没有独立的通用分解图。direct_facts_inquiry 在 Integrated 模式执行确定性的工具范围限制，具体工具与任务步骤仍由模型选择。

[Mermaid](diagrams/tool-routing.mmd) · [SVG](diagrams/tool-routing.svg) · [agent.py L42](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L42) · [agent.py L158](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L158) · [agent.py L214](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L214) · [tools.py L95](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L95)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  MSG["Original user message"] --> I{"Integrated and direct_facts_inquiry?"}
  I -->|"price / stock; no purchase, quote or quantity marker"| N["Remove purchase_quote and purchase_plan schemas<br/>execute also rejects those calls"]:::control
  I -->|"knowledge or purchase markers, or Standalone"| ALL["Use principal-permitted registry schemas"]
  N --> M["model selects tool from remaining schema"]:::llm
  ALL --> M
  M -->|SKU resolved| F["product_facts"]
  M -->|stable product knowledge| K["knowledge_search"]
  M -->|purchase intent| Q["purchase_quote / purchase_plan"]
  M -->|complex goal| PLAN{"request_plan allowed in current mode?"}
  PLAN -->|Hybrid Auto can upgrade| STEP["Store goal, constraints and steps<br/>continue on deliberative route"]
  PLAN -->|explicit reactive| R["Plan upgrade rejected"]:::error
  STEP --> M
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Rank fusion and relevance scoring

RRF uses 1/(60 + rank), with rank starting at 1. A hit ranked 1 and 4 scores 1/61 + 1/64 ≈ 0.03202; a hit ranked 2 only scores 1/62 ≈ 0.01613. The offline overlap scorer reduced Recall@3 from 0.775 to 0.650 on 120 synthetic cases. Weak lexical overlap is a possible explanation, not an established root cause. Diagnostic options can bypass reranking; the production tool uses its configured scorer.

RRF 使用 1/(60 + rank)，rank 从 1 起算。分别排第 1、4 的片段得分约 0.03202，只在一路排第 2 的片段得分约 0.01613。120 条合成用例中，本地词项重排使 Recall@3 从 0.775 降到 0.650。正确片段词项重合不足是可检查的假设。可关闭重排的是离线对照入口，业务工具使用已配置策略。

[Mermaid](diagrams/rrf-rerank.mmd) · [SVG](diagrams/rrf-rerank.svg) · [rag.py L64](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L64) · [rag.py L162](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L162) · [RETRIEVAL.md](../../evaluation/RETRIEVAL.md)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  A["FAISS top-20 rank list<br/>per query variant"] --> SUM["For each chunk accumulate 1 / (60 + rank)"]
  B["BM25Plus top-20 rank list<br/>per query variant"] --> SUM
  SUM --> ORDER["Sort by fused score<br/>retain first 15 chunks"]:::control
  ORDER --> ROUTE{"Configured ranking strategy"}
  ROUTE -->|"HashEmbedding offline"| OVER["Token overlap<br/>if all scores zero, retry with added variants when present"]
  ROUTE -->|"Remote embedding mode"| REM["Reranker.rank → configured model<br/>check score and index coverage"]:::llm
  ROUTE -->|"Offline ablation only"| BYPASS["Keep fused score"]
  REM -->|"timeout / invalid result"| FAIL["Return error; no heuristic substitution"]:::error
  OVER --> PICK["Drop invalid scores · optional local unscoped floor<br/>deduplicate by parent · truncate to limit"]
  REM --> PICK
  BYPASS --> PICK
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Function calling and real graph edges

model and execute are the only registered execution nodes. A batch of tool calls is validated, then executed by pending_index one at a time. A valid Finish ends the run; recoverable guard failures feed the bounded correction loop.

真实图只有 model 和 execute 两个执行节点。模型返回的工具调用批次按 pending_index 逐项执行；Finish 校验通过后终止，可纠正错误进入受限反馈循环。

[Mermaid](diagrams/function-calling.mmd) · [SVG](diagrams/function-calling.svg) · [agent.py L108](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L108) · [agent.py L158](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L158) · [agent.py L214](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L214) · [agent.py L344](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L344) · [tools.py L115](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L115)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  START(["START"]) --> M["model · Agent.call"]:::llm
  M --> R{"Model result"}
  R -->|"nonempty tools · at most 8 unique IDs"| E["execute · pending[pending_index]"]:::tool
  R -->|plain reply requiring evidence| COR["Inject correction if fewer than 2 attempts"]
  COR --> M
  R -->|allowed plain reply| END(["END · completed"])
  R -->|cancel, deadline, exhausted or invalid output| ERR(["END · incomplete"]):::error
  E --> V{"Registry schema and permission checks"}
  V -->|"invalid or refused"| TR["Append structured tool error"]
  V -->|approved tool call| F{"Tool name is finish?"}
  F -->|no| RES["Execute, reuse, or interrupt for approval"]
  F -->|yes| CHECK{"Finish evidence and business guards valid?"}
  CHECK -->|yes| END
  CHECK -->|"recoverable"| TR
  CHECK -->|"fatal or exhausted"| ERR
  TR --> NEXT{"More pending calls?"}
  RES --> NEXT
  NEXT -->|yes| E
  NEXT -->|no| M
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Live facts and citation validation

Price and stock are independently validated by IntegratedCommerce. An unavailable stock observation does not invalidate a separately valid price. On Finish, selected evidence is checked for permission, age and knowledge version; unsupported money claims and missing evidence fail validation.

IntegratedCommerce 分开校验售价与库存。库存不可确认时，已独立核验的售价仍可用。Finish 核对所选证据的权限、时效和知识版本，拦截无证据业务声明与不受支持的金额。

[Mermaid](diagrams/trusted-evidence.mmd) · [SVG](diagrams/trusted-evidence.svg) · [commerce.py L65](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py#L65) · [agent.py L360](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L360) · [agent.py L485](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L485) · [agent.py L527](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L527)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  subgraph Live["IntegratedCommerce.facts · live business API"]
    P["Catalog and effective-price by SKU"] --> PF{"Valid current price?"}
    PF -->|no| E["No trustworthy price fact"]:::error
    PF -->|yes| S["Availability + per-location observed_at"]
    S -->|fresh| FACT["Price + available inventory"]
    S -->|"missing locations / malformed availability"| E
    S -->|"stale location timestamp"| PART["Valid price + inventory_error<br/>no confirmed stock"]
  end
  subgraph Knowledge["Knowledge evidence"]
    K["Search items carry ID/version/citation"] --> SNAP["Recheck authorized published snapshot<br/>and active index snapshot"]
    SNAP -->|"withdrawn or changed"| BAD["Reject selected evidence"]:::error
  end
  FACT --> V["Finish evidence_ids → owner, permission, freshness"]:::control
  PART --> V
  SNAP -->|current| V
  V --> C["Citations must occur in selected knowledge evidence<br/>numeric claims need source and subject match"]
  C -->|passes| OUT["Complete answer or explicit partial gaps"]
  C -->|fails| FIX["Bounded correction or incomplete outcome"]:::error
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Memory, context and owner-bound resume

The application shares a bounded context and separately persists full evidence. Memory approval interrupts execution; the resumed task rebinds its owner and filters stale evidence again. Durable checkpoint does not store the incoming bearer token.

有界上下文和完整证据分别保存。个人记忆写入需要人工审批，恢复时重新绑定身份并检查已过期证据。Checkpoint 保存业务状态，不保存传入 Bearer。

[Mermaid](diagrams/memory-checkpoint.mmd) · [SVG](diagrams/memory-checkpoint.svg) · [agent.py L125](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L125) · [agent.py L262](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L262) · [agent.py L551](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L551) · [memory.py L11](../../../01-ai-customer-service/customer-service/app/enterprise/memory.py#L11) · [context.py L77](../../../01-ai-customer-service/customer-service/app/context.py#L77)

```mermaid
sequenceDiagram
  actor U as Customer
  participant A as Application and Agent.run
  participant H as Session Store + Memory
  participant CP as SqliteSaver by task_id
  participant M as Chat provider
  U->>A: Task in owned session
  A->>H: Read bounded history and eligible inherited evidence
  A->>CP: Read checkpoint
  A->>M: Context plus permitted tools after token reservation
  opt Model explicitly requests personal memory save
    M-->>A: memory_save tool
    A->>CP: interrupt and persist proposal
    A-->>U: Await explicit approval
    U->>A: Resume with current authentication
    A->>CP: Read state and verify owner, pending interrupt
    A->>A: Remove expired dynamic facts and recheck inherited evidence
    alt Approved and allowed
      A->>H: Write approved personal memory
    else Rejected or revoked
      A-->>U: Explicit denial or structured tool error
    end
  end
  A->>H: Persist answer, outcome and full evidence
```

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 直接询价 | direct_facts_inquiry 先识别售价库存类请求，报价和采购场景留给采购工具。 | 比较问“多少钱”和“买两盒总价多少”的工具范围。 |
| 检索改写 | 改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。 | 用改写注入另一个 SKU，验证授权范围恒定。 |
| 价格库存 | 有效售价与库存时间分别校验，陈旧库存暴露为未知。 | 同时给出有效价格和陈旧库存，检查部分结果。 |

## Technical Deep Dive

### 直接询价

direct_facts_inquiry 先识别售价库存类请求，报价和采购场景留给采购工具。

讨论与验证。比较问“多少钱”和“买两盒总价多少”的工具范围。

### 确切 SKU

Registry 的 sku_code 只接受明确编码。RAG 在候选打分前应用该限制。

讨论与验证。给出两个近似商品，比较无范围与单 SKU 范围。

### 范围冲突

显式 SKU 与原问命中的 SKU 相冲突时求交集，空范围不触发改写。

讨论与验证。测试请求码和文本中的 SKU 不一致。

### 检索改写

改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。

讨论与验证。用改写注入另一个 SKU，验证授权范围恒定。

### 融合

FAISS 和 BM25Plus 分别产生排名，RRF 对每条排名累计 1/(60+rank)，rank 从 1 开始。

讨论与验证。讲清为何不直接加两个不同量纲的原始分数。

### 重排

候选融合后排序。本地 overlap 与远程相关性适配器语义不同。

讨论与验证。对照报告里 overlap 可能丢掉弱词项的正确文档。

### 价格库存

有效售价与库存时间分别校验，陈旧库存暴露为未知。

讨论与验证。同时给出有效价格和陈旧库存，检查部分结果。

### 引用

Finish 同时接收 evidence_ids 和 citations，服务端检查知识版本和证据归属。

讨论与验证。让模型提交未在工具结果出现的引用，观察拒绝。

### 恢复

SqliteSaver 保留任务状态；恢复重绑 Principal，副作用有单独审批。

讨论与验证。比较同用户合法恢复与跨用户恢复。

### 失败关闭

完整快照和索引摘要都要通过验证；下载失败或失效版本不能用旧证据兜底。

讨论与验证。模拟快照不完整和索引内容被改。

## Engineering cases / 工程案例

### 陈旧库存导致整条报价失败

- 实现。将时效检查拆在业务事实适配器，库存不确认时保留可证实售价。
- 证据。commerce.py；企业测试覆盖价格、库存和工具预算。
- 限制。单个业务用例，未验证上游所有库存来源。

### 模糊检索误混不同 SKU

- 实现。在计分前交叉约束显式 SKU 与活跃知识范围，空范围短路改写。
- 证据。test_rag_explicit_scope.py 和离线 120 条对照。
- 限制。显式参数无法自动消解任意对话指代。

## Evidence and implementation limits

历史真实合成问答已命中发布知识。离线浏览器验证了 ID/版本；本轮新增明确 SKU 与改写范围回归、120 条合成检索对照。没有真实答案正确率大样本。 Earlier provider runs verified a cited synthetic answer. The isolated browser verifies citation IDs and versions. This release adds explicit-SKU regression and a 120-case synthetic retrieval comparison.

agent_loop-master/ai-customer-service。复用 Agent、网页和基础测试；本项目集成业务 API、快照、证据门禁及隔离验收。 Reused the recorded customer-service baseline. Platform work adds business APIs, snapshot integration, evidence validation and isolated verification.
