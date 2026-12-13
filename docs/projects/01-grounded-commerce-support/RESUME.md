# Résumé / 企业级可信智能客服系统

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**企业级可信智能客服系统** · FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking

客服需要核对商品版本和可售事实。商品手册适合回答规格，售价和库存需要向业务接口查验。 agent_loop-master/ai-customer-service。复用 Agent、网页和基础测试；本项目集成业务 API、快照、证据门禁及隔离验收。

- direct_facts_inquiry 先识别售价库存类请求，报价和采购场景留给采购工具。
- Registry 的 sku_code 只接受明确编码。RAG 在候选打分前应用该限制。
- 显式 SKU 与原问命中的 SKU 相冲突时求交集，空范围不触发改写。
- 改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。

历史真实合成问答已命中发布知识。离线浏览器验证了 ID/版本；本轮新增明确 SKU 与改写范围回归、120 条合成检索对照。没有真实答案正确率大样本。

## English project entry

**Grounded Commerce Support Agent** · FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking

Support teams need traceable product explanations and a current answer about price and stock. Published knowledge and transactional facts have different lifecycles. Reused the recorded customer-service baseline. Platform work adds business APIs, snapshot integration, evidence validation and isolated verification.

- agent.py checks direct fact inquiries.
- Registry validates schemas and principal.
- RAG reads eligible published versions.
- Finish binds claims and evidence.

Earlier provider runs verified a cited synthetic answer. The isolated browser verifies citation IDs and versions. This release adds explicit-SKU regression and a 120-case synthetic retrieval comparison.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- Registry 的 sku_code 只接受明确编码。RAG 在候选打分前应用该限制。
- 显式 SKU 与原问命中的 SKU 相冲突时求交集，空范围不触发改写。
- 改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。

- agent.py checks direct fact inquiries.
- Registry validates schemas and principal.
- RAG reads eligible published versions.
### LLM Application Engineer

- 改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。
- FAISS 和 BM25Plus 分别产生排名，RRF 对每条排名累计 1/(60+rank)，rank 从 1 开始。
- 候选融合后排序。本地 overlap 与远程相关性适配器语义不同。

- Registry validates schemas and principal.
- RAG reads eligible published versions.
- Finish binds claims and evidence.
### Forward Deployed Engineer (FDE)

- 有效售价与库存时间分别校验，陈旧库存暴露为未知。
- Finish 同时接收 evidence_ids 和 citations，服务端检查知识版本和证据归属。
- SqliteSaver 保留任务状态；恢复重绑 Principal，副作用有单独审批。

- RAG reads eligible published versions.
- Finish binds claims and evidence.
- agent.py checks direct fact inquiries.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

直接询价图展示的是 Integrated 模式的工具范围约束。模型仍选择工具；通用指代消解及自动分解没有代表性验收。

The direct-facts guard restricts tool selection in Integrated mode. General conversational rewriting and automatic decomposition remain unverified.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
