# Résumé / 企业 MCP 工具与模型服务网关

[中文展示](README_CN.md) · [English project](README.md) · [Architecture](ARCHITECTURE.md)

## 中文项目摘要

**企业 MCP 工具与模型服务网关** · FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite

不同工具服务需要统一发现和调用，项目身份、配额和错误状态要与模型效果分开。 MCP_Agent-master/mcp-demo。复用共享工具；平台修改会话生命周期、目录适配和联通证据。

- 前端使用业务 HTTP；网关到服务使用 MCP。
- 网关按服务连接管理并调用 list tools。
- LLM 服务独立报告自身模型能力，不能外推全平台共用。
- X-API-Key 对应项目，门户 JWT 不等价。

历史验证四个服务、项目鉴权和 stdio 目录读取。当前账户不能据此宣称所有模型调用已通过统一网关。

## English project entry

**Enterprise MCP Tool and Model Gateway** · FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite

Applications need a consistent, project-scoped gateway to discover and call model, retrieval, memory and prompt tools. Reused the recorded MCP baseline. Platform work includes lifecycle compatibility and a shared catalog adapter.

- HTTP request with key.
- Authenticate and route project.
- List tools or dispatch validated calls.
- LLM, RAG, memory or prompt service.

Earlier runs verified service health, scoped authorization and a catalog stdio call. This is separate from live-model quality.

## Role-specific emphasis / 岗位定向

### AI Agent Engineer

- 网关按服务连接管理并调用 list tools。
- LLM 服务独立报告自身模型能力，不能外推全平台共用。
- X-API-Key 对应项目，门户 JWT 不等价。

- HTTP request with key.
- Authenticate and route project.
- List tools or dispatch validated calls.
### LLM Application Engineer

- X-API-Key 对应项目，门户 JWT 不等价。
- QuotaTracker 只在进程内。
- FastMCP 的 stateless_http 配置修复连续会话边界。

- Authenticate and route project.
- List tools or dispatch validated calls.
- LLM, RAG, memory or prompt service.
### Forward Deployed Engineer (FDE)

- 目录工具以独立子进程处理 SDK 协议。
- 有共享目录配置时使用专用身份按准确 SKU 查询。
- Chroma 服务处理知识检索，Memory 使用 SQLite。

- List tools or dispatch validated calls.
- LLM, RAG, memory or prompt service.
- HTTP request with key.

Claim review: historical, offline and currently validated results are scoped separately in the [evidence register](../../public/VERIFICATION.md).

## 技术表述核对 / Claim boundaries

检索与记忆工具绑定已认证的项目 ID。QuotaTracker 仅进程内按日期计数，独立目录 stdio 不经过 HTTP 网关。

RAG and memory are bound to the authenticated project. Quota is process-local, and the catalog stdio adapter bypasses the HTTP Gateway.

[源码图解](ARCHITECTURE.md#technical-diagrams--技术图解)
