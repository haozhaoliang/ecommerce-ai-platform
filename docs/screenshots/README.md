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


## Guided viewing / 按操作看运行页面

1. **03 → 05**. Open the prepared synthetic clip, match the SKU and submit the exported MP4. In 05, inspect the pending asset and compare the file checksum.
   **03 → 05**。打开已完成的合成切片，匹配 SKU 并交付 MP4，在 05 核对待审素材与文件摘要。
2. **05 → 04 → 01**. Approve and hand off the asset. In 04, add a verified customer-facing paragraph and publish. Ask about the exact SKU in 01 and expand the final citation to check its ID and version.
   **05 → 04 → 01**。素材获批后送知识审核，补写并发布对客正文，在 01 输入准确 SKU 后展开最终引用核对 ID 和版本。
3. **04 → 06**. Generate one offline question from approved knowledge and check the reviewer-only preview with a reviewer identity. Try candidate access separately.
   **04 → 06**。用已发布知识生成一道离线题，以复核角色查看预览，再切换考生身份核对权限。
4. **02 / 07 / 08**. Use their independent setup for the editorial review gate, public gateway health and offline data evaluation. Each capture above describes its own experiment or runtime state.
   **02 / 07 / 08**。分别通过独立配置查看内容审核、公开健康检查与离线数据评估。截图图注标明各自的运行或验证范围。

[Local reproduction](../deployment/LOCAL_DEVELOPMENT.md) · [Online screenshot gallery](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/#gallery)

### Standalone 01 offline recording / 01 独立离线录屏

[Browser recording](https://github.com/haozhaoliang/ecommerce-ai-platform/releases/download/v0.3.1/offline-01-catalog-quote.webm) · [Operation result](https://github.com/haozhaoliang/ecommerce-ai-platform/releases/download/v0.3.1/offline-01-catalog-quote.json)

The recording exercises the real 01 browser workspace and standalone synthetic commerce APIs. It searches the synthetic catalog, selects `COFFEE-LIGHT-10`, adds two units to a virtual list and quotes ¥178.00 against a ¥200 budget. Both HTTP requests returned 200. The mock Provider was configured and external model calls were zero.

录屏测试 01 独立模式的本地页面和合成目录 API。选择 `COFFEE-LIGHT-10`，在虚拟清单设为 2 件、预算 ¥200，再计价得到 ¥178.00。搜索和报价请求均返回 200。该录屏的验证范围是商品搜索和确定性报价。

To reproduce without the shared database, install the locked 01 environment and run these commands from the repository root. Then use the customer demo entry, search for `浅烘焙咖啡`, add the exact SKU, set quantity and budget, and click `重新计价`. Stop Uvicorn with Ctrl+C.

无需共享库即可复现。安装 01 的锁定依赖后，从仓库根目录执行以下命令。选择「客户演示」，搜索「浅烘焙咖啡」，以准确 SKU 加入虚拟清单，填写数量与预算后点击「重新计价」。最后用 Ctrl+C 关闭服务。

```bash
cd 01-ai-customer-service/customer-service
demo_state="$(mktemp -d)"
CS_MODE=standalone CS_DEMO_IDENTITIES=1 CS_ALLOW_PAID_API=0 \
CS_ALLOW_LANGSMITH_UPLOAD=0 CS_EMBEDDING_PROVIDER=test-hash LLM_PROVIDER=mock \
CS_RUNTIME_DIR="$demo_state" uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```
