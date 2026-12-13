# 企业数字素材管理与交付系统

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/05-sku-asset-delivery/)

![交付回执与重放](../../portfolio/artwork/05-overview-zh.svg)

素材获批与送知识审核是两个动作。文件写入与数据库持久化之间有失败补偿边界。

[历史合成切片 · 待审核和摘要](../../screenshots/05-clip-asset-review.png)

### 业务场景与设计

- **目标用户** · 数字素材管理员、内容生产者和素材审核员
- **业务痛点** · 同一任务重试可能重复写入文件；返回的回执必须能追到原始字节，素材获批后还需独立送知识审核。
- **解决方案与选型** · 分别哈希交付身份和文件字节，以幂等键处理重放与冲突。事务失败时补偿文件写入。

**如何复现此流程** · 打开来自 03 的待审回执，下载文件核对摘要，批准后再点送知识审核。

**个人工程贡献** · 集成跨模块回执、SKU、受限交付身份和 04 送审链路。

**已有工程验证** · 离线浏览器验收对比 03 输入、05 下载文件和交付回执中的哈希。

**已知限制** · 公开截图展示待审核切片回执、文件大小和摘要。

#### 技术栈各负责什么

| 技术 | 在 05 中的职责 |
| --- | --- |
| [FastAPI / Multipart](../../../docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | 接收 03 导出的 MP4 和任务、切片、SKU 信息。 |
| [Service Identity / SKU](../../../docs/projects/05-sku-asset-delivery/diagrams/producer-auth.mmd) | 02 和 03 各自使用受限服务身份，接收端校验目标 SKU 与文件。 |
| [SHA-256](../../../docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | 交付业务字段生成幂等键，文件字节另行计算摘要。 |
| [Object Storage / PostgreSQL](../../../docs/projects/05-sku-asset-delivery/diagrams/delivery-er.mmd) | 可使用已配置本地或对象存储。数据库事务保存素材、媒体、回执和审计。 |
| [Rollback / Compensation](../../../docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | 数据库提交失败时回滚并删除本次写入对象，唯一键冲突时重读获胜回执。 |
| [Human Review / 04](../../../docs/projects/05-sku-asset-delivery/diagrams/asset-review.mmd) | 素材先进入人工审核，再通过独立动作提交 04 知识审核。 |

![切片交付与幂等决策](../../portfolio/artwork/05-intake-zh.svg)

![存储、事务与失败补偿](../../portfolio/artwork/05-compensation-zh.svg)
<!-- /portfolio -->

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../05-ai-asset-center/README_CN.md)

多个业务入口重复重试时不能产生多套素材，文件与 SKU、审核状态及来源需可核对。

## 最短操作路径

用 03 已完成任务交付合成 MP4，查看 pending/draft 收据，下载比较摘要；审批后可送 04。

![企业数字素材管理与交付系统 running example](../../screenshots/05-clip-asset-review.png)

## 技术架构与执行机制

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### SKU、素材、文件与交付回执

GeneratedDelivery 持有商品和 SKU 外键，素材 ID 保存在 JSON 集合。视频 MediaAsset 的 URI 指向 Material 预览，后者用 oss_key 定位文件；这些关联不是声明的外键。

[Mermaid](diagrams/delivery-er.mmd) · [SVG](diagrams/delivery-er.svg) · [commerce_flow.py L47](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L47) · [commerce_flow.py L84](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L84) · [asset_governance.py L325](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L325)

![SKU、素材、文件与交付回执](diagrams/delivery-er.svg)

<details>
<summary>查看原生 Mermaid</summary>

```mermaid
---
config:
  themeCSS: ".edgeLabel text{fill:#162636!important}.edgeLabel rect{fill:#EDF4F8!important;opacity:1}"
---
erDiagram
  PRODUCT ||--o{ SKU : has
  PRODUCT ||--o{ GENERATED_DELIVERY : receipt_product
  SKU ||--o{ GENERATED_DELIVERY : receipt_sku
  SKU ||--o{ MEDIA_ASSET : asset_sku
  GENERATED_DELIVERY }o..o{ MEDIA_ASSET : asset_ids_json
  MEDIA_ASSET }o..o| MATERIAL : preview_uri
  MATERIAL }o..o| STORED_OBJECT : oss_key
  GENERATED_DELIVERY {
    string id PK
    string task_id
    string sku_id FK
    string product_id FK
    string payload_digest
    int version
    string document_id FK
  }
  MEDIA_ASSET {
    string id PK
    string sku_id FK
    string review_status
    string publish_status
  }
```

</details>

### MP4 回执、SHA-256 与补偿清理

校验完成后，接口用任务、切片和 SKU 组成稳定键，再比较文件字节摘要。写文件与数据库提交是两个边界，失败时补偿删除；不具备分布式事务或 Exactly-Once 保证。

[Mermaid](diagrams/clip-idempotency.mmd) · [SVG](diagrams/clip-idempotency.svg) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [tos_service.py](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [test_stage5_clip_delivery.py](../../../tests/test_stage5_clip_delivery.py)

![MP4 回执、SHA-256 与补偿清理](diagrams/clip-idempotency.svg)

<details>
<summary>查看原生 Mermaid</summary>

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  IN["Multipart MP4 bound to task, clip, SKU"] --> CHECK{"Identity, SKU, file and storage valid?"}
  CHECK -->|no| ERR["403 / 404 / 413 / 422 / 503"]:::error
  CHECK -->|yes| K["key = SHA-256 JSON(live-clip, task, clip, SKU)<br/>digest = SHA-256(file bytes)"]
  K --> Q{"Existing GeneratedDelivery by key?"}
  Q -->|"same digest"| REPLAY["Return prior receipt · created=false"]
  Q -->|"different digest"| CONFLICT["409 conflict"]:::error
  Q -->|"absent"| STORE["upload_object<br/>local directory or configured TOS"]:::tool
  STORE -->|write fails| NO["500 · no committed receipt"]:::error
  STORE -->|"bytes stored"| TX["DB transaction: Material + MediaAsset<br/>GeneratedDelivery + audit"]
  TX -->|commit| RESULT["Return receipt and file_sha256"]
  TX -->|failure| CL["Rollback + delete new object"]:::control
  CL -->|"unique key race"| REREAD{"Re-read winning receipt"}
  REREAD -->|same digest| REPLAY
  REREAD -->|different or absent| CONFLICT
  CL -->|"other error"| FAIL["Propagate error"]:::error
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### 02、03 双入口与服务身份

文案路径保存文本和配图引用，不抓取外部文件。视频路径上传真实字节，在共享接收端校验权限。素材审核另由人工发起。

[Mermaid](diagrams/producer-auth.mmd) · [SVG](diagrams/producer-auth.svg) · [delivery.py](../../../02-content-agent/app/graph/nodes/delivery.py) · [delivery.py L98](../../../03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L36](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L36) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257)

![02、03 双入口与服务身份](diagrams/producer-auth.svg)

<details>
<summary>查看原生 Mermaid</summary>

```mermaid
sequenceDiagram
  participant B as 02 approved content workflow
  participant V as 03 completed task proxy
  participant A as Shared auth
  participant I as Shared 05 intake
  participant D as PostgreSQL and file storage
  B->>A: Login as scoped content service
  A-->>B: Bearer access token
  B->>I: POST /api/asset-governance/generated
  I->>D: Text and image refs, pending assets and receipt
  V->>A: Login as scoped clipping service
  A-->>V: Bearer access token
  V->>I: POST /api/asset-governance/clips
  I->>D: Validated MP4 bytes and transaction
  I-->>V: Receipt and digest
```

</details>

</details>

## 角色与技术栈

运营、视频剪辑及素材审核员. React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 代码与契约

[`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) · [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py)

generated 与 clips 接收交付；回执记录 SKU、版本、摘要、素材 ID 和审核状态；submit-knowledge 创建 04 待审。

## 工程难点

- **稳定键**。视频键由任务、切片序号和 SKU 派生，用于识别业务投递。
- **内容摘要**。摘要使用实际 MP4 字节，区别相同业务键下的不同内容。
- **回执**。回执持久化交付版本、SKU、来源和素材引用。
- **本地存储**。本地测试用可写目录；配置不可用时接收接口拒绝。

- **网络重试重复交付**。同键同文件复用原收据，同键异内容 409。
- **存储缺失导致 503**。用明确错误避免出现只有治理记录而无可用文件的半成功。

## 证据范围与贡献

历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。

ai-sale-course-main。保留原素材和存储功能，平台扩展跨入口收据、幂等、服务身份及 04 送审。

同标识异内容 409；空文件与存储不可用受接口校验；素材批准后仍需知识正文审核。
