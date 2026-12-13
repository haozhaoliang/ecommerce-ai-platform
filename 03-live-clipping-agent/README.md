# 03 Live Clipping Agent / 直播切片 Agent

[Local setup](../docs/deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../docs/public/VERIFICATION.md) · [Screenshots](../docs/screenshots/README.md)

## Use case and stack / 场景与技术栈

An operator turns a replay into timestamped clip proposals, chooses a clip, exports a local MP4 and can deliver it to 05 with an exact SKU. React, TypeScript and Vite provide the workspace. FFmpeg.wasm extracts audio or cuts the local source. FastAPI and SQLAlchemy own task state, while the configured ASR and chat providers produce segments and clip plans. Native FFmpeg supports server-side media operations in the video path.

运营从回放中提取带时间边界的候选片段。支持本地导出和 SKU 关联交付，文件来源与正文审核分开。页面通过 SSE 显示任务状态，完成以任务 API 为准。

```mermaid
flowchart LR
    M["Local replay"] --> X["Browser FFmpeg.wasm extracts audio"]
    X --> U["Upload audio and create task"]
    U --> T["Worker transcribes via ASR adapter"]
    T --> A["LLM analyzes timestamped transcript"]
    A --> B["Validate boundaries and persist clip plan"]
    B --> S["Task API and SSE report status"]
    B --> E["Browser cuts original media and packages ZIP"]
    M --> E
    E -->|"Operator selects exported MP4 and exact SKU"| D["03 delivery proxy → 05 bytes and receipt"]
```

## Source and contracts / 源码与契约

| Entry | Responsibility |
| --- | --- |
| [upload.py](backend/app/api/upload.py), [tasks.py](backend/app/api/tasks.py) | `POST /api/upload/audio`, `POST /api/tasks`, `GET /api/tasks/{task_id}` and SSE `/progress` |
| [pipeline.py](backend/app/workers/pipeline.py) | `run_video_pipeline` runs transcription, analysis and task state writes |
| [transcriber.py](backend/app/services/transcriber.py), [analyzer.py](backend/app/services/analyzer.py) | ASR adapter selection, timestamp handling and clip plan parsing |
| [FFmpeg runtime](frontend/src/services/ffmpegRuntime.ts), [TaskDetailPage](frontend/src/pages/TaskDetailPage.tsx) | Browser runtime, source file and export/ZIP interactions |
| [delivery.py](backend/app/api/delivery.py) | `GET /api/delivery/skus` and multipart `POST /api/delivery/clips` with task, clip index, SKU and MP4 |

Tasks persist status and progress. Plans include timestamp boundaries, title and analysis metadata. Short media can produce no eligible clip. Failed tasks stay visibly failed. Browser export needs the original file; browser resources and media format matter. The proxy validates that the clip belongs to a completed task and uses a scoped identity for 05. Missing storage produces a clear error; byte mismatches under the existing key return conflict.

## Run and verify / 启动与验收

The [isolated demo](../README.md#quickstart) starts from a finished synthetic task, with an MP4 for demonstrating delivery without ASR or model usage. To run 03 separately, install backend dependencies from the locked environment (`uv sync --locked --extra demo --python 3.11`), configure its task database and storage via [backend/.env.example](backend/.env.example), and run `uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8003` from `backend`. Run `npm ci` and `npm run dev` in `frontend` for port 3003. Full transcription and analysis require an explicitly selected supported provider or offline fixture mode.

Historical real validation used 35.553 seconds of synthetic speech. It verified persisted transcription, a valid plan and a decodable exported MP4; the subsequent offline demo checked receipt and byte-level download. A later real ASR request failed with `Arrearage`. There is no published six-hour throughput or memory benchmark. See [task and provider tests](backend/tests).
