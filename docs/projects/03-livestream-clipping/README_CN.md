# AI 直播视频分析与智能切片工作台

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/03-livestream-clipping/)

![视频处理时间轴](../../portfolio/artwork/03-overview-zh.svg)

终态刷新以任务 API 的持久化状态为准。其他模块接收素材交付回执。

[历史合成素材 · 交付回执和 SKU](../../screenshots/clip-delivery.png)

### 业务场景与设计

- **目标用户** · 直播运营与短视频编辑
- **业务痛点** · 长音频转录需保留时间轴，计划结果与原视频片段须对应，导出素材还要能关联 SKU。
- **解决方案与选型** · Worker 保存任务与状态，分段 ASR 对齐偏移，SSE 和轮询驱动工作台，浏览器用 FFmpeg.wasm 导出。

**如何复现此流程** · 在五模块离线演示打开已完成的合成任务，选择精确 SKU，上传已导出的 MP4。对照回执的文件摘要。

**个人工程贡献** · 为既有切片能力集成 SKU 交付、受限服务身份和文件哈希验收。

**已有工程验证** · 历史真实 ASR 与 Chat 验收有 35.553 秒合成输入及可解码 MP4 证据。五模块离线验收复用了已完成切片。

**已知限制** · 公开截图展示回执和 SKU 关联。真实 Provider 与离线验收分别记录。

#### 技术栈各负责什么

