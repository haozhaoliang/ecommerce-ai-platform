# 07 MCP and Agent Platform / MCP 与 Agent 共享服务

[部署](../docs/deployment/LOCAL_DEVELOPMENT.md) · [安全](../docs/security/RBAC_PERMISSION_MATRIX.md) · [验收](../docs/public/VERIFICATION.md)

07 exposes reusable model, retrieval, memory and prompt services. Its HTTP gateway identifies the calling project and uses MCP sessions to list or call tools. Example clients here are independent of the 01 product workspace.

```mermaid
flowchart LR
    C["Project HTTP client"] -->|"X-API-Key"| A["FastAPI authentication and quota middleware"]
    A --> R["Tool and prompt routes"]
    R --> M["MCPClientManager · streamable HTTP sessions"]
    M --> L["LLM gateway · 9001"]
    M --> K["RAG · 9002"]
    M --> N["Memory · 9003"]
    M --> P["Prompt Hub · 9004"]
    H["Management UI"] -->|"Public health"| R
    STD["Separate catalog stdio server"] -->|"Catalog API when configured"| DATA["Shared catalog"]
```

| Entry | Responsibility |
| --- | --- |
| [gateway/main.py](gateway/main.py), [router.py](gateway/router.py) | FastAPI entry, `POST /api/tool/list`, `POST /api/tool/call`, `GET /api/health`, `GET /api/quota/usage` |
| [auth.py](gateway/auth.py) and [quota.py](gateway/quota.py) | Project key resolution and `QuotaTracker` |
| [mcp_client_manager.py](gateway/mcp_client_manager.py), [config.yaml](gateway/config.yaml) | Downstream discovery and session management |
| [shared services](shared), [catalog stdio tool](scripts/stdio_catalog_server.py) | Service implementations and a separate adapter for catalog inspection |

调用工具传入服务名、工具名和参数，返回工具结果。健康检查开放，项目工具和用量接口需要已配置项目 Key。门户 JWT 不代替网关 Key。检索与记忆工具以认证项目作为命名空间；与当前身份不符的调用在下游执行前拒绝。[网关范围回归](../tests/test_mcp_project_scope.py)配额按项目记录在进程内，重启不保留，不可用作持久账单或分布式限流。项目密钥从本机环境读取。健康状态仅证明连接和工具发现。

From this directory, install dependencies with `uv sync`, copy [.env.example](.env.example) for local configuration, and run `uv run python scripts/start_all_services.py`. The gateway listens on 8007. Start the separate page with `python3 -m http.server 3007 --bind 127.0.0.1 --directory management`. Previous tests observed health and authorization responses and catalog stdio behavior. Hosted model calls and all protected tools were outside that health run. Avoid enabling real providers just to collect screenshots.
