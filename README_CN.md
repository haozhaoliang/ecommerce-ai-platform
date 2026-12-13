# 电商 AI 智能运营平台

![E-Commerce AI Platform · Enterprise AI Operations](docs/design/assets/platform.svg)

[![Offline verification](https://github.com/haozhaoliang/ecommerce-ai-platform/actions/workflows/verification.yml/badge.svg)](https://github.com/haozhaoliang/ecommerce-ai-platform/actions/workflows/verification.yml)

[English](README.md) · [首次体验](#首次体验) · [技术架构](docs/public/ARCHITECTURE.md) · [验收证据](docs/public/VERIFICATION.md) · [截图](docs/screenshots/README.md) · [视觉设计](docs/design/DESIGN_SYSTEM.md) · [版本发布](https://github.com/haozhaoliang/ecommerce-ai-platform/releases)

八个应用将电商内容与直播切片流转成经审核、与 SKU 关联的商品知识。客服可引用已发布的具体版本，并从业务 API 查询当前售价与库存。销售考核从已审核知识出题，保留人工复核与考生权限边界。

**已核验成果** · 8 个独立项目 · 44 张技术图 · 120 条合成检索用例 · 7 项离线业务浏览器检查。[验收记录](docs/evaluation/DELIVERY.md)

<!-- portfolio:home -->
[**打开产品作品集**](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/)

![八项目总览](docs/portfolio/artwork/platform-zh.svg)

<details>
<summary>展开平台运行拓扑与跨模块交接</summary>

![平台运行拓扑与权限边界](docs/portfolio/artwork/platform-runtime-topology-zh.svg)

![02 → 05 → 04 → 01 · 文案交付到引用](docs/portfolio/artwork/platform-content-to-support-zh.svg)

![03 → 05 → 04 → 01 · 切片交付到引用](docs/portfolio/artwork/platform-clip-to-support-zh.svg)

![04 → 06 · 共享知识与开考权限](docs/portfolio/artwork/platform-knowledge-to-assessment-zh.svg)

![模型 Provider 与离线模式边界](docs/portfolio/artwork/platform-provider-boundaries-zh.svg)

</details>

## 项目目录

- [01 可信商品客服 Agent](#01-可信商品客服-agent) · [README](docs/projects/01-grounded-commerce-support/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/01-grounded-commerce-support/)

- [02 人机协同内容运营](#02-人机协同内容运营) · [README](docs/projects/02-content-operations-agent/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/02-content-operations-agent/)

- [03 直播视频分析与切片](#03-直播视频分析与切片) · [README](docs/projects/03-livestream-clipping/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/03-livestream-clipping/)

- [04 商品知识治理](#04-商品知识治理) · [README](docs/projects/04-knowledge-governance/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/04-knowledge-governance/)

- [05 数字素材管理与交付](#05-数字素材管理与交付) · [README](docs/projects/05-sku-asset-delivery/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/05-sku-asset-delivery/)

- [06 AI 销售培训与考核](#06-ai-销售培训与考核) · [README](docs/projects/06-sales-assessment/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/06-sales-assessment/)

- [07 MCP 工具与模型网关](#07-mcp-工具与模型网关) · [README](docs/projects/07-mcp-tool-gateway/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/07-mcp-tool-gateway/)

- [08 SFT 数据与离线评估](#08-sft-数据与离线评估) · [README](docs/projects/08-sft-data-and-evaluation/README_CN.md) · [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/08-sft-data-and-evaluation/)

## 技术执行图解

### 01 可信商品客服 Agent

已发布知识和实时库存有不同的时效规则。Integrated 的纯询价和查库存请求使用 product_facts。

![可信客服全景](docs/portfolio/artwork/01-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 01 中的职责 |
| --- | --- |
| [FastAPI / SQLite](01-ai-customer-service/customer-service/app/enterprise/application.py) | 会话、任务和本地检查点；Integrated 的商品事实来自共享业务 API。 |
| [LangGraph / Function Calling](01-ai-customer-service/customer-service/app/enterprise/agent.py) | model 选择工具，execute 校验身份、约束和预算；结果回到同一 Agent。 |
| [SKU / Query Rewrite](01-ai-customer-service/customer-service/app/enterprise/rag.py) | 先取显式 SKU 范围交集，再按配置改写；始终保留原问，范围为空则跳过改写。 |
| [FAISS / BM25Plus](01-ai-customer-service/customer-service/app/enterprise/rag.py) | 对每个查询先用向量相似度召回语义候选，再用 BM25Plus 查关键词命中。 |
| [RRF / Rerank](docs/projects/01-grounded-commerce-support/diagrams/rrf-rerank.mmd) | RRF 按候选名次融合；重排按配置选择打分方式并去重，再复核知识版本。 |
| [Context Budget / Citation Validation](01-ai-customer-service/customer-service/app/enterprise/agent.py) | 在 Token 预算内拼装证据；Finish 只接受已选且授权、有效的引用。 |
| [product_facts / observed_at](docs/projects/01-grounded-commerce-support/diagrams/trusted-evidence.mmd) | 查询有效售价和分地点库存。库存过期时保留有效售价，明确库存无法确认。 |

![Hybrid Agent · 工具执行循环](docs/portfolio/artwork/01-agent-zh.svg)

![知识索引 · 父子分块与可校验快照](docs/portfolio/artwork/01-index-zh.svg)

![Hybrid RAG · 混合检索与引用](docs/portfolio/artwork/01-rag-zh.svg)

![RRF 与 Rerank · 公式和实验](docs/portfolio/artwork/01-fusion-zh.svg)

![实时售价与库存 · product_facts](docs/portfolio/artwork/01-facts-zh.svg)

[源码与完整图册](docs/projects/01-grounded-commerce-support/ARCHITECTURE.md)

### 02 人机协同内容运营

选题和审稿是两个独立关口，文本和图片 Provider 分别配置。

![人机协同内容运营](docs/portfolio/artwork/02-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 02 中的职责 |
| --- | --- |
| [Vue 3 / FastAPI](docs/projects/02-content-operations-agent/diagrams/system.mmd) | 提交选题方向、人工操作和 resume 请求，界面接收状态与 SSE 更新。 |
| [LangGraph](docs/projects/02-content-operations-agent/diagrams/langgraph.mmd) | 主图负责编排。选题子图把结构化候选转换成已选题目，再进入写稿。 |
| [Interrupt / Command](docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | 选题和审稿各暂停一次。恢复时校验操作、所有者和等待状态，再传入 resume 值。 |
| [PostgreSQL / AsyncPostgresSaver](docs/projects/02-content-operations-agent/diagrams/checkpoint-resume.mmd) | 按带所有者前缀的 thread_id 持久化检查点，沿原线程恢复。 |
| [Text / Image Provider](docs/projects/02-content-operations-agent/diagrams/system.mmd) | 文本模型生成选题和文案，图像 Provider 单独配置；获批后才进入配图与交付。 |
| [HTTP API / Service Identity](docs/projects/02-content-operations-agent/diagrams/asset-delivery.mmd) | 使用内容服务身份和目标 SKU 提交获批产物，保存 05 返回的交付回执。 |

![LangGraph 主图与双审核](docs/portfolio/artwork/02-workflow-zh.svg)

![Checkpoint 与 Resume](docs/portfolio/artwork/02-checkpoint-zh.svg)

[源码与完整图册](docs/projects/02-content-operations-agent/ARCHITECTURE.md)

### 03 直播视频分析与切片

终态刷新以任务 API 的持久化状态为准。其他模块接收素材交付回执。

![直播视频分析与切片](docs/portfolio/artwork/03-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 03 中的职责 |
| --- | --- |
| [React / WORKERFS](docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | 浏览器挂载原视频，准备音频及视频起始偏移，保留原素材供本地导出。 |
| [FastAPI / SQLAlchemy](docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | 上传音频获取 storage key，再创建任务。Worker 领取持久化任务并写回进度和切片计划。 |
| [ASR / 时间戳](docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | Provider 分段转录后累加 chunk offset，必要时对齐视频起始偏移。 |
| [LLM / 切片计划](docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | 配置的 Chat Provider 或显式离线分析，输出计划后按转录范围和时长校验。 |
| [SSE / EventSource](docs/projects/03-livestream-clipping/diagrams/sse-progress.mmd) | 按秒读取任务。终态重新取详情；断线使用详情轮询。 |
| [FFmpeg.wasm / fflate](docs/projects/03-livestream-clipping/diagrams/export-delivery.mmd) | 浏览器根据时间段导出 MP4，可下载或把导出文件与 SKU 交付给 05。 |

![浏览器、Worker 与 Provider 的职责](docs/portfolio/artwork/03-media-zh.svg)

![时间戳对齐、终态与断线](docs/portfolio/artwork/03-timing-zh.svg)

[源码与完整图册](docs/projects/03-livestream-clipping/ARCHITECTURE.md)

### 04 商品知识治理

素材元数据和获批知识正文有各自的发布流程。

![商品知识治理](docs/portfolio/artwork/04-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 04 中的职责 |
| --- | --- |
| [FastAPI / SQLAlchemy](docs/projects/04-knowledge-governance/diagrams/intake-and-review.mmd) | 接收原始资料，审核、发布和撤回使用独立路由。 |
| [PostgreSQL](docs/projects/04-knowledge-governance/diagrams/knowledge-er.mmd) | 保存商品、SKU、原始资料、知识条目与版本，保留来源关系。 |
| [RBAC / Human Review](docs/projects/04-knowledge-governance/diagrams/publication-state.mmd) | 审核员校验可对客使用的正文；批准与发布是两个动作。 |
| [Trusted Snapshot / 01](docs/projects/04-knowledge-governance/diagrams/consumer-sync.mmd) | 仅发布、验证、可用的知识进入授权快照；01 在回答前复查版本。 |
| [Shared Data Layer / 06](docs/projects/04-knowledge-governance/diagrams/assessment-consumer.mmd) | 06 从共享数据层查询获批知识，由测验逻辑保存试卷级来源。 |

![知识状态机与版本边界](docs/portfolio/artwork/04-publication-zh.svg)

![一份知识的两条消费路径](docs/portfolio/artwork/04-consumers-zh.svg)

[源码与完整图册](docs/projects/04-knowledge-governance/ARCHITECTURE.md)

### 05 数字素材管理与交付

素材获批与送知识审核是两个动作。文件写入与数据库持久化之间有失败补偿边界。

![数字素材管理与交付](docs/portfolio/artwork/05-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 05 中的职责 |
| --- | --- |
| [FastAPI / Multipart](docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | 接收 03 导出的 MP4 和任务、切片、SKU 信息。 |
| [Service Identity / SKU](docs/projects/05-sku-asset-delivery/diagrams/producer-auth.mmd) | 02 和 03 各自使用受限服务身份，接收端校验目标 SKU 与文件。 |
| [SHA-256](docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | 交付业务字段生成幂等键，文件字节另行计算摘要。 |
| [Object Storage / PostgreSQL](docs/projects/05-sku-asset-delivery/diagrams/delivery-er.mmd) | 可使用已配置本地或对象存储。数据库事务保存素材、媒体、回执和审计。 |
| [Rollback / Compensation](docs/projects/05-sku-asset-delivery/diagrams/clip-idempotency.mmd) | 数据库提交失败时回滚并删除本次写入对象，唯一键冲突时重读获胜回执。 |
| [Human Review / 04](docs/projects/05-sku-asset-delivery/diagrams/asset-review.mmd) | 素材先进入人工审核，再通过独立动作提交 04 知识审核。 |

![切片交付与幂等决策](docs/portfolio/artwork/05-intake-zh.svg)

![存储、事务与失败补偿](docs/portfolio/artwork/05-compensation-zh.svg)

[源码与完整图册](docs/projects/05-sku-asset-delivery/ARCHITECTURE.md)

### 06 AI 销售培训与考核

来源记录属于试卷级。详情和开考接口分别约束考生权限。

![AI 销售培训与考核](docs/portfolio/artwork/06-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 06 中的职责 |
| --- | --- |
| [FastAPI / Shared PostgreSQL](docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | 从共享已发布知识中准备有来源的试卷，保存试卷与作答。 |
| [Structured JSON / Prompt](docs/projects/06-sales-assessment/diagrams/grounded-generation.mmd) | 真实 Provider 按结构约束生成，离线模式使用明确选择的模板。 |
| [Source References](docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | 来源保存到试卷层级，审核员在权限允许时可以预览已保存来源。 |
| [RBAC / Candidate Boundary](docs/projects/06-sales-assessment/diagrams/preview-and-start.mmd) | 详情和开考分别校验。考生可见题目经过裁剪，待审或拒绝时不能开始。 |
| [LLM Grading / Human Review](docs/projects/06-sales-assessment/diagrams/grading-evidence.mmd) | 模型评分为可配置能力，人工可独立复核，结果保存到独立字段。 |

![从知识约束出题到人工复核](docs/portfolio/artwork/06-generation-zh.svg)

![审核员和考生的两条权限路径](docs/portfolio/artwork/06-roles-zh.svg)

[源码与完整图册](docs/projects/06-sales-assessment/ARCHITECTURE.md)

### 07 MCP 工具与模型网关

HTTP 与商品目录 stdio 是独立调用路径。配额在进程内按项目和日期计量。

![MCP 工具与模型网关](docs/portfolio/artwork/07-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 07 中的职责 |
| --- | --- |
| [FastAPI / Gateway :8007](docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | 对外提供工具发现、调用和公开健康检查；受保护请求先经过鉴权。 |
| [X-API-Key / QuotaTracker](docs/projects/07-mcp-tool-gateway/diagrams/auth-and-quota.mmd) | 映射项目身份。按进程、项目、日期统计；有效 Chat 用量返回后计数。 |
| [FastMCP / Streamable HTTP](docs/projects/07-mcp-tool-gateway/diagrams/http-tool-sequence.mmd) | 由 MCPClientManager 建立单次会话，调用配置的本地 MCP 下游。 |
| [LLM Gateway / Prompt Hub](docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | 9001 对接分开配置的 Chat 与 Embedding；9004 读 JSON Prompt 模板。 |
| [Chroma / SQLite](docs/projects/07-mcp-tool-gateway/diagrams/service-data-paths.mmd) | 9002 RAG 用项目 Chroma 集合，9003 Memory 用项目与会话键存 SQLite。 |
| [FastMCP / stdio](docs/projects/07-mcp-tool-gateway/diagrams/stdio-catalog.mmd) | 独立只读商品目录工具通过子进程运行；可配置共享目录后端。 |

![HTTP Gateway 与四个 MCP 服务](docs/portfolio/artwork/07-topology-zh.svg)

![项目鉴权、隔离与配额](docs/portfolio/artwork/07-authorization-zh.svg)

[源码与完整图册](docs/projects/07-mcp-tool-gateway/ARCHITECTURE.md)

### 08 SFT 数据与离线评估

会话哈希决定固定分组。导出校验与预测评分各自是独立命令。

![SFT 数据与离线评估](docs/portfolio/artwork/08-overview-zh.svg)

#### 技术栈各负责什么

| 技术 | 在 08 中的职责 |
| --- | --- |
| [Python / SQLAlchemy](docs/projects/08-sft-data-and-evaluation/diagrams/dataset-architecture.mmd) | 显式会话前缀约束授权导出，只处理人工确认的记录。 |
| [Regex / SHA-256](docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | 对消息正文做规则脱敏，再按规范消息哈希去重。 |
| [Session Hash / Grouped Split](docs/projects/08-sft-data-and-evaluation/diagrams/grouped-split.mmd) | 用 session ID 或记录 ID 做确定性分桶，保证同会话进入同一集合。 |
| [JSONL / Manifest](docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | 导出三套 JSONL 和文件摘要、计数、来源组及版本清单。 |
| [Leakage Check](docs/projects/08-sft-data-and-evaluation/diagrams/manifest-verification.mmd) | 检查精确重复与会话跨集合，无法代替语义泄漏分析。 |
| [EM / 字符 F1](docs/projects/08-sft-data-and-evaluation/diagrams/prediction-metrics.mmd) | 已有预测与参考答案去空白后做整串匹配与字符多重集重叠，按实际样本平均。 |

![SFT 数据清洗、脱敏与拆分](docs/portfolio/artwork/08-split-zh.svg)

![完整性校验与离线评分](docs/portfolio/artwork/08-evaluation-zh.svg)

[源码与完整图册](docs/projects/08-sft-data-and-evaluation/ARCHITECTURE.md)
<!-- /portfolio -->

## 项目背景

运营文案、直播回放、商品资料与客服对话通常分散在不同系统。运营需要追溯素材对应的 SKU 和来源，审核员需要拦截不适合公开的内容，客服需要拿到独立于知识索引的实时库存。项目使用共享商品目录、明确的服务权限及可追溯的发布状态，连接这些独立流程。

| 工程亮点 | 可验证的能力 |
| --- | --- |
| 内容来源可追溯 | 交付收据关联任务、SKU、摘要与素材。人工审核后发布知识，客服答案可展示知识 ID 和版本。 |
| 业务事实有时效校验 | 售价与库存在服务端分别验证。库存观测过期时，仍能保留有效售价。 |
| 人工复核可恢复 | 02 在选题和审稿处暂停，依据 PostgreSQL 检查点恢复。04 和 06 各自执行服务端审批和权限控制。 |
| 隔离复现 | 首次体验创建临时身份和数据环境，复用合成 MP4，真实执行 HTTP 业务契约，外部模型调用为零。 |

## 八个独立展示项目

<p>
<a href="docs/projects/01-grounded-commerce-support/README_CN.md"><img src="docs/design/assets/card-01.svg" alt="01 可信商品客服 Agent / Grounded Commerce Support" width="400"></a>
<a href="docs/projects/02-content-operations-agent/README_CN.md"><img src="docs/design/assets/card-02.svg" alt="02 人机协同内容运营 / Content Operations Agent" width="400"></a>
<a href="docs/projects/03-livestream-clipping/README_CN.md"><img src="docs/design/assets/card-03.svg" alt="03 直播视频分析与切片 / Livestream Video Intelligence" width="400"></a>
<a href="docs/projects/04-knowledge-governance/README_CN.md"><img src="docs/design/assets/card-04.svg" alt="04 商品知识治理 / Product Knowledge Governance" width="400"></a>
<a href="docs/projects/05-sku-asset-delivery/README_CN.md"><img src="docs/design/assets/card-05.svg" alt="05 数字素材管理与交付 / Digital Asset Delivery" width="400"></a>
<a href="docs/projects/06-sales-assessment/README_CN.md"><img src="docs/design/assets/card-06.svg" alt="06 AI 销售培训与考核 / AI Sales Assessment" width="400"></a>
<a href="docs/projects/07-mcp-tool-gateway/README_CN.md"><img src="docs/design/assets/card-07.svg" alt="07 MCP 工具与模型网关 / MCP Tool and Model Gateway" width="400"></a>
<a href="docs/projects/08-sft-data-and-evaluation/README_CN.md"><img src="docs/design/assets/card-08.svg" alt="08 SFT 数据与离线评估 / SFT Data and Offline Evaluation" width="400"></a>
</p>

<details>
<summary>Text index and stack / 文本索引与技术栈</summary>

| ID | 中文项目 | English project | Core stack |
| --- | --- | --- | --- |
| 01 | [企业级可信智能客服系统](docs/projects/01-grounded-commerce-support/README_CN.md) | [Grounded Commerce Support Agent](docs/projects/01-grounded-commerce-support/README.md) | FastAPI, LangGraph, SQLite, FAISS, BM25Plus, RRF, optional reranking |
| 02 | [人机协同式电商内容运营 Agent](docs/projects/02-content-operations-agent/README_CN.md) | [Human-in-the-Loop Content Operations Agent](docs/projects/02-content-operations-agent/README.md) | Vue 3, FastAPI, Pydantic, LangGraph, PostgreSQL, HTTPX |
| 03 | [AI 直播视频分析与智能切片工作台](docs/projects/03-livestream-clipping/README_CN.md) | [AI-Powered Livestream Video Intelligence](docs/projects/03-livestream-clipping/README.md) | React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE |
| 04 | [企业商品知识治理与发布平台](docs/projects/04-knowledge-governance/README_CN.md) | [Product Knowledge Governance Platform](docs/projects/04-knowledge-governance/README.md) | React, FastAPI, SQLAlchemy, PostgreSQL, pgvector |
| 05 | [企业数字素材管理与交付系统](docs/projects/05-sku-asset-delivery/README_CN.md) | [Digital Asset Management and Delivery](docs/projects/05-sku-asset-delivery/README.md) | React, FastAPI, SQLAlchemy, PostgreSQL, SHA-256, local or object storage |
| 06 | [AI 销售培训与智能考核系统](docs/projects/06-sales-assessment/README_CN.md) | [AI Sales Training and Assessment](docs/projects/06-sales-assessment/README.md) | React, FastAPI, PostgreSQL, Pydantic, optional chat assessment |
| 07 | [企业 MCP 工具与模型服务网关](docs/projects/07-mcp-tool-gateway/README_CN.md) | [Enterprise MCP Tool and Model Gateway](docs/projects/07-mcp-tool-gateway/README.md) | FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite |
| 08 | [大模型 SFT 数据工程与离线评估系统](docs/projects/08-sft-data-and-evaluation/README_CN.md) | [LLM SFT Data Engineering and Offline Evaluation](docs/projects/08-sft-data-and-evaluation/README.md) | Python, SQLAlchemy, JSONL, SHA-256, deterministic grouping, EM and F1 |

</details>

标准门户使用 3000 端口。04–06 共享一个后端，一键导航覆盖五个模块。[独立配置](docs/deployment/LOCAL_DEVELOPMENT.md) · [AI 能力矩阵](docs/architecture/AI_CAPABILITY_MATRIX.md) · [求职资产](docs/portfolio/PROJECT_INDEX.md)

## 产品运行展示

本地门户显示各模块的实际状态。第二张图展示 01 使用合成数据的离线知识引用。

<table>
<tbody>
  <tr>
    <td width="50%"><img src="docs/screenshots/portal-module-status.png" alt="Local portal showing module status" width="560"></td>
    <td width="50%"><img src="docs/screenshots/offline-citation.png" alt="Offline customer workspace showing the cited synthetic article" width="560"></td>
  </tr>
</tbody>
</table>

[实际运行截图与范围](docs/screenshots/README.md)

## 系统分层与业务链

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。

### 平台运行拓扑与集成边界

门户负责状态与入口，不代理所有业务请求。04–06 保留独立前端、共用后端。实线为已有调用或入口，虚线表示可选模式、健康探测或依赖配置的接入。08 是静态入口和离线 CLI，07 有独立示例客户端。各模块的 Provider 边界见配套图。

[Mermaid](docs/public/diagrams/runtime-topology.mmd) · [SVG](docs/public/diagrams/runtime-topology.svg) · [server.py](portal/server.py) · [app.js](portal/app.js) · [main.py](shared/ai-sale-suite/backend/app/main.py) · [application.py L38](01-ai-customer-service/customer-service/app/enterprise/application.py#L38) · [config.yaml](07-mcp-agent-platform/gateway/config.yaml) · [prepare_sft.py L73](08-model-finetuning/prepare_sft.py#L73)

![平台运行拓扑与集成边界](docs/public/diagrams/runtime-topology.svg)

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
  PORT["Portal :3000 · navigation, status<br/>local SSO via shared identity"]:::control
  PORT --> UI["01 Customer workspace"]
  PORT --> FLOW["02 Vue content · 03 React clipping"]
  PORT --> OPS["04 Knowledge · 05 Assets<br/>06 Assessment"]
  PORT --> TOOLS["07 management and 08 static status"]
  UI --> AG["01 Agent + local FAISS/BM25Plus<br/>configured chat / embed / rerank"]
  FLOW --> WORK["02 LangGraph API · PostgreSQL checkpoints<br/>03 Task API · ASR + plan store"]
  AG -->|"catalog + authorized snapshot"| SH["Shared API :8004<br/>identity, catalog, assets, knowledge, quiz"]:::control
  WORK -->|"separate 02/03 service identities"| SH
  OPS --> SH
  SH --> PG[("PostgreSQL + pgvector")]:::data
  SH --> OBJ["Local files or configured TOS"]:::data
  TOOLS -. "07 health only" .-> GW["07 HTTP Gateway :8007<br/>9001 LLM · 9002 RAG<br/>9003 Memory · 9004 Prompt"]
  CLI["08 offline export + evaluation CLI"] -. "authorized export reads" .-> PG
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### 02 → 05 → 04 → 01 · 运营文案闭环

生成内容进入待审核。交付引用的全部素材需通过审核，才能创建待审知识资料；知识发布另行执行。

[Mermaid](docs/public/diagrams/content-to-support.mmd) · [SVG](docs/public/diagrams/content-to-support.svg) · [delivery.py](02-content-agent/app/graph/nodes/delivery.py) · [asset_governance.py L36](shared/ai-sale-suite/backend/app/routers/asset_governance.py#L36) · [asset_governance.py L115](shared/ai-sale-suite/backend/app/routers/asset_governance.py#L115) · [commerce_flow.py L185](shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [application.py L38](01-ai-customer-service/customer-service/app/enterprise/application.py#L38)

![02 → 05 → 04 → 01 · 运营文案闭环](docs/public/diagrams/content-to-support.svg)

<details>
<summary>查看原生 Mermaid</summary>

```mermaid
sequenceDiagram
  actor O as 02 Operator
  participant W as LangGraph workflow
  participant A as Shared 05 asset API
  actor R as Reviewer
  participant K as 04 shared knowledge API
  participant C as 01 Integrated runtime
  O->>W: Select topic and approve draft
  W->>A: Scoped login then POST /api/asset-governance/generated
  Note over W,A: task ID, Product, SKU, version, text and image refs
  A-->>W: Pending asset receipt
  R->>A: Review each referenced asset
  R->>A: POST /generated/{id}/submit-knowledge
  A->>K: Shared database creates KnowledgeDocument pending
  R->>K: Review text then publish version
  C->>K: Authorized GET /api/commerce-flow/knowledge/snapshot
  K-->>C: Complete verified documents with ID/version
  C->>C: Index eligible knowledge and validate selected citations
```

</details>

### 03 → 05 → 04 → 01 · 视频交付闭环

文件及其回执属于素材。人工补写并批准可对客使用的正文后，该内容才能进入可信知识快照。

[Mermaid](docs/public/diagrams/clip-to-support.mmd) · [SVG](docs/public/diagrams/clip-to-support.svg) · [delivery.py L98](03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L257](shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [commerce_flow.py L49](shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L49) · [agent.py L485](01-ai-customer-service/customer-service/app/enterprise/agent.py#L485)

![03 → 05 → 04 → 01 · 视频交付闭环](docs/public/diagrams/clip-to-support.svg)

<details>
<summary>查看原生 Mermaid</summary>

```mermaid
sequenceDiagram
  participant B as 03 browser
  participant P as 03 delivery proxy
  participant A as 05 shared receiver
  actor R as Asset and knowledge reviewer
  participant K as 04 knowledge API
  participant C as 01 consumer
  B->>B: Use plan and original video to export MP4
  B->>P: POST /api/delivery/clips
  P->>P: Match SKU and completed task clip
  P->>A: Scoped login then forward multipart bytes
  A-->>P: Receipt, digest and pending asset
  R->>A: Download, approve and submit knowledge
  A->>K: Shared database creates pending reference
  R->>K: Add usable text, approve, then publish
  C->>K: Fetch verified published snapshot
  K-->>C: Text and source lineage, ID/version
  C->>C: Validate citation against active version at Finish
```

</details>

### 04 → 06 · 共享知识消费及权限

06 经共享数据层查询发布知识，无独立的 04 网络服务调用，也不读取供 01 使用的快照接口。

[Mermaid](docs/public/diagrams/knowledge-to-assessment.mmd) · [SVG](docs/public/diagrams/knowledge-to-assessment.svg) · [commerce_flow.py L185](shared/ai-sale-suite/backend/app/routers/commerce_flow.py#L185) · [quiz.py L89](shared/ai-sale-suite/backend/app/routers/quiz.py#L89) · [quiz.py L42](shared/ai-sale-suite/backend/app/services/quiz.py#L42) · [quiz.py L227](shared/ai-sale-suite/backend/app/routers/quiz.py#L227) · [quiz.py L271](shared/ai-sale-suite/backend/app/routers/quiz.py#L271)

![04 → 06 · 共享知识消费及权限](docs/public/diagrams/knowledge-to-assessment.svg)

<details>
<summary>查看原生 Mermaid</summary>

```mermaid
sequenceDiagram
  actor R as 04 knowledge reviewer
  participant S as Shared API and PostgreSQL
  actor T as 06 trainer or reviewer
  actor C as Candidate
  R->>S: POST review then publish
  S->>S: Persist verified KnowledgeArticle
  T->>S: POST /api/quiz/generate with product and count
  S->>S: Select published verified article rows
  alt Knowledge available
    S-->>T: pending_review quiz with quiz-level source_refs
    T->>S: Inspect protected preview, then approve
    C->>S: POST quiz start
    S-->>C: Owned attempt and questions without answers
  else No eligible knowledge
    S-->>T: 422, no draft
  end
```

</details>

[逐图验收](docs/public/DIAGRAM_REVIEW.md) · [数据模型](docs/public/DATA_MODEL.md) · [服务身份与权限](docs/security/RBAC_PERMISSION_MATRIX.md)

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

[分层验收证据与复现命令](docs/public/VERIFICATION.md)。最近一次真实 ASR 返回 `Arrearage`。本次[交付检查](docs/evaluation/DELIVERY.md)在指定 macOS 主机从干净副本安装依赖，并记录离线浏览器和 CI 范围。生产性能与 GPU 微调仍无验收。

[实际运行截图与验证范围](docs/screenshots/README.md)

## 源码入口、取舍与路线图

- `01-*` 至 `08-*` 保存独立模块及使用说明。共享 API、商品目录、权限、素材及审核在 `shared/ai-sale-suite/backend/`。
- `infrastructure/postgres/migrations/` 管理共享结构演进，`scripts/` 提供启动、隔离演示与验收入口，`tests/` 覆盖跨模块契约。
- 素材审核验证文件，知识审核判断文字能否对客使用。库存时效与知识是否发布独立判断。[工程决策与路线图](docs/public/ARCHITECTURE.md#engineering-decisions--工程取舍)

后续计划包括干净环境安装与 CI、代表性样本评测、长媒体压力测试、持久配额，以及生产安全、恢复与 GPU 验证。

## 许可证与来源

根 [MIT 许可证](LICENSE)适用于原创贡献，Copyright © 2026 Zhaoliang Hao。复用代码按保留的许可声明或记录的授权范围分发。[来源及第三方边界](docs/SOURCE_MANIFEST.md)

<!-- portfolio:gallery -->
## 实际运行页面图册

[02 · 离线文本 Provider · 选题审核](docs/screenshots/02-topic-review.png)

[03 · 历史合成素材 · 交付回执和 SKU](docs/screenshots/clip-delivery.png)

[05 · 历史合成切片 · 待审核和摘要](docs/screenshots/05-clip-asset-review.png)

[04 · 历史合成资料 · 审核和发布状态](docs/screenshots/04-knowledge-publication.png)

[01 · 离线浏览器 · 已发布的合成知识引用](docs/screenshots/offline-citation.png)

[06 · 离线合成试卷 · 草稿待复核](docs/screenshots/06-assessment-draft.png)

[07 · 运行健康检查 · 四个 MCP 服务](docs/screenshots/07-mcp-health.png)

[08 · 离线状态页 · 数据工程入口](docs/screenshots/08-training-status.png)

![本地门户状态](docs/screenshots/portal-module-status.png)
<!-- /portfolio -->
