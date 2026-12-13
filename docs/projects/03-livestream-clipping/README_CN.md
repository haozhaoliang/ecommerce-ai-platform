# AI 直播视频分析与智能切片工作台

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../03-live-clipping-agent/README.md)

直播回放需要可审查的片段计划，导出字节必须与实际时间范围、SKU 和来源任务对应。

## 角色与技术栈

直播剪辑、运营及素材审核. React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

用已完成的合成任务查看时间范围，使用原视频导出或发送已导出的 MP4。历史真实素材仅复用公开验收摘要。

![AI 直播视频分析与智能切片工作台 running example](../../screenshots/clip-delivery.png)

## 架构与业务流程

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
