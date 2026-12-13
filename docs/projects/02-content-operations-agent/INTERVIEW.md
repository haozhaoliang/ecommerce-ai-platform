# Interview guide / 人机协同式电商内容运营 Agent

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

运营需要在模型生成过程中调整主题与文风，并能在确认后把同版本内容交付给素材中心。 xiaohongshu_v2-main。复用图和界面，平台集成服务身份、SKU 交付和用量台账。 公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。

## 3 分钟项目介绍

按角色（运营人员、审稿人、素材审核人员）、实际运行路径、一个可重现异常和验证证据展开。启动 02、独立 PostgreSQL 和共享认证，设置文本与图片为离线。选择候选主题、审阅草稿。交付用例额外配置商品和 SKU 及专用身份。 复盘 人工驳回后需要继续同一草稿 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#interrupt-and-postgresql-resume)。以 start/state/resume 以 thread_id 定位状态；可选 product_id、sku_id、delivery_version；resume 使用 select_topic、approve、reject。 为入口，沿着 [`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) · [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) · [`utils.py`](../../../02-content-agent/app/graph/utils.py) · [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) · [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py) 说明代码责任、状态门禁及降级。最后交代 驳回回草稿节点；缺 product/SKU 其中一项拒绝；无服务身份不匿名交付；显式离线用量独立记录。

## 20 道实现与验证题

### 1. 工作流与 Agent的实现和边界是什么？

外层 LangGraph 是有模型节点的确定性业务流程，人工节点不是独立决策 Agent。 建议沿 [`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「工作流与 Agent」的验收或反例？

指出 topic_selection 子图与主图边界。 记录输入、所走分支及实际状态。外层 LangGraph 是有模型节点的确定性业务流程，人工节点不是独立决策 Agent。

### 3. 检查点的实现和边界是什么？

PostgreSQL 保存线程状态，thread_id 标记中断位置。 建议沿 [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「检查点」的验收或反例？

观察恢复前后的 state 响应。 记录输入、所走分支及实际状态。PostgreSQL 保存线程状态，thread_id 标记中断位置。

### 5. 选题中断的实现和边界是什么？

先写候选再 interrupt 等待用户选择，避免系统替用户确认。 建议沿 [`utils.py`](../../../02-content-agent/app/graph/utils.py) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「选题中断」的验收或反例？

区分 topic 子图里的 interrupt 与主图审稿。 记录输入、所走分支及实际状态。先写候选再 interrupt 等待用户选择，避免系统替用户确认。

### 7. 人工驳回的实现和边界是什么？

Command 根据拒绝和反馈跳回 write_draft。 建议沿 [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「人工驳回」的验收或反例？

跟踪同一线程两轮草稿。 记录输入、所走分支及实际状态。Command 根据拒绝和反馈跳回 write_draft。

### 9. 身份的实现和边界是什么？

注册与登录代理共享 auth，02 用匹配的签名配置读取共享 token。 建议沿 [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「身份」的验收或反例？

启动独立共享服务后才测试注册。 记录输入、所走分支及实际状态。注册与登录代理共享 auth，02 用匹配的签名配置读取共享 token。

### 11. 线程隔离的实现和边界是什么？

工作流接口基于绑定身份定位线程。 建议沿 [`workflow.py`](../../../02-content-agent/app/api/v1/workflow.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「线程隔离」的验收或反例？

尝试用第二个合成账号访问其他线程，应被拒。 记录输入、所走分支及实际状态。工作流接口基于绑定身份定位线程。

### 13. 图像策略的实现和边界是什么？

图片和文本提供方分别显式设置，文本通过不代表真实图像已生成。 建议沿 [`workflow.py`](../../../02-content-agent/app/graph/workflow.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「图像策略」的验收或反例？

检查离线用量台账。 记录输入、所走分支及实际状态。图片和文本提供方分别显式设置，文本通过不代表真实图像已生成。

### 15. 交付前提的实现和边界是什么？

交付同时需要 Product ID 和 SKU ID，缺两者表示未请求。 建议沿 [`utils.py`](../../../02-content-agent/app/graph/utils.py) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「交付前提」的验收或反例？

验证无交付配置也能走选题。 记录输入、所走分支及实际状态。交付同时需要 Product ID 和 SKU ID，缺两者表示未请求。

### 17. 服务身份的实现和边界是什么？

交付节点换取短期 bearer 并请求 05，匿名路径不可用。 建议沿 [`delivery.py`](../../../02-content-agent/app/graph/nodes/delivery.py) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「服务身份」的验收或反例？

缺身份时观察明确失败。 记录输入、所走分支及实际状态。交付节点换取短期 bearer 并请求 05，匿名路径不可用。

### 19. 工作流重放的实现和边界是什么？

交付使用线程、SKU、版本等稳定标识，服务端判断相同内容与冲突。 建议沿 [`usage_ledger.py`](../../../02-content-agent/app/services/usage_ledger.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「工作流重放」的验收或反例？

复用结果而非重新生成并重复入库。 记录输入、所走分支及实际状态。交付使用线程、SKU、版本等稳定标识，服务端判断相同内容与冲突。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

02 frontend :3002; API :8002; PostgreSQL checkpointer; shared /api/auth; 05 API for delivery. 启动 02、独立 PostgreSQL 和共享认证，设置文本与图片为离线。选择候选主题、审阅草稿。交付用例额外配置商品和 SKU 及专用身份。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

注册与登录代理共享 auth，02 用匹配的签名配置读取共享 token。 start/state/resume 以 thread_id 定位状态；可选 product_id、sku_id、delivery_version；resume 使用 select_topic、approve、reject。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

PostgreSQL 保存线程状态，thread_id 标记中断位置。 交付同时需要 Product ID 和 SKU ID，缺两者表示未请求。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

驳回回草稿节点；缺 product/SKU 其中一项拒绝；无服务身份不匿名交付；显式离线用量独立记录。 交付节点换取短期 bearer 并请求 05，匿名路径不可用。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

尝试用第二个合成账号访问其他线程，应被拒。 公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。

## 5 道故障及决策追问

### 26. 如何复盘「人工驳回后需要继续同一草稿」？

通过 checkpoint 和 Command 回到写作节点并携带反馈。 可核对 graph/workflow.py；已有离线状态恢复记录。 不同进程持久化需要同一可访问 PostgreSQL。

### 27. 如何复盘「文案审核通过与商品素材入库是不同动作」？

版本与 SKU 同时传给专用交付节点，进入 05 待审核。 可核对 graph/nodes/delivery.py；历史真实文本到 05。 图片通道依然需要独立验收。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

02 frontend :3002; API :8002; PostgreSQL checkpointer; shared /api/auth; 05 API for delivery. 接着核对契约与身份。start/state/resume 以 thread_id 定位状态；可选 product_id、sku_id、delivery_version；resume 使用 select_topic、approve、reject。

### 29. 如何向面试官解释截图与真实调用证据的范围？

公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

驳回回草稿节点；缺 product/SKU 其中一项拒绝；无服务身份不匿名交付；显式离线用量独立记录。 复用结果而非重新生成并重复入库。

## 容易受到质疑的内容和补强建议

公开截图显示第一次选题中断。历史真实文本经过选题、草稿和人工环节后交付 05，配图离线。真实配图暂无验收。 复习「线程隔离」的对照实验与「文案审核通过与商品素材入库是不同动作」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

补充说明 AsyncPostgresSaver 以 thread_id 保存中断状态，两个 interrupt 由人工决定。文本和图片 Provider 独立。

Explain the two human interrupts and thread-scoped PostgreSQL checkpoints. Text and image provider settings are independent.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
