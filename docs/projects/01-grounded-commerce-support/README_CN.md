# 企业级可信智能客服系统

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../01-ai-customer-service/customer-service/README.md)

客服需要核对商品版本和可售事实。商品手册适合回答规格，售价和库存需要向业务接口查验。

## 角色与技术栈

顾客、客服、知识审核人员. FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

在隔离导航从 04 发布合成保温杯说明，在 01 按 SKU 提问并打开最终引用。单独运行可使用 Standalone 合成目录，Integrated 需要共享身份映射、目录及快照 API。

![企业级可信智能客服系统 running example](../../screenshots/offline-citation.png)

## 架构与业务流程

```mermaid
flowchart LR
    N0["Request within caller identity"] -->|"request"| N1["Runtime and Agent"]
    N1["Runtime and Agent"] -->|"validation"| N2["Registry"]
    N2["Registry"] -->|"dispatch"| N3["Indexed knowledge or catalog"]
```

```mermaid
flowchart LR
    N0["业务判定 / Business gate"] -->|"input"| N1["工具与权限 / Tools and RBAC"]
    N1["工具与权限 / Tools and RBAC"] -->|"state"| N2["可信检索 / Trusted retrieval"]
    N2["可信检索 / Trusted retrieval"] -->|"result"| N3["引用核验 / Citation guard"]
```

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
