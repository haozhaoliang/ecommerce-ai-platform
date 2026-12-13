# Interview guide / 企业级可信智能客服系统

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

客服需要核对商品版本和可售事实。商品手册适合回答规格，售价和库存需要向业务接口查验。 agent_loop-master/ai-customer-service。复用 Agent、网页和基础测试；本项目集成业务 API、快照、证据门禁及隔离验收。 历史真实合成问答已命中发布知识。离线浏览器验证了 ID/版本；本轮新增明确 SKU 与改写范围回归、120 条合成检索对照。没有真实答案正确率大样本。

## 3 分钟项目介绍

按角色（顾客、客服、知识审核人员）、实际运行路径、一个可重现异常和验证证据展开。在隔离导航从 04 发布合成保温杯说明，在 01 按 SKU 提问并打开最终引用。单独运行可使用 Standalone 合成目录，Integrated 需要共享身份映射、目录及快照 API。 复盘 陈旧库存导致整条报价失败 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#function-calling-and-real-graph-edges)。以 product_facts → SKU、observed_at、price、available；knowledge_search → 版本化来源；finish → evidence_ids、citations、gaps。 为入口，沿着 [`agent.py`](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) · [`rag.py`](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) · [`tools.py`](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py) · [`commerce.py`](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py) · [`application.py`](../../../01-ai-customer-service/customer-service/app/enterprise/application.py) 说明代码责任、状态门禁及降级。最后交代 库存观测过期时不以报价绕行；显式 SKU 未命中或冲突返回空；撤回后旧索引不能作为答案证据。

## 20 道实现与验证题

### 1. 直接询价的实现和边界是什么？

