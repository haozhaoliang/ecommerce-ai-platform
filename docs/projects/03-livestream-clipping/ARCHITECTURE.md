# Architecture and technical deep dive / AI 直播视频分析与智能切片工作台

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

直播回放需要可审查的片段计划，导出字节必须与实际时间范围、SKU 和来源任务对应。 Livestream editors need reviewable, timestamped cut plans and a receipt for the exact media bytes delivered.

## Runtime and contracts

React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE. API :8003, UI :3003, explicit database and storage; original media for export; shared service for delivery.. upload/audio + tasks → task_id；GET task/progress → SSE；POST delivery/clips → task_id、clip_index、sku_code、MP4。

[`pipeline.py`](../../../03-live-clipping-agent/backend/app/workers/pipeline.py) · [`transcriber.py`](../../../03-live-clipping-agent/backend/app/services/transcriber.py) · [`analyzer.py`](../../../03-live-clipping-agent/backend/app/services/analyzer.py) · [`tasks.py`](../../../03-live-clipping-agent/backend/app/api/tasks.py) · [`delivery.py`](../../../03-live-clipping-agent/backend/app/api/delivery.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### Browser and backend media architecture

The audio path uploads extracted audio and the worker persists clip plans with file_key=None. Original media remains with the browser for local cutting. The tested offline guide may start from a completed fixture.

音频路径上传抽取结果，后端写入 file_key=None 的切片计划。浏览器用本地原视频实际切片。离线导航可直接启动已完成的合成夹具。

[Mermaid](diagrams/media-architecture.mmd) · [SVG](diagrams/media-architecture.svg) · [audioExtractor.ts](../../../03-live-clipping-agent/frontend/src/services/audioExtractor.ts) · [upload.py](../../../03-live-clipping-agent/backend/app/api/upload.py) · [pipeline.py L28](../../../03-live-clipping-agent/backend/app/workers/pipeline.py#L28) · [videoClipExporter.ts](../../../03-live-clipping-agent/frontend/src/services/videoClipExporter.ts)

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

### ASR segmentation, timing and clip plan

Native Bailian inherits the chunk and offset logic from GroqASRTranscriber. The worker adds a separate video PTS offset when above one second. The analyzer aligns with transcript boundaries and applies scene-specific length rules; absence of a plan fails the task.

百炼原生适配器继承 GroqASRTranscriber 的分段与偏移逻辑。Worker 另行应用大于一秒的原视频 PTS 偏移。分析器按转录边界对齐并执行场景时长规则，无有效计划进入失败状态。

[Mermaid](diagrams/asr-clip-analysis.mmd) · [SVG](diagrams/asr-clip-analysis.svg) · [transcriber.py L192](../../../03-live-clipping-agent/backend/app/services/transcriber.py#L192) · [transcriber.py L271](../../../03-live-clipping-agent/backend/app/services/transcriber.py#L271) · [pipeline.py L77](../../../03-live-clipping-agent/backend/app/workers/pipeline.py#L77) · [analyzer.py L421](../../../03-live-clipping-agent/backend/app/services/analyzer.py#L421)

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

### Persisted task states, SSE and retry

The uploading state at 95% means saving the plan, not uploading a rendered video. SSE derives its updates from task storage. A retry is a new execution of the worker; it is not an automatic provider fallback.

95% 的 uploading 阶段实际保存计划，不传输剪辑成片。SSE 从任务状态读取进度。重试重新运行 Worker，不会自动替换失败的 Provider。

[Mermaid](diagrams/sse-retry.mmd) · [SVG](diagrams/sse-retry.svg) · [tasks.py L96](../../../03-live-clipping-agent/backend/app/api/tasks.py#L96) · [tasks.py L159](../../../03-live-clipping-agent/backend/app/api/tasks.py#L159) · [task_progress.py](../../../03-live-clipping-agent/backend/app/services/task_progress.py) · [task_lifecycle.py](../../../03-live-clipping-agent/backend/app/services/task_lifecycle.py) · [task_runner.py](../../../03-live-clipping-agent/backend/app/services/task_runner.py)

```mermaid
stateDiagram-v2
  [*] --> Pending: create Task row
  state "downloading · claimed, 0%" as Claimed
  state "transcribing · 15 to 60%" as Transcribe
  state "analyzing · 60 to 90%" as Analyze
  state "uploading · 95%, save plans" as Persist
  state "done · 100%" as Done
  state "failed · error_message" as Failed
  Pending --> Claimed: process-local runner claims oldest pending
  Claimed --> Transcribe: audio ready
  Transcribe --> Analyze: transcript saved
  Analyze --> Persist: plans validated
  Persist --> Done: Clip rows committed
  Claimed --> Failed: source missing
  Claimed --> Pending: recover interrupted state on startup
  Transcribe --> Failed: ASR error or no speech
  Analyze --> Failed: no valid clip
  Persist --> Failed: write failed
  Failed --> Pending: retry resets outputs for worker scan
  Done --> Pending: explicit retry clears old output
  Done --> [*]: SSE terminal snapshot
```

### Browser MP4 export and SKU receipt

The browser sends MP4 bytes in multipart. The shared receiver computes the SHA-256 and returns it with the receipt. Historical acceptance verified clip interval, decodability and ZIP content separately from upload.

浏览器通过 multipart 发送 MP4。本次交付的 SHA-256 由共享接收端计算后通过回执返回。历史验收分别核对了时间区间、视频解码及 ZIP 文件内容。

[Mermaid](diagrams/export-delivery.mmd) · [SVG](diagrams/export-delivery.svg) · [videoClipExporter.ts](../../../03-live-clipping-agent/frontend/src/services/videoClipExporter.ts) · [ClipDeliveryModal.tsx](../../../03-live-clipping-agent/frontend/src/components/ClipDeliveryModal.tsx) · [delivery.py L98](../../../03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [test_stage5_clip_delivery.py](../../../tests/test_stage5_clip_delivery.py)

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

### SSE progress and terminal task refresh

The backend polls Task every second and emits progress, message, status and queue position. The server emits the terminal status once. React refetches the task details on done, closes EventSource on done or failed, and falls back to polling on stream errors.

后端每秒读取任务记录，发出进度、消息、状态与排队位置。后端推送 done 或 failed 后结束流；React 在任一终态关闭 EventSource，收到 done 时刷新完整任务详情，连接异常时改用轮询。

[Mermaid](diagrams/sse-progress.mmd) · [SVG](diagrams/sse-progress.svg) · [tasks.py L159](../../../03-live-clipping-agent/backend/app/api/tasks.py#L159) · [task_progress.py](../../../03-live-clipping-agent/backend/app/services/task_progress.py) · [TaskDetailPage.tsx L198](../../../03-live-clipping-agent/frontend/src/pages/TaskDetailPage.tsx#L198)

```mermaid
sequenceDiagram
  participant W as Background worker
  participant DB as Task store
  participant S as task_progress_sse
  participant B as React TaskDetailPage
  participant A as Task detail API
  B->>S: EventSource GET /api/tasks/{id}/progress
  loop While task is nonterminal
    W->>DB: update_task_progress stores status and message
    S->>DB: Read task and queue position
    S-->>B: data event with progress, message and status
    B->>B: Update task status shown in the UI
    Note over S,B: Poll interval is one second
  end
  alt done or failed
    S-->>B: Terminal status and close stream
    B->>B: Close EventSource
    opt done
      B->>A: GET /api/tasks/{id} for final Clip rows
    end
  else EventSource error
    B->>A: Fall back to task-detail polling
  end
```

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 前端抽音 | 浏览器从源视频提取音频可减少上传原视频的需要。 | 区分抽音路径与原视频路径的验证前提。 |
| 状态 | 后台持久化任务状态，SSE 展示阶段进度。 | 以任务 API done 或 failed 作为真值。 |
| 完整性 | SHA-256 连接导出字节与 05 收据。 | 比较导出和下载文件摘要。 |

## Technical Deep Dive

### 前端抽音

浏览器从源视频提取音频可减少上传原视频的需要。

讨论与验证。区分抽音路径与原视频路径的验证前提。

### ASR 契约

适配器输出内容和时间，分段转录需要合并偏移。

讨论与验证。比对转录时间与原始音频长度。

### 分析边界

LLM 生成计划，系统以转录时间范围校验和对齐。

讨论与验证。解释短片段为什么可能无切片。

### 状态

后台持久化任务状态，SSE 展示阶段进度。

讨论与验证。以任务 API done 或 failed 作为真值。

### 恢复

分析复验可以使用已落库转录结果，模型请求与浏览器重试分开。

讨论与验证。举历史长音频续验说明。

### 导出

FFmpeg.wasm 在客户端用原始视频导出 MP4/ZIP。

讨论与验证。视频计划正确仍需解码和时长核对。

### 完整性

SHA-256 连接导出字节与 05 收据。

讨论与验证。比较导出和下载文件摘要。

### 授权

03 服务器向共享后端换取专用 token，浏览器不拿服务凭据。

讨论与验证。缺服务身份时查看失败结果。

### 错误分层

ASR 欠费、任务状态和存储缺失由不同层报告。

讨论与验证。比较 Arrearage 与 503 的排查入口。

### 资源

任务重试整理输出状态，原文件和本地任务存储有各自生命周期。

讨论与验证。检查失败重试不会沿用半成品。

## Engineering cases / 工程案例

### 短合成媒体未生成切片

- 实现。模型返回空计划被作为明确业务失败处理。
- 证据。workers/pipeline.py；历史短素材证据。
- 限制。不能据此推断任意长视频质量。

### 长音频已转录但验收脚本误判

- 实现。改用任务 API 判断终态，复用原转录，验证 ZIP 和可解码 MP4。
- 证据。公开验证摘要；历史真实 ASR 和分析。
- 限制。最近一次 ASR 欠费，示例不承诺新的付费转录。

## Evidence and implementation limits

历史 35.553 秒合成语音真实 ASR 与分析产生单条计划，ZIP 内 MP4 可解码。后来 ASR 返回 Arrearage。当前演示复用夹具。 One historical real-ASR synthetic run validated a decodable export. A later request returned Arrearage; the local demo uses prepared media.

ai-slice-course-main。复用 UI 与切片引擎；平台贡献是 SKU 交付、服务身份和文件验证。 Reused the recorded media baseline. Added SKU delivery, scoped service forwarding and file-level verification.
