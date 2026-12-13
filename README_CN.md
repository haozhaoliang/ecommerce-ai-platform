# 电商 AI 智能运营平台

[English](README.md) · [首次体验](#首次体验) · [技术架构](docs/public/ARCHITECTURE.md) · [验收证据](docs/public/VERIFICATION.md) · [截图](docs/screenshots/README.md) · [v0.1.0 发布说明](RELEASE_NOTES.md)

八个应用将电商内容与直播切片流转成经审核、与 SKU 关联的商品知识。客服可引用已发布的具体版本，并从业务 API 查询当前售价与库存。销售考核从已审核知识出题，保留人工复核与考生权限边界。

## 项目背景

运营文案、直播回放、商品资料与客服对话通常分散在不同系统。运营需要追溯素材对应的 SKU 和来源，审核员需要拦截不适合公开的内容，客服需要拿到独立于知识索引的实时库存。项目使用共享商品目录、明确的服务权限及可追溯的发布状态，连接这些独立流程。

| 工程亮点 | 可验证的能力 |
| --- | --- |
| 内容来源可追溯 | 交付收据关联任务、SKU、摘要与素材。人工审核后发布知识，客服答案可展示知识 ID 和版本。 |
| 业务事实有时效校验 | 售价与库存在服务端分别验证。库存观测过期时，仍能保留有效售价。 |
| 人工复核可恢复 | 02 在选题和审稿处暂停，依据 PostgreSQL 检查点恢复。04 和 06 各自执行服务端审批和权限控制。 |
| 隔离复现 | 首次体验创建临时身份和数据环境，复用合成 MP4，真实执行 HTTP 业务契约，外部模型调用为零。 |

## 系统分层与业务链

```mermaid
flowchart TB
    U["运营、审核员、销售或客户"] --> P["统一门户与状态"]
    P --> A["01 客服工作台"]
    P --> B["02 Vue 内容运营和 03 React 切片"]
    P --> C["04 审核、05 素材与 06 考核"]
    P --> D["07 管理与 08 静态工具页"]
    A --> AE["01 Agent、目录适配与本地索引"]
    B --> G["02 LangGraph 与 03 任务 API"]
    C --> S["共享 FastAPI · 目录、权限、治理、考核"]
    G -->|"授权交付"| S
    AE -->|"目录与可信快照"| S
    G --> W["02 PostgreSQL 检查点及 03 任务库"]
    S --> DB["PostgreSQL + pgvector"]
    S --> OBJ["本地素材或已配置对象存储"]
    D -->|"07 管理页健康检查"| M["07 项目 HTTP 网关"]
    G -.->|"配置的文本或 ASR 适配器"| X["外部 Provider"]
    AE -.->|"配置的 Chat、Embedding 或 Rerank"| X
```

统一门户提供独立模块入口，展示 HTTP 和已配置的业务就绪检查。04、05、06 共用业务 API。01 独立读取共享目录和授权知识快照。07 是独立 MCP/HTTP 服务与示例客户端，08 提供静态状态页和本地工具。

### 02 → 05 → 04 → 01

```mermaid
flowchart LR
    C["02 已审核文案、可选配图与 SKU"] -->|"交付生成素材"| A["05 收据与素材审核"]
    A -->|"提交已批准素材"| K["04 审核知识正文"]
    K -->|"发布版本"| S["可信知识快照"]
    S --> O["01 客服证据引用"]
```

### 03 → 05 → 04 → 01

```mermaid
flowchart LR
    C["03 导出 MP4 与准确 SKU"] -->|"切片字节与收据"| A["05 素材审核与下载"]
    A -->|"提交已批准素材"| K["04 补写并审核可对客正文"]
    K -->|"发布版本"| S["可信知识快照"]
    S --> O["01 客服证据引用"]
```

[详细架构与取舍](docs/public/ARCHITECTURE.md) · [ER 模型与接口契约](docs/public/DATA_MODEL.md) · [身份、服务权限与人工复核](docs/security/RBAC_PERMISSION_MATRIX.md)

## 八个模块

| 模块 | 体验与技术入口 |
| --- | --- |
| [01 AI 智能客服](01-ai-customer-service/customer-service/README.md) · 8000 | 查询准确 SKU，核对引用版本，再查询售价库存。源码包含统一 Agent 图、工具注册和本地 RAG。 |
| [02 电商运营 Agent](02-content-agent/README.md) · 3002 | 生成候选选题，人工确定、审核或修改草稿，再交付 05。Vue 界面呈现 LangGraph 检查点流程。 |
| [03 直播切片 Agent](03-live-clipping-agent/README.md) · 3003 | 查看转录时间点，基于源视频导出 MP4/ZIP，按 SKU 交付。转录、分析、导出及传输各有失败边界。 |
| [04 AI 数据中台](04-data-platform/README_CN.md) · 3004 | 审核待审资料、补充可用正文、发布或撤回。ETL、暂存、知识提炼及学员功能复用共享后端。 |
| [05 AI 素材中心](05-ai-asset-center/README_CN.md) · 3005 | 查看收据，下载验证文件，审核后提交 04。存储状态与治理状态分别记录。 |
| [06 AI 销售考核](06-sales-assessment/README_CN.md) · 3006 | 按已发布知识生成一题，对比复核预览与考生视图。AI 评判与人工结果分别保存。 |
| [07 MCP 与 Agent 平台](07-mcp-agent-platform/README_CN.md) · 3007 | 查看模型、检索、记忆和提示词服务健康状态。受保护调用使用独立项目 Key 和进程内用量记录。 |
| [08 模型训练与微调](08-model-finetuning/README_CN.md) · 3008 | 查看可复现的数据集拆分与指纹，评估已有预测，了解 LoRA 参考流水线。状态页不部署训练或推理服务。 |

标准门户端口为 3000。首次体验启动五个模块，使用独立回环端口。[八模块独立启动](docs/deployment/LOCAL_DEVELOPMENT.md#independent-module-setup--八模块独立启动)

## 技术栈与运行机制

| 技术 | 实际用途 |
| --- | --- |
| Python、FastAPI、Pydantic、SQLAlchemy | HTTP 服务、结构校验及持久化，跨服务请求使用 HTTPX。 |
| React、TypeScript、Vue 3、Vite | 03–06 使用 React，02 使用 Vue 3。01 及管理、状态页面包含轻量 Web 界面。 |
| LangGraph | 01 统一工具执行图和 02 内容编排，持久化任务或线程状态并支持人工中断恢复。 |
| PostgreSQL、pgvector、SQLite | 共享业务库及可配置向量检索，02 检查点，01 本地状态和 03 隔离演示任务库。 |
| FAISS、BM25Plus、RRF、重排 | 01 按角色和商品筛选，将稠密与词项匹配融合，再按配置重排。最终引用另行校验。 |
| FFmpeg.wasm、原生 FFmpeg、SSE | 浏览器抽音与导出，后端媒体处理，任务进度推送。 |
| MCP 与专用 HTTP 网关 | 07 向模型、检索、记忆、提示词服务路由；01 有独立工具桥接。 |
| ASR、OpenAI 兼容 Chat 与独立适配器 | 在显式配置下支持语音转录、内容生成、考核、向量、重排与视觉。隔离演示明确选择离线模式。 |

本地 SSO 为支持的模块签发一次性短码。接口检查系统访问和角色权限，交付过程使用专用服务身份。幂等键与摘要保护重试。预算、用量台账、来源记录和关键审计由不同层负责，持久化范围不同。[治理细节](docs/security/RBAC_PERMISSION_MATRIX.md)

## 首次体验

准备 Python 3.11、uv、Node.js 22.12+、npm，以及正常安装 pgvector 的 PostgreSQL 工具。[完整依赖安装和隔离环境说明](docs/deployment/LOCAL_DEVELOPMENT.md#five-module-offline-quickstart--五模块离线快速启动)。在仓库根目录执行：

```bash
bash scripts/interview_demo.sh --check
bash scripts/interview_demo.sh
```

打开终端输出的导航地址，用临时身份完成 **03 切片交付 → 05 素材审核 → 04 发布 → 01 查看知识引用 → 06 预览题目**。Ctrl+C 停止。03 演示直接使用已完成任务，01 返回确定性摘录，06 使用题目模板。真实模型独立配置，可能产生费用。[Provider 设置与复验](docs/deployment/LOCAL_DEVELOPMENT.md)

## 已验证范围

- **离线业务验收**。发布前用干净源码归档复用已有依赖，通过 7 项浏览器验证，覆盖导航、交付哈希、下载、发布、客服引用和考生权限。
- **历史真实服务与合成数据**。验证过 01 带引用回答、02 真实文本加离线配图交付、03 对 35.553 秒合成语音的真实转录和导出、06 带来源的单题草稿。Embedding 和 Rerank 是适配器级证据。
- **定向回归**。文档专项前已有 01 的 19 项定向测试、4 个前端 TypeScript 校验和发布准备的 3 项单元测试记录。

[分层验收证据与复现命令](docs/public/VERIFICATION.md)。最近一次真实 ASR 返回 `Arrearage`。公开版暂无 CI 工作流、干净环境从零安装的完整验收、生产性能基准或 GPU 微调结果。

![客服证据面板中的已发布知识引用](docs/screenshots/offline-citation.png)

[实际运行截图与验证范围](docs/screenshots/README.md)

## 源码入口、取舍与路线图

- `01-*` 至 `08-*` 保存独立模块及使用说明。共享 API、商品目录、权限、素材及审核在 `shared/ai-sale-suite/backend/`。
- `infrastructure/postgres/migrations/` 管理共享结构演进，`scripts/` 提供启动、隔离演示与验收入口，`tests/` 覆盖跨模块契约。
- 素材审核验证文件，知识审核判断文字能否对客使用。库存时效与知识是否发布独立判断。[工程决策与路线图](docs/public/ARCHITECTURE.md#engineering-decisions--工程取舍)

后续计划包括干净环境安装与 CI、代表性样本评测、长媒体压力测试、持久配额，以及生产安全、恢复与 GPU 验证。

## 许可证与来源

根 [MIT 许可证](LICENSE)适用于原创贡献，Copyright © 2026 Zhaoliang Hao。复用代码按保留的许可声明或记录的授权范围分发。[来源及第三方边界](docs/SOURCE_MANIFEST.md)
