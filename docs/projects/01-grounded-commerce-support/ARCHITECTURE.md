# Architecture and technical deep dive / 企业级可信智能客服系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

客服需要核对商品版本和可售事实。商品手册适合回答规格，售价和库存需要向业务接口查验。 Support teams need traceable product explanations and a current answer about price and stock. Published knowledge and transactional facts have different lifecycles.

## Runtime and contracts

FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking. 01 local SQLite; Integrated shared API :8004; optional paid adapters disabled in examples.. product_facts → SKU、observed_at、price、available；knowledge_search → 版本化来源；finish → evidence_ids、citations、gaps。

[`agent.py`](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) · [`rag.py`](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) · [`tools.py`](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py) · [`commerce.py`](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py) · [`application.py`](../../../01-ai-customer-service/customer-service/app/enterprise/application.py)

## Architecture

```mermaid
flowchart LR
    N0["Request within caller identity"] -->|"request"| N1["Runtime and Agent"]
    N1["Runtime and Agent"] -->|"validation"| N2["Registry"]
    N2["Registry"] -->|"dispatch"| N3["Indexed knowledge or catalog"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["业务判定 / Business gate"] -->|"input"| N1["工具与权限 / Tools and RBAC"]
    N1["工具与权限 / Tools and RBAC"] -->|"state"| N2["可信检索 / Trusted retrieval"]
    N2["可信检索 / Trusted retrieval"] -->|"result"| N3["引用核验 / Citation guard"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Request within caller identity
    participant K as Runtime and Agent
    participant G as Registry
    participant S as Indexed knowledge or catalog
    C->>K: Submit
    K->>G: Check retrieval scope
    alt Eligible
        G-->>K: Validated state
        K->>S: Determine user-facing result
        S-->>K: Result or reference
        K-->>C: Validate evidence before finish
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Request within caller identity" as Input
    state "Runtime and Agent" as Check
    state "Registry" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Work --> Check: Requery within budget
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

库存观测过期时不以报价绕行；显式 SKU 未命中或冲突返回空；撤回后旧索引不能作为答案证据。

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