direct_facts_inquiry 先识别售价库存类请求，报价和采购场景留给采购工具。 建议沿 [`agent.py`](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「直接询价」的验收或反例？

比较问“多少钱”和“买两盒总价多少”的工具范围。 记录输入、所走分支及实际状态。direct_facts_inquiry 先识别售价库存类请求，报价和采购场景留给采购工具。

### 3. 确切 SKU的实现和边界是什么？

Registry 的 sku_code 只接受明确编码。RAG 在候选打分前应用该限制。 建议沿 [`rag.py`](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「确切 SKU」的验收或反例？

给出两个近似商品，比较无范围与单 SKU 范围。 记录输入、所走分支及实际状态。Registry 的 sku_code 只接受明确编码。RAG 在候选打分前应用该限制。

### 5. 范围冲突的实现和边界是什么？

显式 SKU 与原问命中的 SKU 相冲突时求交集，空范围不触发改写。 建议沿 [`tools.py`](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「范围冲突」的验收或反例？

测试请求码和文本中的 SKU 不一致。 记录输入、所走分支及实际状态。显式 SKU 与原问命中的 SKU 相冲突时求交集，空范围不触发改写。

### 7. 检索改写的实现和边界是什么？

改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。 建议沿 [`commerce.py`](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「检索改写」的验收或反例？

用改写注入另一个 SKU，验证授权范围恒定。 记录输入、所走分支及实际状态。改写增加查询变体，原问保留，SKU、角色和版本过滤在改写前完成。

### 9. 融合的实现和边界是什么？

FAISS 和 BM25Plus 分别产生排名，RRF 对每条排名累计 1/(60+rank)，rank 从 1 开始。 建议沿 [`application.py`](../../../01-ai-customer-service/customer-service/app/enterprise/application.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「融合」的验收或反例？

讲清为何不直接加两个不同量纲的原始分数。 记录输入、所走分支及实际状态。FAISS 和 BM25Plus 分别产生排名，RRF 对每条排名累计 1/(60+rank)，rank 从 1 开始。

### 11. 重排的实现和边界是什么？

候选融合后排序。本地 overlap 与远程相关性适配器语义不同。 建议沿 [`agent.py`](../../../01-ai-customer-service/customer-service/app/enterprise/agent.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「重排」的验收或反例？

对照报告里 overlap 可能丢掉弱词项的正确文档。 记录输入、所走分支及实际状态。候选融合后排序。本地 overlap 与远程相关性适配器语义不同。

### 13. 价格库存的实现和边界是什么？

有效售价与库存时间分别校验，陈旧库存暴露为未知。 建议沿 [`rag.py`](../../../01-ai-customer-service/customer-service/app/enterprise/rag.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「价格库存」的验收或反例？

同时给出有效价格和陈旧库存，检查部分结果。 记录输入、所走分支及实际状态。有效售价与库存时间分别校验，陈旧库存暴露为未知。

### 15. 引用的实现和边界是什么？

Finish 同时接收 evidence_ids 和 citations，服务端检查知识版本和证据归属。 建议沿 [`tools.py`](../../../01-ai-customer-service/customer-service/app/enterprise/tools.py) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「引用」的验收或反例？

让模型提交未在工具结果出现的引用，观察拒绝。 记录输入、所走分支及实际状态。Finish 同时接收 evidence_ids 和 citations，服务端检查知识版本和证据归属。

### 17. 恢复的实现和边界是什么？

SqliteSaver 保留任务状态；恢复重绑 Principal，副作用有单独审批。 建议沿 [`commerce.py`](../../../01-ai-customer-service/customer-service/app/enterprise/commerce.py) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「恢复」的验收或反例？

比较同用户合法恢复与跨用户恢复。 记录输入、所走分支及实际状态。SqliteSaver 保留任务状态；恢复重绑 Principal，副作用有单独审批。

### 19. 失败关闭的实现和边界是什么？

完整快照和索引摘要都要通过验证；下载失败或失效版本不能用旧证据兜底。 建议沿 [`application.py`](../../../01-ai-customer-service/customer-service/app/enterprise/application.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「失败关闭」的验收或反例？

模拟快照不完整和索引内容被改。 记录输入、所走分支及实际状态。完整快照和索引摘要都要通过验证；下载失败或失效版本不能用旧证据兜底。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

01 local SQLite; Integrated shared API :8004; optional paid adapters disabled in examples. 在隔离导航从 04 发布合成保温杯说明，在 01 按 SKU 提问并打开最终引用。单独运行可使用 Standalone 合成目录，Integrated 需要共享身份映射、目录及快照 API。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

FAISS 和 BM25Plus 分别产生排名，RRF 对每条排名累计 1/(60+rank)，rank 从 1 开始。 product_facts → SKU、observed_at、price、available；knowledge_search → 版本化来源；finish → evidence_ids、citations、gaps。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

Registry 的 sku_code 只接受明确编码。RAG 在候选打分前应用该限制。 Finish 同时接收 evidence_ids 和 citations，服务端检查知识版本和证据归属。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

库存观测过期时不以报价绕行；显式 SKU 未命中或冲突返回空；撤回后旧索引不能作为答案证据。 SqliteSaver 保留任务状态；恢复重绑 Principal，副作用有单独审批。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

对照报告里 overlap 可能丢掉弱词项的正确文档。 历史真实合成问答已命中发布知识。离线浏览器验证了 ID/版本；本轮新增明确 SKU 与改写范围回归、120 条合成检索对照。没有真实答案正确率大样本。

## 5 道故障及决策追问

### 26. 如何复盘「陈旧库存导致整条报价失败」？

将时效检查拆在业务事实适配器，库存不确认时保留可证实售价。 可核对 commerce.py；企业测试覆盖价格、库存和工具预算。 单个业务用例，未验证上游所有库存来源。

### 27. 如何复盘「模糊检索误混不同 SKU」？

在计分前交叉约束显式 SKU 与活跃知识范围，空范围短路改写。 可核对 test_rag_explicit_scope.py 和离线 120 条对照。 显式参数无法自动消解任意对话指代。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

01 local SQLite; Integrated shared API :8004; optional paid adapters disabled in examples. 接着核对契约与身份。product_facts → SKU、observed_at、price、available；knowledge_search → 版本化来源；finish → evidence_ids、citations、gaps。

### 29. 如何向面试官解释截图与真实调用证据的范围？

历史真实合成问答已命中发布知识。离线浏览器验证了 ID/版本；本轮新增明确 SKU 与改写范围回归、120 条合成检索对照。没有真实答案正确率大样本。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

库存观测过期时不以报价绕行；显式 SKU 未命中或冲突返回空；撤回后旧索引不能作为答案证据。 模拟快照不完整和索引内容被改。

## 容易受到质疑的内容和补强建议

历史真实合成问答已命中发布知识。离线浏览器验证了 ID/版本；本轮新增明确 SKU 与改写范围回归、120 条合成检索对照。没有真实答案正确率大样本。 复习「重排」的对照实验与「模糊检索误混不同 SKU」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

直接询价图展示的是 Integrated 模式的工具范围约束。模型仍选择工具；通用指代消解及自动分解没有代表性验收。

The direct-facts guard restricts tool selection in Integrated mode. General conversational rewriting and automatic decomposition remain unverified.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
