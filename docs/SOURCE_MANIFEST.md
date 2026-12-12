# Source and redistribution / 源码来源与授权

The project owner's authorization record of 2026-12-03 identifies the course source below as available for reuse, modification and public redistribution on MIT-equivalent terms. This record documents the owner's authorization. No upstream license has been added where one was absent. The root [MIT license](../LICENSE) applies to original platform contributions.

项目所有者于 2026-12-03 确认下列课程源码可按 MIT 同等范围复用、修改和公开发布。根许可证适用于平台原创贡献。保留已有第三方声明，未补造上游许可证。

| Public directory | Recorded origin | Included scope |
| --- | --- | --- |
| `01-ai-customer-service/customer-service` | `agent_loop-master/ai-customer-service` | Agent runtime, static customer UI, dependencies and tests |
| `02-content-agent` | `xiaohongshu_v2-main` | FastAPI, LangGraph, React frontend and dependencies |
| `03-live-clipping-agent` | `ai-slice-course-main` | FastAPI, React, FFmpeg.wasm integration, tests and migrations |
| `shared/ai-sale-suite` | `ai-sale-course-main` | Shared backend and combined frontend, tests and deployment configuration |
| `04-data-platform/frontend`, `05-ai-asset-center/frontend`, `06-sales-assessment/frontend` | Combined ai-sale frontend | Three independent entry points using the shared backend |
| `07-mcp-agent-platform` | `MCP_Agent-master/mcp-demo` | Python services, frontend and configuration templates |
| `08-model-finetuning/reference_pipeline` | Zhihu fine-tuning course code | Training, preparation and evaluation scripts and dependency manifest |
| `01-ai-customer-service/rtc` | `rtc_basic-main` | [Original BSD-style RTC and WebRTC notice](../01-ai-customer-service/rtc/LICENSE). Optional RTC implementation and bundled media are outside this public snapshot. |

Package manifests and lockfiles identify third-party dependencies installed separately. Their upstream terms apply. The release does not bundle installed dependencies. Project-generated media consists of the [synthetic demo clip](demo/fixtures/README.md) and [two reviewed local-run screenshots](screenshots/). Real customer data, private conversations, paid course documents, third-party media, competition datasets, model weights, credentials and runtime artifacts are outside this release.

依赖的名称和版本以各模块的清单与锁文件为准，单独安装后适用各自上游条款。公开素材只包含项目生成的合成样片及两张经审查的运行截图。
