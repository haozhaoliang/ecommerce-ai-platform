# Local configuration / 本地配置

Use the [guided quickstart](../../README.md#quickstart) for disposable accounts and synthetic data. Each module README describes its independent entry point and environment variables.

| Module | Setup reference |
| --- | --- |
| 01 | [Customer workspace](../../01-ai-customer-service/customer-service/README.md) |
| 02 | [Content Agent](../../02-content-agent/README.md) |
| 03 | [Live Clipping Agent](../../03-live-clipping-agent/README.md) |
| 04 | [Data platform](../../04-data-platform/README_CN.md) |
| 05 | [Asset center](../../05-ai-asset-center/README_CN.md) |
| 06 | [Sales assessment](../../06-sales-assessment/README_CN.md) |
| 07 | [MCP and Agent platform](../../07-mcp-agent-platform/README_CN.md) |
| 08 | [Training and fine-tuning](../../08-model-finetuning/README_CN.md) |

Shared settings are listed in the [environment template](../../.env.example). Keep actual credentials in your local environment. Configure third-party service budgets and timeouts before explicitly enabling a real provider.

`scripts/local_real_platform.sh` targets a separately provisioned local PostgreSQL instance and expects private runtime settings. Its optional `ECOMMERCE_LOCAL_USERNAME` selects an existing local administrator (default `admin`). The public quickstart provisions its own temporary instance and credentials through `scripts/interview_demo.sh`.

首次体验请用[隔离演示](../../README_CN.md#首次体验)。需要单独启动某个模块时，按上表对应 README 安装依赖和配置环境。真实服务配置保存在本机，个人账号和原数据库无需迁入公开目录。
