# AI-Powered Livestream Video Intelligence

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../03-live-clipping-agent/README.md)

Livestream editors need reviewable, timestamped cut plans and a receipt for the exact media bytes delivered.

## Roles and stack

livestream editors, operators and asset reviewers. React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Inspect a pre-completed synthetic task and export with its original video or deliver a prepared MP4.

![AI-Powered Livestream Video Intelligence running example](../../screenshots/clip-delivery.png)

## Architecture and workflow

```mermaid
flowchart LR
    N0["Editor + original media"] -->|"request"| N1["Task worker"]
    N1["Task worker"] -->|"validation"| N2["ASR or analysis adapter"]
    N2["ASR or analysis adapter"] -->|"dispatch"| N3["Browser export and asset API"]
```

```mermaid
flowchart LR
    N0["本地源视频 / Local media"] -->|"input"| N1["转录与分析 / ASR and LLM"]
    N1["转录与分析 / ASR and LLM"] -->|"state"| N2["任务状态 / Task state"]
    N2["任务状态 / Task state"] -->|"result"| N3["切片交付 / Clip delivery"]
```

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
