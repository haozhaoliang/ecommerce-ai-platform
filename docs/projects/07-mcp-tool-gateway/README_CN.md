# 企业 MCP 工具与模型服务网关

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../07-mcp-agent-platform/README_CN.md)

不同工具服务需要统一发现和调用，项目身份、配额和错误状态要与模型效果分开。

## 角色与技术栈

应用开发者、网关维护者及服务账号. FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## 最短操作路径

启动独立网关与四个工具服务，先看公开 health，再用独立项目 Key 查询受保护接口；可单独展示目录 stdio。

![企业 MCP 工具与模型服务网关 running example](../../screenshots/07-mcp-health.png)

## 架构与业务流程

```mermaid
flowchart LR
    N0["Project request and API key"] -->|"request"| N1["HTTP gateway"]
    N1["HTTP gateway"] -->|"validation"| N2["Auth and quota"]
    N2["Auth and quota"] -->|"dispatch"| N3["MCP service"]
```

```mermaid
flowchart LR
    N0["项目客户 / Project client"] -->|"input"| N1["授权与配额 / Auth and quota"]
    N1["授权与配额 / Auth and quota"] -->|"state"| N2["MCP 会话 / MCP sessions"]
    N2["MCP 会话 / MCP sessions"] -->|"result"| N3["下游服务 / Downstream result"]
```

## 代码与契约

[`auth.py`](../../../07-mcp-agent-platform/gateway/auth.py) · [`quota.py`](../../../07-mcp-agent-platform/gateway/quota.py) · [`router.py`](../../../07-mcp-agent-platform/gateway/router.py) · [`mcp_client_manager.py`](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [`stdio_catalog_server.py`](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py)

GET /api/health；POST /api/tool/list、/api/tool/call；GET /api/quota/usage。

## 工程难点

- **协议边界**。前端使用业务 HTTP；网关到服务使用 MCP。
- **工具发现**。网关按服务连接管理并调用 list tools。
- **模型路由**。LLM 服务独立报告自身模型能力，不能外推全平台共用。
- **项目身份**。X-API-Key 对应项目，门户 JWT 不等价。

- **首次调用后 HTTP 500**。下游 FastMCP 调整为无状态 HTTP 会话，避免关闭会话破坏任务组。
- **需要复用商品查询工具**。stdio 目录适配通过共享服务读取可售数，保留离线合成路径。

## 证据范围与贡献

历史验证四个服务、项目鉴权和 stdio 目录读取。本轮新增 6 项项目范围回归。当前账户不能据此宣称所有模型调用已通过统一网关。

MCP_Agent-master/mcp-demo。复用共享工具；平台修改会话生命周期、目录适配和联通证据。

无项目 Key 拒绝受保护接口；配额进程内且重启清空；存活或工具发现不代替真实 Provider 测试。
