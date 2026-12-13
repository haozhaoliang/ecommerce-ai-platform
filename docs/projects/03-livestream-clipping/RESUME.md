# Résumé / AI 直播视频分析与智能切片工作台

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**AI 直播视频分析与智能切片工作台** · React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE

直播回放需要可审查的片段计划，导出字节必须与实际时间范围、SKU 和来源任务对应。 ai-slice-course-main。复用 UI 与切片引擎；平台贡献是 SKU 交付、服务身份和文件验证。

- 浏览器从源视频提取音频可减少上传原视频的需要。
- 适配器输出内容和时间，分段转录需要合并偏移。
- LLM 生成计划，系统以转录时间范围校验和对齐。
- 后台持久化任务状态，SSE 展示阶段进度。

历史 35.553 秒合成语音真实 ASR 与分析产生单条计划，ZIP 内 MP4 可解码。后来 ASR 返回 Arrearage。当前演示复用夹具。

## English project entry

**AI-Powered Livestream Video Intelligence** · React, TypeScript, FastAPI, SQLAlchemy, ASR, FFmpeg.wasm, FFmpeg, SSE

Livestream editors need reviewable, timestamped cut plans and a receipt for the exact media bytes delivered. Reused the recorded media baseline. Added SKU delivery, scoped service forwarding and file-level verification.

- FFmpeg.wasm extracts audio.
- Worker produces timestamped plan.
- Persisted state streamed over SSE.
- Browser export and SKU-bound receipt.

One historical real-ASR synthetic run validated a decodable export. A later request returned Arrearage; the local demo uses prepared media.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- 适配器输出内容和时间，分段转录需要合并偏移。
- LLM 生成计划，系统以转录时间范围校验和对齐。
- 后台持久化任务状态，SSE 展示阶段进度。

- FFmpeg.wasm extracts audio.
- Worker produces timestamped plan.
- Persisted state streamed over SSE.
### LLM Application Engineer

- 后台持久化任务状态，SSE 展示阶段进度。
- 分析复验可以使用已落库转录结果，模型请求与浏览器重试分开。
- FFmpeg.wasm 在客户端用原始视频导出 MP4/ZIP。

- Worker produces timestamped plan.
- Persisted state streamed over SSE.
- Browser export and SKU-bound receipt.
### Forward Deployed Engineer (FDE)

- SHA-256 连接导出字节与 05 收据。
- 03 服务器向共享后端换取专用 token，浏览器不拿服务凭据。
- ASR 欠费、任务状态和存储缺失由不同层报告。

- Persisted state streamed over SSE.
- Browser export and SKU-bound receipt.
- FFmpeg.wasm extracts audio.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

任务 95% 的 uploading 保存计划，实际 MP4 由浏览器 FFmpeg.wasm 导出。重试由后台扫描 pending 任务。

The 95% uploading state persists plans. FFmpeg.wasm exports the MP4 in the browser, and the runner scans pending retries.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
