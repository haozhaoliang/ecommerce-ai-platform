# Run gallery / 实际运行截图

Images show specific local states from synthetic-data runs. They do not establish that services run together or that a provider delivered a particular quality level. File hashes and run identifiers in the synthetic examples refer only to test fixtures. No production data, credentials or private accounts are shown.

截图来自合成数据环境的实际执行。不同图片来自不同时间和配置，不能用来证明所有服务同时运行或模型效果。测试 ID 和哈希均来自合成夹具。

| UI | Screenshot and scope |
| --- | --- |
| Portal / 统一门户 | [Module status cards](portal-module-status.png) · Existing portal session. Shows HTTP health and stopped services without interpreting liveness as end-to-end readiness. |
| 01 Customer service / 客服 | [Final knowledge citation](offline-citation.png) · Offline browser run. The source is a published synthetic product description with an ID and version. |
| 02 Content Agent / 运营 Agent | [Human topic-selection gate](02-topic-review.png) · Captured for this update with an isolated database, synthetic topic and explicit offline text provider. |
| 03 Live clipping / 直播切片 | [Clip delivery receipt](clip-delivery.png) · Earlier synthetic-clip delivery and SKU binding. |
| 04 Data governance / 数据中台 | [Publication and review queue](04-knowledge-publication.png) · Earlier synthetic records show published, pending and rejected states. |
| 05 Asset center / 素材中心 | [Pending clip asset](05-clip-asset-review.png) · Earlier synthetic cross-module delivery. SKU, clip range, byte size and checksum are visible. |
| 06 Sales assessment / 销售考核 | [Offline draft pending review](06-assessment-draft.png) · Earlier synthetic quiz list shows the review gate and explicit offline generation mode. |
| 07 MCP platform / MCP 平台 | [Gateway service health](07-mcp-health.png) · Model gateway, RAG, memory and prompt health response. This is a service check. |
| 08 Training utilities / 训练工具 | [Offline status screen](08-training-status.png) · Captured for this documentation update. The page states that no training was run. |

Portal states distinguish which modules were running at capture time.

![Portal module status from a local session](portal-module-status.png)

The 05 receipt connects delivered bytes to a known synthetic SKU.

![Pending clip asset with checksum and review state](05-clip-asset-review.png)

See [verification scope](../public/VERIFICATION.md) for the difference between historical real-provider acceptance and offline workflow checks.
