# 电商 AI 智能运营平台

[English](README.md) · [v0.1.0 发布说明](RELEASE_NOTES.md)

八个电商 AI 模块共享商品目录、角色权限和知识发布流程。Product 表示商品主体，SKU 表示可售规格。客服从已发布的版本化知识中引用商品说明，通过业务 API 查询实时售价和库存。生成的图文与切片进入素材审核流程，经知识审核发布后才能成为客服可用的可信知识。

## 系统架构

```mermaid
flowchart LR
    P["统一门户"] --> UI["01–08 模块入口"]
    UI --> CS["01 智能客服"]
    UI --> G["02 内容运营与 03 直播切片"]
    UI --> S["04 数据中台、05 素材中心与 06 销售考核"]
    UI --> M["07 MCP 网关"]
    UI --> T["08 离线训练工具"]
    S --> B["共享业务 API 与权限校验"]
    G --> B
    B --> DB[("PostgreSQL + pgvector")]
    B --> FS[("素材存储")]
    B -->|已发布快照| CS
    CS -->|实时售价和库存| B
```

| 模块 | 功能 | 默认前端端口 |
| --- | --- | --- |
| 01 AI 智能客服 | 商品问答、知识引用、实时售价和库存查询 | 8000 |
| 02 电商运营 Agent | 生成电商内容草稿，按 SKU 交付素材供审核 | 3002 |
| 03 直播切片 Agent | 音视频转录、切片时间规划、视频导出和交付 | 3003 |
| 04 AI 数据中台 | 审核 SKU 关联知识，发布版本化知识快照 | 3004 |
| 05 AI 素材中心 | 接收和管理图文、切片，将审核后的素材送知识审核 | 3005 |
| 06 AI 销售考核 | 按已审核知识出题，供审核员预览、复核草稿 | 3006 |
| 07 MCP 与 Agent 平台 | 按项目授权访问模型、检索、记忆和提示词服务 | 3007 |
| 08 模型训练与微调 | 提供数据准备、评估工具和 LoRA 参考流水线 | 3008 |

标准门户端口为 3000。详见[业务数据契约](docs/public/DATA_MODEL.md)和[角色权限矩阵](docs/security/RBAC_PERMISSION_MATRIX.md)。

### 02 → 05 → 04 → 01

```mermaid
flowchart LR
    C["02 生成内容并按 SKU 交付"] --> A["05 审核素材并送 04"]
    A --> K["04 审核知识正文并发布版本"]
    K --> S["01 读取快照并引用知识 ID 和版本"]
```

### 03 → 05 → 04 → 01

```mermaid
flowchart LR
    C["03 导出切片 MP4 并按 SKU 交付"] --> A["05 核对媒体并送 04"]
    A --> K["04 补充可用知识正文、审核并发布"]
    K --> S["01 读取快照并引用知识 ID 和版本"]
```

## 首次体验

准备 Python 3.11、uv、Node.js 22.12+、npm，以及已安装对应 pgvector 扩展的 PostgreSQL 命令行工具。在仓库根目录执行：

```bash
(cd shared/ai-sale-suite/backend && uv sync --locked --python 3.11)
(cd 01-ai-customer-service/customer-service && uv sync --locked --python 3.11)
(cd 03-live-clipping-agent/backend && uv sync --locked --extra demo --python 3.11)
for project in 03-live-clipping-agent 04-data-platform 05-ai-asset-center 06-sales-assessment; do
  (cd "$project/frontend" && npm ci) || break
done
bash scripts/interview_demo.sh --check
bash scripts/interview_demo.sh
```

打开终端输出的地址，使用同一终端生成的临时账号，按页面引导操作。Ctrl+C 停止服务，合成数据与日志保留在 `.runtime/browser-demo/`。若 `pg_config` 无法定位 `initdb` 和 `pg_ctl`，用 `INTERVIEW_PG_BIN` 指定 PostgreSQL 的 bin 目录。

首次体验启动 01、03、04、05、06，并使用独立本地数据。03 从已完成的合成任务开始，MP4 无音轨。01 演示回答从已发布的合成正文确定性摘录，06 使用出题模板。真实模型模式需要单独配置服务，执行实际语音转录、生成或检索推理，可能产生费用。首次体验无需个人账号或模型密钥。其他入口见[本地配置](docs/deployment/LOCAL_DEVELOPMENT.md)。

## 实际验收

| 证据范围 | 结果 |
| --- | --- |
| 封装前在干净源码归档中复用已有依赖运行浏览器 | 7 项通过，包含 03 交付及回执哈希、05 下载与审核、04 发布、01 知识 ID 和版本引用、06 草稿预览及考生权限隔离 |
| 封装前定向回归 | 01 客服 19 项通过，4 个演示前端通过 TypeScript 检查 |
| 此前合成数据的真实服务验收 | 覆盖 01 商品问答、02 文本生成及交付、03 历史转录及导出、06 单题草稿，以及独立的向量和重排检查 |
| 公开快照准备 | 静态检查与人工审查；业务结果沿用已有证据，第三方模型请求 0 次 |

## 运行截图

01 离线演示中，客服回答展示可追溯的已发布知识引用。

![01 客服回答及已发布知识引用](docs/screenshots/offline-citation.png)

03 在此前本地运行中用合成视频和 SKU 生成的交付回执。

![03 合成切片交付回执](docs/screenshots/clip-delivery.png)

## 已知限制

一键体验覆盖五个模块。02、07 需要单独配置，08 提供离线工具。最近一次真实 ASR 请求被供应商以 `Arrearage` 拒绝。真实配图、云 RTC、完整 GPU 训练、生产压力和多机部署尚未纳入已验证范围。公开版暂无 GitHub Actions 工作流。

## 许可证与来源

根目录 [MIT 许可证](LICENSE)适用于平台原创贡献。复用源码与保留的 RTC 声明见[源码来源和授权清单](docs/SOURCE_MANIFEST.md)。
