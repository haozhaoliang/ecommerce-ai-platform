# Architecture and technical deep dive / 企业数字素材管理与交付系统

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

多个业务入口重复重试时不能产生多套素材，文件与 SKU、审核状态及来源需可核对。 Asset ingestion must tolerate repeated transfers and keep the stored bytes, SKU and source task independently verifiable.

## Runtime and contracts

React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage. UI :3005; shared API :8004; PostgreSQL; writable local or configured object storage.. generated 与 clips 接收交付；回执记录 SKU、版本、摘要、素材 ID 和审核状态；submit-knowledge 创建 04 待审。

[`asset_governance.py`](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py) · [`materials.py`](../../../shared/ai-sale-suite/backend/app/routers/materials.py) · [`commerce_flow.py`](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py) · [`tos_service.py`](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [`__init__.py`](../../../shared/ai-sale-suite/backend/app/deps/__init__.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### SKU, media and delivery data model

The generated delivery record points to product and SKU and carries a JSON list of asset IDs. For clips the media asset URI points to a Material preview, whose oss_key identifies the object; neither link is a declared FK.

GeneratedDelivery 持有商品和 SKU 外键，素材 ID 保存在 JSON 集合。视频 MediaAsset 的 URI 指向 Material 预览，后者用 oss_key 定位文件；这些关联不是声明的外键。

[Mermaid](diagrams/delivery-er.mmd) · [SVG](diagrams/delivery-er.svg) · [commerce_flow.py L47](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L47) · [commerce_flow.py L84](../../../shared/ai-sale-suite/backend/app/models/commerce_flow.py#L84) · [asset_governance.py L325](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L325)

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

### MP4 receipt, digest and compensation

After validation, the handler compares the byte digest with the stable task/clip/SKU key. Storage write and database transaction are separate. Rollback and object deletion are compensation and do not guarantee exactly-once semantics.

校验完成后，接口用任务、切片和 SKU 组成稳定键，再比较文件字节摘要。写文件与数据库提交是两个边界，失败时补偿删除；不具备分布式事务或 Exactly-Once 保证。

[Mermaid](diagrams/clip-idempotency.mmd) · [SVG](diagrams/clip-idempotency.svg) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [tos_service.py](../../../shared/ai-sale-suite/backend/app/services/tos_service.py) · [test_stage5_clip_delivery.py](../../../tests/test_stage5_clip_delivery.py)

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

### 02 and 03 service identities and intake API

The text path stores content and external image references; it does not copy remote media. The clip path sends actual bytes and checks permissions at the shared receiver. Review is a separate human action.

文案路径保存文本和配图引用，不抓取外部文件。视频路径上传真实字节，在共享接收端校验权限。素材审核另由人工发起。

[Mermaid](diagrams/producer-auth.mmd) · [SVG](diagrams/producer-auth.svg) · [delivery.py](../../../02-content-agent/app/graph/nodes/delivery.py) · [delivery.py L98](../../../03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L36](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L36) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257)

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

### Review state and separate knowledge handoff

The asset review and publication fields are independent. submit-knowledge locks the delivery, requires all referenced assets approved, and creates a pending 04 document with provenance. Asset publication itself does not publish knowledge.

素材 review_status 和 publish_status 独立。submit-knowledge 锁定交付记录，要求关联素材全部获批，再生成带来源的 04 待审资料。素材发布不会直接发布知识。

[Mermaid](diagrams/asset-review.mmd) · [SVG](diagrams/asset-review.svg) · [asset_governance.py L115](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L115) · [asset_governance.py L186](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L186) · [asset_governance.py L199](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L199) · [asset_governance.py L212](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L212)

```mermaid
stateDiagram-v2
  [*] --> Pending: received, publication draft
  Pending --> Approved: review approved
  Pending --> Rejected: review rejected
  Rejected --> Approved: later approval
  Approved --> Published: explicit asset publish
  Published --> Withdrawn: asset withdraw
  Approved --> KnowledgePending: submit delivery, all assets approved
  Published --> KnowledgePending: submit delivery, all assets approved
  KnowledgePending --> KnowledgePending: same delivery returns document_id
  note right of KnowledgePending
    04 reviews text separately.
    No knowledge publication or embedding here.
  end note
```

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 稳定键 | 视频键由任务、切片序号和 SKU 派生，用于识别业务投递。 | 为什么不能只用文件名作为键？ |
| 本地存储 | 本地测试用可写目录；配置不可用时接收接口拒绝。 | 从 503 区分共享后端存活与存储配置。 |
| 真实下载 | 确认下载内容，而非只检查回执文字。 | 用 SHA-256 验证两端字节。 |

## Technical Deep Dive

### 稳定键

视频键由任务、切片序号和 SKU 派生，用于识别业务投递。

讨论与验证。为什么不能只用文件名作为键？

### 内容摘要

摘要使用实际 MP4 字节，区别相同业务键下的不同内容。

讨论与验证。改变字节和保持文件名时返回什么？

### 回执

回执持久化交付版本、SKU、来源和素材引用。

讨论与验证。说明检测重复后返回何种结果。

### 本地存储

本地测试用可写目录；配置不可用时接收接口拒绝。

讨论与验证。从 503 区分共享后端存活与存储配置。

### 事务失败

文件写入与数据库记录有明确异常清理边界。

讨论与验证。用历史故障注入区分文件写失败和数据库失败。

### 权限

03 写文件和登记权限与运营文本服务独立。

讨论与验证。解释为什么 02 身份不能冒充视频服务。

### 真实下载

确认下载内容，而非只检查回执文字。

讨论与验证。用 SHA-256 验证两端字节。

### 治理状态

素材审核通过与发布可信知识是两次判定。

讨论与验证。操作 05 审核然后检查 04 仍待审。

### 来源元数据

切片计划、源任务和摘要保持可追溯。

讨论与验证。缺知识正文时解释为何不能凭元数据回答商品问题。

### 远端存储

本地成功只覆盖当前存储方案。

讨论与验证。说明对象存储部署需要验证的凭证、策略和故障回收。

## Engineering cases / 工程案例

### 网络重试重复交付

- 实现。同键同文件复用原收据，同键异内容 409。
- 证据。asset_governance.py；test_stage5_clip_delivery.py。
- 限制。不保证跨存储提供商的行为一致。

### 存储缺失导致 503

- 实现。用明确错误避免出现只有治理记录而无可用文件的半成功。
- 证据。05 历史本地存储复测及 MP4 下载。
- 限制。真实对象存储接入需要目标环境验收。

## Evidence and implementation limits

历史已验证文件字节一致，同键同文件重放、同键异内容冲突和待审核门禁。远端对象存储仍需验收。 Earlier synthetic checks verified download integrity, replay, conflicting-byte rejection and review gating.

ai-sale-course-main。保留原素材和存储功能，平台扩展跨入口收据、幂等、服务身份及 04 送审。 Reused ai-sale storage and materials code. Added platform-specific receipts, scoped delivery and the review handoff.
