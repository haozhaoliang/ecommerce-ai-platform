# Interview guide / 企业商品知识治理与发布平台

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

商品说明和来源可能混杂。必须审核经核对的正文，发布、撤回均应及时影响客服和考核消费。 ai-sale-course-main 与共享前端。平台扩展 SKU 关联、发布快照、撤回验证与前端入口。 已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。

## 3 分钟项目介绍

按角色（数据管理员、知识审核员、客服和考核消费者）、实际运行路径、一个可重现异常和验证证据展开。启动 04 和共享后端，从 05 接收合成资料，补正文、批准、发布，再查看 01 引用或执行撤回。 复盘 素材元数据容易被误当成客服知识 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#01-trusted-snapshot-synchronization)。以 documents/review、publish、withdraw；GET /api/commerce-flow/knowledge/snapshot 返回 complete 与 documents。 为入口，沿着 [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) · [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) · [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py) 说明代码责任、状态门禁及降级。最后交代 空正文不能发布；未审批、拒绝和撤回都不进入可信快照；缺迁移要按 SQL 版本升级。

## 20 道实现与验证题

### 1. 来源和正文的实现和边界是什么？

交付标识和视频元数据可追溯，独立正文决定客服可用内容。 建议沿 [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「来源和正文」的验收或反例？

拿只有 MP4 摘要的记录测试批准。 记录输入、所走分支及实际状态。交付标识和视频元数据可追溯，独立正文决定客服可用内容。

### 3. 知识生命周期的实现和边界是什么？

pending、approved、published 和 withdrawn 由服务端约束。 建议沿 [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「知识生命周期」的验收或反例？

解释为什么不能从 pending 直接发布。 记录输入、所走分支及实际状态。pending、approved、published 和 withdrawn 由服务端约束。

### 5. 版本的实现和边界是什么？

知识发布模型维护 ID 和版本，消费侧以版本核对引用。 建议沿 [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「版本」的验收或反例？

在 01 的证据面板查看 ID 和版本。 记录输入、所走分支及实际状态。知识发布模型维护 ID 和版本，消费侧以版本核对引用。

### 7. 权限的实现和边界是什么？

knowledge.public 门控可信快照，知识审核权限独立。 建议沿 [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「权限」的验收或反例？

比较匿名、审核用户和消费身份。 记录输入、所走分支及实际状态。knowledge.public 门控可信快照，知识审核权限独立。

### 9. 撤回的实现和边界是什么？

撤回使知识失去已发布且已验证资格，保留来源以供审计。 建议沿 [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「撤回」的验收或反例？

撤回后重取快照，确认无原版本。 记录输入、所走分支及实际状态。撤回使知识失去已发布且已验证资格，保留来源以供审计。

### 11. 完整快照的实现和边界是什么？

complete 代表消费方能据此同步完整可信集合。 建议沿 [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/routers/commerce_flow.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「完整快照」的验收或反例？

缺 complete 时观察失败关闭。 记录输入、所走分支及实际状态。complete 代表消费方能据此同步完整可信集合。

### 13. 去重的实现和边界是什么？

兼容旧资料的可空幂等键用于防重复导入。 建议沿 [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「去重」的验收或反例？

核对迁移、ORM 和旧数据。 记录输入、所走分支及实际状态。兼容旧资料的可空幂等键用于防重复导入。

### 15. 检索分层的实现和边界是什么？

共享 pgvector 适配器和 01本地 FAISS 是不同边界。 建议沿 [`rag_distiller.py`](../../../shared/ai-sale-suite/backend/app/services/rag_distiller.py) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「检索分层」的验收或反例？

分别说明向量探针对哪一端生效。 记录输入、所走分支及实际状态。共享 pgvector 适配器和 01本地 FAISS 是不同边界。

### 17. 提炼的实现和边界是什么？

有配置时可用模型辅助产出候选，后续人工审批继续执行。 建议沿 [`commerce_embedding.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_embedding.py) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「提炼」的验收或反例？

区分规则回退和真实模型结果。 记录输入、所走分支及实际状态。有配置时可用模型辅助产出候选，后续人工审批继续执行。

### 19. 迁移的实现和边界是什么？

结构变更走项目迁移文件，不能通过丢弃旧数据处理。 建议沿 [`commerce_reranker.py`](../../../shared/ai-sale-suite/backend/app/services/commerce_reranker.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「迁移」的验收或反例？

以审核列表缺列为排查例。 记录输入、所走分支及实际状态。结构变更走项目迁移文件，不能通过丢弃旧数据处理。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

UI :3004; shared :8004; PostgreSQL/pgvector; reviewed identity and migrations. 启动 04 和共享后端，从 05 接收合成资料，补正文、批准、发布，再查看 01 引用或执行撤回。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

撤回使知识失去已发布且已验证资格，保留来源以供审计。 documents/review、publish、withdraw；GET /api/commerce-flow/knowledge/snapshot 返回 complete 与 documents。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

pending、approved、published 和 withdrawn 由服务端约束。 共享 pgvector 适配器和 01本地 FAISS 是不同边界。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

空正文不能发布；未审批、拒绝和撤回都不进入可信快照；缺迁移要按 SQL 版本升级。 有配置时可用模型辅助产出候选，后续人工审批继续执行。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

缺 complete 时观察失败关闭。 已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。

## 5 道故障及决策追问

### 26. 如何复盘「素材元数据容易被误当成客服知识」？

发布前验证可独立用于回答的正文，原来源与版本继续保留。 可核对 commerce_flow.py；离线 04 补写、审批及发布检查。 正文质量仍须人工判断。

### 27. 如何复盘「撤回后客服可能沿用历史快照」？

共享快照排除撤回记录，消费方同步失败不能引用旧证据。 可核对 commerce_flow.py 与 01 application.py，历史回流测试。 公开环境未做多实例压测。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

UI :3004; shared :8004; PostgreSQL/pgvector; reviewed identity and migrations. 接着核对契约与身份。documents/review、publish、withdraw；GET /api/commerce-flow/knowledge/snapshot 返回 complete 与 documents。

### 29. 如何向面试官解释截图与真实调用证据的范围？

已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

空正文不能发布；未审批、拒绝和撤回都不进入可信快照；缺迁移要按 SQL 版本升级。 以审核列表缺列为排查例。

## 容易受到质疑的内容和补强建议

已有合成浏览器发布、撤回和 01 消费验证。历史 VLM 名单识别与知识提炼是各自独立样本。 复习「完整快照」的对照实验与「撤回后客服可能沿用历史快照」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

素材批准、知识正文审批、版本发布为独立动作。01 读授权快照，06 在共享后端直接读已发布知识。

Asset review and knowledge publication are separate. 01 fetches a snapshot; 06 reads verified articles within the shared backend.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