| 技术 | 在 03 中的职责 |
| --- | --- |
| [React / WORKERFS](../../../docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | 浏览器挂载原视频，准备音频及视频起始偏移，保留原素材供本地导出。 |
| [FastAPI / SQLAlchemy](../../../docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | 上传音频获取 storage key，再创建任务。Worker 领取持久化任务并写回进度和切片计划。 |
| [ASR / 时间戳](../../../docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | Provider 分段转录后累加 chunk offset，必要时对齐视频起始偏移。 |
| [LLM / 切片计划](../../../docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | 配置的 Chat Provider 或显式离线分析，输出计划后按转录范围和时长校验。 |
| [SSE / EventSource](../../../docs/projects/03-livestream-clipping/diagrams/sse-progress.mmd) | 按秒读取任务。终态重新取详情；断线使用详情轮询。 |
| [FFmpeg.wasm / fflate](../../../docs/projects/03-livestream-clipping/diagrams/export-delivery.mmd) | 浏览器根据时间段导出 MP4，可下载或把导出文件与 SKU 交付给 05。 |

![浏览器、Worker 与 Provider 的职责](../../portfolio/artwork/03-media-zh.svg)

![时间戳对齐、终态与断线](../../portfolio/artwork/03-timing-zh.svg)
<!-- /portfolio -->

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../03-live-clipping-agent/README.md)

直播回放需要可审查的片段计划，导出字节必须与实际时间范围、SKU 和来源任务对应。

## 最短操作路径

用已完成的合成任务查看时间范围，使用原视频导出或发送已导出的 MP4。历史真实素材仅复用公开验收摘要。

![AI 直播视频分析与智能切片工作台 running example](../../screenshots/clip-delivery.png)

## 技术架构与执行机制

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### 浏览器与后端媒体架构

音频路径上传抽取结果，后端写入 file_key=None 的切片计划。浏览器用本地原视频实际切片。离线导航可直接启动已完成的合成夹具。

[Mermaid](diagrams/media-architecture.mmd) · [SVG](diagrams/media-architecture.svg) · [audioExtractor.ts](../../../03-live-clipping-agent/frontend/src/services/audioExtractor.ts) · [upload.py](../../../03-live-clipping-agent/backend/app/api/upload.py) · [pipeline.py L28](../../../03-live-clipping-agent/backend/app/workers/pipeline.py#L28) · [videoClipExporter.ts](../../../03-live-clipping-agent/frontend/src/services/videoClipExporter.ts)

![浏览器与后端媒体架构](diagrams/media-architecture.svg)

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
  subgraph B["Browser media"]
    SRC["Original video File"] --> M["WORKERFS mount<br/>extract audio and timing metadata"]
    SRC --> EXP["Local MP4 exporter<br/>select original or prepared clip"]
    EXP --> ZIP["fflate ZIP / browser download"]
  end
  M -->|"audio blob"| UP["POST /api/upload/audio"]
  UP -->|"storage key"| API["POST /api/tasks · duration, start offset"]
  API --> DB[("Task and Clip store")]:::data
  DB -->|"pending task claim"| W["task_runner → run_video_pipeline(task_id)"]
  W --> P["ASR + LLM adapters<br/>explicit offline mock or configured Provider"]:::llm
  P --> W
  W -->|"transcript, progress and clip plans"| DB
  DB -->|"GET details / SSE progress"| VIEW["React task detail"]
  VIEW --> EXP
  EXP -->|"optional clip bytes + exact SKU"| PROXY["03 delivery proxy → shared 05 intake"]
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### ASR 分段、时间轴与切片计划

百炼原生适配器继承 GroqASRTranscriber 的分段与偏移逻辑。Worker 另行应用大于一秒的原视频 PTS 偏移。分析器按转录边界对齐并执行场景时长规则，无有效计划进入失败状态。

[Mermaid](diagrams/asr-clip-analysis.mmd) · [SVG](diagrams/asr-clip-analysis.svg) · [transcriber.py L192](../../../03-live-clipping-agent/backend/app/services/transcriber.py#L192) · [transcriber.py L271](../../../03-live-clipping-agent/backend/app/services/transcriber.py#L271) · [pipeline.py L77](../../../03-live-clipping-agent/backend/app/workers/pipeline.py#L77) · [analyzer.py L421](../../../03-live-clipping-agent/backend/app/services/analyzer.py#L421)

![ASR 分段、时间轴与切片计划](diagrams/asr-clip-analysis.svg)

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
  S["Stored audio and known duration"] --> MODE{"get_transcriber configuration"}
  MODE -->|"explicit offline"| MOCK["OfflineMockTranscriber · fixture segments"]
  MODE -->|"configured Groq / native Bailian"| CUT["_split_audio with chunk offset"]
  CUT --> CH["Transcribe each chunk"]:::llm
  CH --> MERGE["Add chunk offset to start/end<br/>merge segments and remove processed temp chunks"]
  MOCK --> PTS["Worker applies video_start_offset > 1s"]
  MERGE --> PTS
  PTS --> VAL{"Nonempty transcript?"}
  VAL -->|no| ERR["Rollback and record failed"]:::error
  VAL -->|yes| A["get_analyzer(scene_mode)<br/>offline rules or configured chat plan"]:::llm
  A --> B["Align plan to transcript<br/>filter/truncate by scene duration"]
  B --> PLAN{"At least one valid plan?"}
  PLAN -->|yes| R["Commit Clip rows then done"]
  PLAN -->|no| ERR
  CH -->|"ASR failure"| ERR
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

</details>

### 浏览器导出与 SKU 交付回执

浏览器通过 multipart 发送 MP4。本次交付的 SHA-256 由共享接收端计算后通过回执返回。历史验收分别核对了时间区间、视频解码及 ZIP 文件内容。

[Mermaid](diagrams/export-delivery.mmd) · [SVG](diagrams/export-delivery.svg) · [videoClipExporter.ts](../../../03-live-clipping-agent/frontend/src/services/videoClipExporter.ts) · [ClipDeliveryModal.tsx](../../../03-live-clipping-agent/frontend/src/components/ClipDeliveryModal.tsx) · [delivery.py L98](../../../03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [test_stage5_clip_delivery.py](../../../tests/test_stage5_clip_delivery.py)

![浏览器导出与 SKU 交付回执](diagrams/export-delivery.svg)

<details>
<summary>查看原生 Mermaid</summary>

```mermaid
sequenceDiagram
  actor U as Editor
  participant B as Browser with original File
  participant F as FFmpeg.wasm / fflate
  participant V as 03 delivery proxy
  participant A as Shared 05 asset API
  U->>B: Select original video and planned clip
  B->>F: Apply plan timestamps to browser media
  F-->>B: MP4 bytes or ZIP
  opt Operator delivers an exported clip
    B->>V: GET /api/delivery/skus with exact SKU
    V->>A: Scoped login and catalog search
    B->>V: POST /api/delivery/clips with MP4 and clip IDs
    V->>V: Require done task and matching clip
    V->>A: POST /api/asset-governance/clips
    A->>A: Check input, compute SHA-256 and stable key
    A-->>B: Receipt or conflict via the proxy
  end
```

</details>

</details>

## 角色与技术栈

直播剪辑、运营及素材审核. React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 代码与契约

[`pipeline.py`](../../../03-live-clipping-agent/backend/app/workers/pipeline.py) · [`transcriber.py`](../../../03-live-clipping-agent/backend/app/services/transcriber.py) · [`analyzer.py`](../../../03-live-clipping-agent/backend/app/services/analyzer.py) · [`tasks.py`](../../../03-live-clipping-agent/backend/app/api/tasks.py) · [`delivery.py`](../../../03-live-clipping-agent/backend/app/api/delivery.py)

upload/audio + tasks → task_id；GET task/progress → SSE；POST delivery/clips → task_id、clip_index、sku_code、MP4。

## 工程难点

- **前端抽音**。浏览器从源视频提取音频可减少上传原视频的需要。
- **ASR 契约**。适配器输出内容和时间，分段转录需要合并偏移。
- **分析边界**。LLM 生成计划，系统以转录时间范围校验和对齐。
- **状态**。后台持久化任务状态，SSE 展示阶段进度。

- **短合成媒体未生成切片**。模型返回空计划被作为明确业务失败处理。
- **长音频已转录但验收脚本误判**。改用任务 API 判断终态，复用原转录，验证 ZIP 和可解码 MP4。

## 证据范围与贡献

历史 35.553 秒合成语音真实 ASR 与分析产生单条计划，ZIP 内 MP4 可解码。后来 ASR 返回 Arrearage。当前演示复用夹具。

ai-slice-course-main。复用 UI 与切片引擎；平台贡献是 SKU 交付、服务身份和文件验证。

短片段可能无有效计划；ASR 失败保持失败状态；任务终态以 API 为准；缺存储返回错误。
