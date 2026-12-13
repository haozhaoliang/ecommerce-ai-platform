# 05 Asset Center / AI 素材中心

[部署](../docs/deployment/LOCAL_DEVELOPMENT.md) · [跨模块流转](../docs/public/ARCHITECTURE.md) · [验收](../docs/public/VERIFICATION.md)

05 接收运营文案和切片，管理 SKU、文件、收据、审核和下载。独立 React/TypeScript 前端使用共享的 FastAPI、SQLAlchemy 和 PostgreSQL 后端。媒体使用本地素材目录或显式配置的对象存储，治理记录在共享数据库。图像识别、遮罩辅助和描述在共享服务中有独立入口。

| 源码 | 关键职责 |
| --- | --- |
| [AssetGovernancePanel.tsx](frontend/src/components/AssetGovernancePanel.tsx) | 按 SKU 查看收据、审核和送 04 |
| [asset_governance.py](../shared/ai-sale-suite/backend/app/routers/asset_governance.py) | `POST /generated`、`POST /clips`、素材审核和送知识待审 |
| [materials.py](../shared/ai-sale-suite/backend/app/routers/materials.py) | 零散文件管理、素材状态与下载 |
| [storage adapter](../shared/ai-sale-suite/backend/app/services/tos_service.py), [delivery models](../shared/ai-sale-suite/backend/app/models/commerce_flow.py) | 存储抽象和 `GeneratedDelivery` 收据 |

02 提交文本和元数据，03 提交 multipart MP4。收据绑定任务、SKU、版本、摘要和素材标识。03 以任务、切片序号和 SKU 派生标识，以 MP4 SHA-256 判断重放一致性。同标识、不同字节返回 409，存储不可用返回 503。未经素材审核的交付不进入 04 待审，送审也不会直接成为可信知识。接口检查交付身份权限，人员操作依赖素材和知识权限。

Run [the isolated demo](../README.md#quickstart), open 05 at the materials view and use the synthetic receipt. For an independent run, configure shared localhost storage and start the shared API following the [setup guide](../docs/deployment/LOCAL_DEVELOPMENT.md). Then install frontend dependencies and serve on 3005. Earlier checks matched uploaded and downloaded bytes, tested replay, and observed pending status. Remote object storage needs its own configuration and access validation.

The delivery proxy and shared receiver intentionally validate different things. The proxy binds the MP4 to an existing completed task and exact clip index. The shared service validates the SKU, storage and file, writes the receipt and exposes review actions under separate permissions. Retry an identical file to demonstrate the same receipt without a second asset. A changed file for the same delivery key is a conflict.
