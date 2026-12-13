# Résumé / 企业数字素材管理与交付系统

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**企业数字素材管理与交付系统** · React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage

多个业务入口重复重试时不能产生多套素材，文件与 SKU、审核状态及来源需可核对。 ai-sale-course-main。保留原素材和存储功能，平台扩展跨入口收据、幂等、服务身份及 04 送审。

- 视频键由任务、切片序号和 SKU 派生，用于识别业务投递。
- 摘要使用实际 MP4 字节，区别相同业务键下的不同内容。
- 回执持久化交付版本、SKU、来源和素材引用。
- 本地测试用可写目录；配置不可用时接收接口拒绝。

历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。

## English project entry

**Digital Asset Management and Delivery** · React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage

Asset ingestion must tolerate repeated transfers and keep the stored bytes, SKU and source task independently verifiable. Reused ai-sale storage and materials code. Added platform-specific receipts, scoped delivery and the review handoff.

- 02 metadata or 03 MP4.
- Check SKU, digest and replay.
- Store and review asset.
- Explicit handoff to 04.

Earlier synthetic checks verified download integrity, replay, conflicting-byte rejection and review gating.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- 摘要使用实际 MP4 字节，区别相同业务键下的不同内容。
- 回执持久化交付版本、SKU、来源和素材引用。
- 本地测试用可写目录；配置不可用时接收接口拒绝。

- 02 metadata or 03 MP4.
- Check SKU, digest and replay.
- Store and review asset.
### LLM Application Engineer

- 本地测试用可写目录；配置不可用时接收接口拒绝。
- 文件写入与数据库记录有明确异常清理边界。
- 03 写文件和登记权限与运营文本服务独立。

- Check SKU, digest and replay.
- Store and review asset.
- Explicit handoff to 04.
### Forward Deployed Engineer (FDE)

- 确认下载内容，而非只检查回执文字。
- 素材审核通过与发布可信知识是两次判定。
- 切片计划、源任务和摘要保持可追溯。

- Store and review asset.
- Explicit handoff to 04.
- 02 metadata or 03 MP4.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

使用稳定交付键、内容摘要与补偿清理。对象存储和数据库之间没有分布式事务。

Use stable delivery identity, content hashing and compensating object cleanup. This does not constitute exactly-once delivery.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
