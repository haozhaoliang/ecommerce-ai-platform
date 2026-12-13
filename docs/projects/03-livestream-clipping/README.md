# AI-Powered Livestream Video Intelligence

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/03-livestream-clipping/)

![media timeline](../../portfolio/artwork/03-overview-en.svg)

Persisted task status is authoritative for terminal refresh. Other modules receive an uploaded asset receipt.

[Historical synthetic media · delivery receipt and SKU](../../screenshots/clip-delivery.png)

### Use case and design

- **Target users** · Livestream operators and clip editors
- **Business problem** · Long-audio transcription must preserve timing. Clip plans need to match the original video and exported files need traceable SKU linkage.
- **Engineering approach** · Persist task state, align chunk offsets, update the UI with SSE or polling, and export in the browser with FFmpeg.wasm.

**How to reproduce this workflow** · Open the prepared synthetic task, select the exact SKU, upload the exported MP4, and compare the receipt with the file digest.

**Engineering contribution** · Integrated SKU delivery, scoped service identity and file-level hash verification with the recorded clip engine.

**Recorded engineering results** · Earlier real ASR and Chat acceptance used a 35.553-second synthetic source and produced a decodable MP4. The isolated offline workflow reuses a prepared clip.

**Known limits** · The public capture shows receipt and SKU binding. Provider and offline validation have separate evidence.

#### What each technology does

| Technology | Role in project 03 |
| --- | --- |
| [React / WORKERFS](../../../docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | Mount the source video in the browser and prepare audio plus the start offset. |
| [FastAPI / SQLAlchemy](../../../docs/projects/03-livestream-clipping/diagrams/media-architecture.mmd) | Store uploaded audio, create a task, and persist worker progress and clip plans. |
| [ASR / timestamps](../../../docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | Transcribe chunks, merge segment offsets and align media timing when needed. |
| [LLM / clip planning](../../../docs/projects/03-livestream-clipping/diagrams/asr-clip-analysis.mmd) | Generate proposals via configured chat or offline analysis, then validate them against transcript timing. |
| [SSE / EventSource](../../../docs/projects/03-livestream-clipping/diagrams/sse-progress.mmd) | Read task progress once per second. Refresh task details at completion and poll after stream errors. |
| [FFmpeg.wasm / fflate](../../../docs/projects/03-livestream-clipping/diagrams/export-delivery.mmd) | Export MP4 in the browser and download it or deliver the bytes with a SKU to 05. |

![Browser, worker and Provider boundaries](../../portfolio/artwork/03-media-en.svg)

![Timestamp alignment and task completion](../../portfolio/artwork/03-timing-en.svg)
<!-- /portfolio -->

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../03-live-clipping-agent/README.md)

Livestream editors need reviewable, timestamped cut plans and a receipt for the exact media bytes delivered.

## Shortest demo

Inspect a pre-completed synthetic task and export with its original video or deliver a prepared MP4.

![AI-Powered Livestream Video Intelligence running example](../../screenshots/clip-delivery.png)

## Technical architecture and execution

<details>
<summary>Open the original figures and Mermaid source</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### Browser and backend media architecture

The audio path uploads extracted audio and the worker persists clip plans with file_key=None. Original media remains with the browser for local cutting. The tested offline guide may start from a completed fixture.

[Mermaid](diagrams/media-architecture.mmd) · [SVG](diagrams/media-architecture.svg) · [audioExtractor.ts](../../../03-live-clipping-agent/frontend/src/services/audioExtractor.ts) · [upload.py](../../../03-live-clipping-agent/backend/app/api/upload.py) · [pipeline.py L28](../../../03-live-clipping-agent/backend/app/workers/pipeline.py#L28) · [videoClipExporter.ts](../../../03-live-clipping-agent/frontend/src/services/videoClipExporter.ts)

![Browser and backend media architecture](diagrams/media-architecture.svg)

<details>
<summary>View native Mermaid</summary>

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

### ASR segmentation, timing and clip plan

Native Bailian inherits the chunk and offset logic from GroqASRTranscriber. The worker adds a separate video PTS offset when above one second. The analyzer aligns with transcript boundaries and applies scene-specific length rules; absence of a plan fails the task.

[Mermaid](diagrams/asr-clip-analysis.mmd) · [SVG](diagrams/asr-clip-analysis.svg) · [transcriber.py L192](../../../03-live-clipping-agent/backend/app/services/transcriber.py#L192) · [transcriber.py L271](../../../03-live-clipping-agent/backend/app/services/transcriber.py#L271) · [pipeline.py L77](../../../03-live-clipping-agent/backend/app/workers/pipeline.py#L77) · [analyzer.py L421](../../../03-live-clipping-agent/backend/app/services/analyzer.py#L421)

![ASR segmentation, timing and clip plan](diagrams/asr-clip-analysis.svg)

<details>
<summary>View native Mermaid</summary>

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

### Browser MP4 export and SKU receipt

The browser sends MP4 bytes in multipart. The shared receiver computes the SHA-256 and returns it with the receipt. Historical acceptance verified clip interval, decodability and ZIP content separately from upload.

[Mermaid](diagrams/export-delivery.mmd) · [SVG](diagrams/export-delivery.svg) · [videoClipExporter.ts](../../../03-live-clipping-agent/frontend/src/services/videoClipExporter.ts) · [ClipDeliveryModal.tsx](../../../03-live-clipping-agent/frontend/src/components/ClipDeliveryModal.tsx) · [delivery.py L98](../../../03-live-clipping-agent/backend/app/api/delivery.py#L98) · [asset_governance.py L257](../../../shared/ai-sale-suite/backend/app/routers/asset_governance.py#L257) · [test_stage5_clip_delivery.py](../../../tests/test_stage5_clip_delivery.py)

![Browser MP4 export and SKU receipt](diagrams/export-delivery.svg)

<details>
<summary>View native Mermaid</summary>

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

## Roles and stack

livestream editors, operators and asset reviewers. React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Code and contracts

[`pipeline.py`](../../../03-live-clipping-agent/backend/app/workers/pipeline.py) · [`transcriber.py`](../../../03-live-clipping-agent/backend/app/services/transcriber.py) · [`analyzer.py`](../../../03-live-clipping-agent/backend/app/services/analyzer.py) · [`tasks.py`](../../../03-live-clipping-agent/backend/app/api/tasks.py) · [`delivery.py`](../../../03-live-clipping-agent/backend/app/api/delivery.py)

API :8003, UI :3003, explicit database and storage; original media for export; shared service for delivery.

## Engineering trade-offs

- FFmpeg.wasm extracts audio
- Worker produces timestamped plan
- Persisted state streamed over SSE
- Browser export and SKU-bound receipt

- Worker produces timestamped plan.
- Browser export and SKU-bound receipt.

## Evidence and contributions

One historical real-ASR synthetic run validated a decodable export. A later request returned Arrearage; the local demo uses prepared media.

Reused the recorded media baseline. Added SKU delivery, scoped service forwarding and file-level verification.

See the architecture dossier for failure boundaries, alternatives and supporting code.
