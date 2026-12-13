# 企业级可信智能客服系统

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/01-grounded-commerce-support/)

![问答与证据](../../portfolio/artwork/01-overview-zh.svg)

已发布知识和实时库存有不同的时效规则。Integrated 的纯询价和查库存请求使用 product_facts。

[离线浏览器 · 已发布的合成知识引用](../../screenshots/offline-citation.png)

### 业务场景与设计

- **目标用户** · 电商客服、售后坐席和知识运营人员
- **业务痛点** · 商品说明需要可引用的版本，售价和库存则有独立时效。将两类信息混用会让旧知识覆盖实时事实。
- **解决方案与选型** · 用 LangGraph 管工具循环和预算，以 SKU 约束混合检索，使用独立业务 API 查询实时事实；回答前校验权限、时效和引用。

**如何复现此流程** · 在离线演示发布合成商品正文后，以准确 SKU 提问。展开回答引用，核对知识 ID 和版本。

**个人工程贡献** · 集成授权知识快照、实时业务工具、证据校验及离线验收。

**已有工程验证** · 合成检索消融、发布知识引用及实时事实时效均有公开证据。历史真实 Chat 验收使用单独授权的合成数据运行。

**已知限制** · 通用多轮指代消解尚未验证。检索实验使用 120 条合成查询。

[完整 SKU、改写与重排消融实验](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/01-grounded-commerce-support/#experiment) · [JSON](../../evaluation/retrieval-offline.json)

#### 技术栈各负责什么

| 技术 | 在 01 中的职责 |
| --- | --- |
| [FastAPI / SQLite](../../../01-ai-customer-service/customer-service/app/enterprise/application.py) | 会话、任务和本地检查点；Integrated 的商品事实来自共享业务 API。 |
| [LangGraph / Function Calling](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) | model 选择工具，execute 校验身份、约束和预算；结果回到同一 Agent。 |
| [SKU / Query Rewrite](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) | 先取显式 SKU 范围交集，再按配置改写；始终保留原问，范围为空则跳过改写。 |
| [FAISS / BM25Plus](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) | 对每个查询先用向量相似度召回语义候选，再用 BM25Plus 查关键词命中。 |
| [RRF / Rerank](../../../docs/projects/01-grounded-commerce-support/diagrams/rrf-rerank.mmd) | RRF 按候选名次融合；重排按配置选择打分方式并去重，再复核知识版本。 |
| [Context Budget / Citation Validation](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) | 在 Token 预算内拼装证据；Finish 只接受已选且授权、有效的引用。 |
| [product_facts / observed_at](../../../docs/projects/01-grounded-commerce-support/diagrams/trusted-evidence.mmd) | 查询有效售价和分地点库存。库存过期时保留有效售价，明确库存无法确认。 |

![Hybrid Agent · 工具执行循环](../../portfolio/artwork/01-agent-zh.svg)

![知识索引 · 父子分块与可校验快照](../../portfolio/artwork/01-index-zh.svg)

![Hybrid RAG · 混合检索与引用](../../portfolio/artwork/01-rag-zh.svg)

![RRF 与 Rerank · 公式和实验](../../portfolio/artwork/01-fusion-zh.svg)

![实时售价与库存 · product_facts](../../portfolio/artwork/01-facts-zh.svg)
<!-- /portfolio -->


[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../01-ai-customer-service/customer-service/README.md)

客服需要核对商品版本和可售事实。商品手册适合回答规格，售价和库存需要向业务接口查验。

## 最短操作路径

在隔离导航从 04 发布合成保温杯说明，在 01 按 SKU 提问并打开最终引用。单独运行可使用 Standalone 合成目录，Integrated 需要共享身份映射、目录及快照 API。

![企业级可信智能客服系统 running example](../../screenshots/offline-citation.png)

## 原始图册与源码证据

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### Hybrid Agent 与服务边界

Hybrid Auto 从 reactive 开始，模型可通过 request_plan 升级规划。Integrated 直接询价或查库存时会移除采购工具，仍由模型从剩余工具中选择。

[Mermaid](diagrams/hybrid-agent.mmd) · [SVG](diagrams/hybrid-agent.svg) · [agent.py L108](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L108) · [agent.py L158](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L158) · [tools.py L115](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L115) · [application.py L49](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L49) · [context.py L7](../../../01-ai-customer-service/customer-service/app/context.py#L7)

![Hybrid Agent 与服务边界](diagrams/hybrid-agent.svg)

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

</details>

### 混合检索与可信回答

Integrated 在检索前获取授权完整快照。每个查询变体按代码顺序执行 FAISS，再执行 BM25Plus。最终回答只绑定通过校验的引用。

[Mermaid](diagrams/hybrid-rag.mmd) · [SVG](diagrams/hybrid-rag.svg) · [application.py L38](../../../01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [rag.py L137](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L137) · [agent.py L527](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L527) · [test_rag_explicit_scope.py](../../../tests/test_rag_explicit_scope.py)

![混合检索与可信回答](diagrams/hybrid-rag.svg)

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

</details>

### 先定范围，再做 Query Rewrite

可选改写回调接收当前工具查询和模式提示词，未把完整对话作为改写输入。没有回调的诊断入口无法启用该路径。通用多轮指代消解尚未验证。

[Mermaid](diagrams/query-rewrite.mmd) · [SVG](diagrams/query-rewrite.svg) · [agent.py L268](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py#L268) · [rag.py L137](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py#L137) · [tools.py L27](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py#L27) · [test_rag_explicit_scope.py](../../../tests/test_rag_explicit_scope.py)

![先定范围，再做 Query Rewrite](diagrams/query-rewrite.svg)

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

</details>

</details>

## 角色与技术栈

顾客、客服、知识审核人员. FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 代码与契约

[`agent.py`](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) · [`rag.py`](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) · [`tools.py`](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py) · [`commerce.py`](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py) · [`application.py`](../../../01-ai-customer-service/customer-service/app/enterprise/application.py)

product_facts → SKU、observed_at、price、available；knowledge_search → 版本化来源；finish → evidence_ids、citations、gaps。

## 工程难点

- **直接询价**。direct_facts_inquiry 先识别售价库存类请求，报价和采购场景留给采购工具。
- **确切 SKU**。Registry 的 sku_code 只接受明确编码。RAG 在候选打分前应用该限制。
- **范围冲突**。显式 SKU 与原问命中的 SKU 相冲突时求交集，空范围不触发改写。
- **检索改写**。改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。

- **陈旧库存导致整条报价失败**。将时效检查拆在业务事实适配器，库存不确认时保留可证实售价。
- **模糊检索误混不同 SKU**。在计分前交叉约束显式 SKU 与活跃知识范围，空范围短路改写。

## 证据范围与贡献

历史真实合成问答已命中发布知识。离线浏览器验证了 ID/版本；本轮新增明确 SKU 与改写范围回归、120 条合成检索对照。没有真实答案正确率大样本。

agent_loop-master/ai-customer-service。复用 Agent、网页和基础测试；本项目集成业务 API、快照、证据门禁及隔离验收。

库存观测过期时不以报价绕行；显式 SKU 未命中或冲突返回空；撤回后旧索引不能作为答案证据。
