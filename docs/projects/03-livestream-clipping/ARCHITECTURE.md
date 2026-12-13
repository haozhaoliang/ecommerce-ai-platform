# Architecture and technical deep dive / AI 直播视频分析与智能切片工作台

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

直播回放需要可审查的片段计划，导出字节必须与实际时间范围、SKU 和来源任务对应。 Livestream editors need reviewable, timestamped cut plans and a receipt for the exact media bytes delivered.

## Runtime and contracts

React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE. API :8003, UI :3003, explicit database and storage; original media for export; shared service for delivery.. upload/audio + tasks → task_id；GET task/progress → SSE；POST delivery/clips → task_id、clip_index、sku_code、MP4。

[`pipeline.py`](../../../03-live-clipping-agent/backend/app/workers/pipeline.py) · [`transcriber.py`](../../../03-live-clipping-agent/backend/app/services/transcriber.py) · [`analyzer.py`](../../../03-live-clipping-agent/backend/app/services/analyzer.py) · [`tasks.py`](../../../03-live-clipping-agent/backend/app/api/tasks.py) · [`delivery.py`](../../../03-live-clipping-agent/backend/app/api/delivery.py)

## Architecture

```mermaid
flowchart LR
    N0["Editor + original media"] -->|"request"| N1["Task worker"]
    N1["Task worker"] -->|"validation"| N2["ASR or analysis adapter"]
    N2["ASR or analysis adapter"] -->|"dispatch"| N3["Browser export and asset API"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["本地源视频 / Local media"] -->|"input"| N1["转录与分析 / ASR and LLM"]
    N1["转录与分析 / ASR and LLM"] -->|"state"| N2["任务状态 / Task state"]
    N2["任务状态 / Task state"] -->|"result"| N3["切片交付 / Clip delivery"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Editor + original media
    participant K as Task worker
    participant G as ASR or analysis adapter
    participant S as Browser export and asset API
    C->>K: Submit
    K->>G: Validate timestamps
    alt Eligible
        G-->>K: Validated state
        K->>S: Confirm bytes and SKU
        S-->>K: Result or reference
        K-->>C: Task state to UI and file receipt
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Editor + original media" as Input
    state "Task worker" as Check
    state "ASR or analysis adapter" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Work --> Check: Explicit retry
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

短片段可能无有效计划；ASR 失败保持失败状态；任务终态以 API 为准；缺存储返回错误。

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
