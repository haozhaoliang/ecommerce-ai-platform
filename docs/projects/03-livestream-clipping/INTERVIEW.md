# Interview guide / AI 直播视频分析与智能切片工作台

[源码与流程图](ARCHITECTURE.md) · [简历](RESUME.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 1 分钟介绍

直播回放需要可审查的片段计划，导出字节必须与实际时间范围、SKU 和来源任务对应。 ai-slice-course-main。复用 UI 与切片引擎；平台贡献是 SKU 交付、服务身份和文件验证。 历史 35.553 秒合成语音真实 ASR 与分析产生单条计划，ZIP 内 MP4 可解码。后来 ASR 返回 Arrearage。当前演示复用夹具。

## 3 分钟项目介绍

按角色（直播剪辑、运营及素材审核）、实际运行路径、一个可重现异常和验证证据展开。用已完成的合成任务查看时间范围，使用原视频导出或发送已导出的 MP4。历史真实素材仅复用公开验收摘要。 复盘 短合成媒体未生成切片 时，追踪触发状态和保存证据。

## 5 分钟技术说明

打开 [业务时序图](ARCHITECTURE.md#browser-mp4-export-and-sku-receipt)。以 upload/audio + tasks → task_id；GET task/progress → SSE；POST delivery/clips → task_id、clip_index、sku_code、MP4。 为入口，沿着 [`pipeline.py`](../../../03-live-clipping-agent/backend/app/workers/pipeline.py) · [`transcriber.py`](../../../03-live-clipping-agent/backend/app/services/transcriber.py) · [`analyzer.py`](../../../03-live-clipping-agent/backend/app/services/analyzer.py) · [`tasks.py`](../../../03-live-clipping-agent/backend/app/api/tasks.py) · [`delivery.py`](../../../03-live-clipping-agent/backend/app/api/delivery.py) 说明代码责任、状态门禁及降级。最后交代 短片段可能无有效计划；ASR 失败保持失败状态；任务终态以 API 为准；缺存储返回错误。

## 20 道实现与验证题

### 1. 前端抽音的实现和边界是什么？

浏览器从源视频提取音频可减少上传原视频的需要。 建议沿 [`pipeline.py`](../../../03-live-clipping-agent/backend/app/workers/pipeline.py) 核对；模块证据以架构章节引用为准。

### 2. 如何设计「前端抽音」的验收或反例？

区分抽音路径与原视频路径的验证前提。 记录输入、所走分支及实际状态。浏览器从源视频提取音频可减少上传原视频的需要。

### 3. ASR 契约的实现和边界是什么？

适配器输出内容和时间，分段转录需要合并偏移。 建议沿 [`transcriber.py`](../../../03-live-clipping-agent/backend/app/services/transcriber.py) 核对；模块证据以架构章节引用为准。

### 4. 如何设计「ASR 契约」的验收或反例？

比对转录时间与原始音频长度。 记录输入、所走分支及实际状态。适配器输出内容和时间，分段转录需要合并偏移。

### 5. 分析边界的实现和边界是什么？

LLM 生成计划，系统以转录时间范围校验和对齐。 建议沿 [`analyzer.py`](../../../03-live-clipping-agent/backend/app/services/analyzer.py) 核对；模块证据以架构章节引用为准。

### 6. 如何设计「分析边界」的验收或反例？

解释短片段为什么可能无切片。 记录输入、所走分支及实际状态。LLM 生成计划，系统以转录时间范围校验和对齐。

### 7. 状态的实现和边界是什么？

后台持久化任务状态，SSE 展示阶段进度。 建议沿 [`tasks.py`](../../../03-live-clipping-agent/backend/app/api/tasks.py) 核对；模块证据以架构章节引用为准。

### 8. 如何设计「状态」的验收或反例？

以任务 API done 或 failed 作为真值。 记录输入、所走分支及实际状态。后台持久化任务状态，SSE 展示阶段进度。

### 9. 恢复的实现和边界是什么？

分析复验可以使用已落库转录结果，模型请求与浏览器重试分开。 建议沿 [`delivery.py`](../../../03-live-clipping-agent/backend/app/api/delivery.py) 核对；模块证据以架构章节引用为准。

### 10. 如何设计「恢复」的验收或反例？

举历史长音频续验说明。 记录输入、所走分支及实际状态。分析复验可以使用已落库转录结果，模型请求与浏览器重试分开。

### 11. 导出的实现和边界是什么？

FFmpeg.wasm 在客户端用原始视频导出 MP4/ZIP。 建议沿 [`pipeline.py`](../../../03-live-clipping-agent/backend/app/workers/pipeline.py) 核对；模块证据以架构章节引用为准。

### 12. 如何设计「导出」的验收或反例？

视频计划正确仍需解码和时长核对。 记录输入、所走分支及实际状态。FFmpeg.wasm 在客户端用原始视频导出 MP4/ZIP。

### 13. 完整性的实现和边界是什么？

SHA-256 连接导出字节与 05 收据。 建议沿 [`transcriber.py`](../../../03-live-clipping-agent/backend/app/services/transcriber.py) 核对；模块证据以架构章节引用为准。

### 14. 如何设计「完整性」的验收或反例？

比较导出和下载文件摘要。 记录输入、所走分支及实际状态。SHA-256 连接导出字节与 05 收据。

### 15. 授权的实现和边界是什么？

03 服务器向共享后端换取专用 token，浏览器不拿服务凭据。 建议沿 [`analyzer.py`](../../../03-live-clipping-agent/backend/app/services/analyzer.py) 核对；模块证据以架构章节引用为准。

### 16. 如何设计「授权」的验收或反例？

缺服务身份时查看失败结果。 记录输入、所走分支及实际状态。03 服务器向共享后端换取专用 token，浏览器不拿服务凭据。

### 17. 错误分层的实现和边界是什么？

ASR 欠费、任务状态和存储缺失由不同层报告。 建议沿 [`tasks.py`](../../../03-live-clipping-agent/backend/app/api/tasks.py) 核对；模块证据以架构章节引用为准。

### 18. 如何设计「错误分层」的验收或反例？

比较 Arrearage 与 503 的排查入口。 记录输入、所走分支及实际状态。ASR 欠费、任务状态和存储缺失由不同层报告。

### 19. 资源的实现和边界是什么？

任务重试整理输出状态，原文件和本地任务存储有各自生命周期。 建议沿 [`delivery.py`](../../../03-live-clipping-agent/backend/app/api/delivery.py) 核对；模块证据以架构章节引用为准。

### 20. 如何设计「资源」的验收或反例？

检查失败重试不会沿用半成品。 记录输入、所走分支及实际状态。任务重试整理输出状态，原文件和本地任务存储有各自生命周期。

## 5 道高难架构设计题

### 21. 如果目标运行模式切换，如何声明依赖并隔离状态？

API :8003, UI :3003, explicit database and storage; original media for export; shared service for delivery. 用已完成的合成任务查看时间范围，使用原视频导出或发送已导出的 MP4。历史真实素材仅复用公开验收摘要。

### 22. 面对使用方权限和业务数据边界，哪些检查必须放在服务端？

分析复验可以使用已落库转录结果，模型请求与浏览器重试分开。 upload/audio + tasks → task_id；GET task/progress → SSE；POST delivery/clips → task_id、clip_index、sku_code、MP4。

### 23. 如果有人提出换为单步黑盒服务，保留哪些状态或证据接口？

适配器输出内容和时间，分段转录需要合并偏移。 03 服务器向共享后端换取专用 token，浏览器不拿服务凭据。

### 24. 如何设计错误预算与失败处理，避免多次远端调用掩盖业务状态？

短片段可能无有效计划；ASR 失败保持失败状态；任务终态以 API 为准；缺存储返回错误。 ASR 欠费、任务状态和存储缺失由不同层报告。

### 25. 上线前优先选择什么对照或验收？什么结果仍无法推断？

视频计划正确仍需解码和时长核对。 历史 35.553 秒合成语音真实 ASR 与分析产生单条计划，ZIP 内 MP4 可解码。后来 ASR 返回 Arrearage。当前演示复用夹具。

## 5 道故障及决策追问

### 26. 如何复盘「短合成媒体未生成切片」？

模型返回空计划被作为明确业务失败处理。 可核对 workers/pipeline.py；历史短素材证据。 不能据此推断任意长视频质量。

### 27. 如何复盘「长音频已转录但验收脚本误判」？

改用任务 API 判断终态，复用原转录，验证 ZIP 和可解码 MP4。 可核对 公开验证摘要；历史真实 ASR 和分析。 最近一次 ASR 欠费，示例不承诺新的付费转录。

### 28. 打开页面成功但业务操作失败，如何逐层定位？

API :8003, UI :3003, explicit database and storage; original media for export; shared service for delivery. 接着核对契约与身份。upload/audio + tasks → task_id；GET task/progress → SSE；POST delivery/clips → task_id、clip_index、sku_code、MP4。

### 29. 如何向面试官解释截图与真实调用证据的范围？

历史 35.553 秒合成语音真实 ASR 与分析产生单条计划，ZIP 内 MP4 可解码。后来 ASR 返回 Arrearage。当前演示复用夹具。

### 30. 一次真实工作流通过后，哪些替代或优化仍需要另行验证？

短片段可能无有效计划；ASR 失败保持失败状态；任务终态以 API 为准；缺存储返回错误。 检查失败重试不会沿用半成品。

## 容易受到质疑的内容和补强建议

历史 35.553 秒合成语音真实 ASR 与分析产生单条计划，ZIP 内 MP4 可解码。后来 ASR 返回 Arrearage。当前演示复用夹具。 复习「导出」的对照实验与「长音频已转录但验收脚本误判」的失败路径，现场先定位源码再报证据，避免把技术方向陈述为完整生产能力。

## 读图时必须说明的边界

任务 95% 的 uploading 保存计划，实际 MP4 由浏览器 FFmpeg.wasm 导出。重试由后台扫描 pending 任务。

The 95% uploading state persists plans. FFmpeg.wasm exports the MP4 in the browser, and the runner scans pending retries.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
