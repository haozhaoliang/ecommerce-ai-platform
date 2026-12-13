# Interview guide / 企业数字素材管理与交付系统

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

多个业务入口重复重试时不能产生多套素材，文件与 SKU、审核状态及来源需可核对。 ai-sale-course-main。保留原素材和存储功能，平台扩展跨入口收据、幂等、服务身份及 04 送审。 历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。

## 3 分钟项目介绍

按角色（运营、视频剪辑及素材审核员）、实际运行路径、一个可重现异常和验证证据展开。用 03 已完成任务交付合成 MP4，查看 pending/draft 收据，下载比较摘要；审批后可送 04。 复盘 网络重试重复交付 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#mp4-receipt-digest-and-compensation)。以 generated 与 clips 接收交付；回执记录 SKU、版本、摘要、素材 ID 和审核状态；submit-knowledge 创建 04 待审。 为入口，沿着 [`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) · [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py) 说明代码责任、状态门禁及降级。最后交代 同标识异内容 409；空文件与存储不可用受接口校验；素材批准后仍需知识正文审核。

## 20 道实现与验证题

### 1. 稳定键的实现和边界是什么？

视频键由任务、切片序号和 SKU 派生，用于识别业务投递。 建议沿 [`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「稳定键」的验收或反例？

为什么不能只用文件名作为键？ 记录输入、所走分支及实际状态。视频键由任务、切片序号和 SKU 派生，用于识别业务投递。

### 3. 内容摘要的实现和边界是什么？

摘要使用实际 MP4 字节，区别相同业务键下的不同内容。 建议沿 [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「内容摘要」的验收或反例？

改变字节和保持文件名时返回什么？ 记录输入、所走分支及实际状态。摘要使用实际 MP4 字节，区别相同业务键下的不同内容。

### 5. 回执的实现和边界是什么？

回执持久化交付版本、SKU、来源和素材引用。 建议沿 [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「回执」的验收或反例？

说明检测重复后返回何种结果。 记录输入、所走分支及实际状态。回执持久化交付版本、SKU、来源和素材引用。

### 7. 本地存储的实现和边界是什么？

本地测试用可写目录；配置不可用时接收接口拒绝。 建议沿 [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「本地存储」的验收或反例？

从 503 区分共享后端存活与存储配置。 记录输入、所走分支及实际状态。本地测试用可写目录；配置不可用时接收接口拒绝。

### 9. 事务失败的实现和边界是什么？

文件写入与数据库记录有明确异常清理边界。 建议沿 [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「事务失败」的验收或反例？

用历史故障注入区分文件写失败和数据库失败。 记录输入、所走分支及实际状态。文件写入与数据库记录有明确异常清理边界。

### 11. 权限的实现和边界是什么？

03 写文件和登记权限与运营文本服务独立。 建议沿 [`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「权限」的验收或反例？

解释为什么 02 身份不能冒充视频服务。 记录输入、所走分支及实际状态。03 写文件和登记权限与运营文本服务独立。

### 13. 真实下载的实现和边界是什么？

确认下载内容，而非只检查回执文字。 建议沿 [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「真实下载」的验收或反例？

用 SHA-256 验证两端字节。 记录输入、所走分支及实际状态。确认下载内容，而非只检查回执文字。

### 15. 治理状态的实现和边界是什么？

素材审核通过与发布可信知识是两次判定。 建议沿 [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「治理状态」的验收或反例？

操作 05 审核然后检查 04 仍待审。 记录输入、所走分支及实际状态。素材审核通过与发布可信知识是两次判定。

### 17. 来源元数据的实现和边界是什么？

切片计划、源任务和摘要保持可追溯。 建议沿 [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「来源元数据」的验收或反例？

缺知识正文时解释为何不能凭元数据回答商品问题。 记录输入、所走分支及实际状态。切片计划、源任务和摘要保持可追溯。

### 19. 远端存储的实现和边界是什么？

本地成功只覆盖当前存储方案。 建议沿 [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「远端存储」的验收或反例？

说明对象存储部署需要验证的凭证、策略和故障回收。 记录输入、所走分支及实际状态。本地成功只覆盖当前存储方案。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

UI :3005; shared API :8004; PostgreSQL; writable local or configured object storage. 用 03 已完成任务交付合成 MP4，查看 pending/draft 收据，下载比较摘要；审批后可送 04。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

文件写入与数据库记录有明确异常清理边界。 generated 与 clips 接收交付；回执记录 SKU、版本、摘要、素材 ID 和审核状态；submit-knowledge 创建 04 待审。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

摘要使用实际 MP4 字节，区别相同业务键下的不同内容。 素材审核通过与发布可信知识是两次判定。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

同标识异内容 409；空文件与存储不可用受接口校验；素材批准后仍需知识正文审核。 切片计划、源任务和摘要保持可追溯。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

解释为什么 02 身份不能冒充视频服务。 历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。

## 5 道故障及决策追问

### 26. 如何复盘「网络重试重复交付」？

同键同文件复用原收据，同键异内容 409。 可核对 asset_governance.py；test_stage5_clip_delivery.py。 不保证跨存储提供商的行为一致。

### 27. 如何复盘「存储缺失导致 503」？

用明确错误避免出现只有治理记录而无可用文件的半成功。 可核对 05 历史本地存储复测及 MP4 下载。 真实对象存储接入需要目标环境验收。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

UI :3005; shared API :8004; PostgreSQL; writable local or configured object storage. 接着核对契约与身份。generated 与 clips 接收交付；回执记录 SKU、版本、摘要、素材 ID 和审核状态；submit-knowledge 创建 04 待审。

### 29. 如何向面试官解释截图与真实调用证据的范围？

历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

同标识异内容 409；空文件与存储不可用受接口校验；素材批准后仍需知识正文审核。 说明对象存储部署需要验证的凭证、策略和故障回收。

## 容易受到质疑的内容和补强建议

历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。 复习「权限」的对照实验与「存储缺失导致 503」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

使用稳定交付键、内容摘要与补偿清理。对象存储和数据库之间没有分布式事务。

Use stable delivery identity, content hashing and compensating object cleanup. This does not constitute exactly-once delivery.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
