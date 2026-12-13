# Architecture and technical deep dive / 企业 MCP 工具与模型服务网关

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

不同工具服务需要统一发现和调用，项目身份、配额和错误状态要与模型效果分开。 Applications need a consistent, project-scoped gateway to discover and call model, retrieval, memory and prompt tools.

## Runtime and contracts

FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite. 8007 HTTP gateway; 9001–9004 MCP; optional shared catalog for the separate stdio server.. GET /api/health；POST /api/tool/list、/api/tool/call；GET /api/quota/usage。

[`auth.py`](../../../07-mcp-agent-platform/gateway/auth.py) · [`quota.py`](../../../07-mcp-agent-platform/gateway/quota.py) · [`router.py`](../../../07-mcp-agent-platform/gateway/router.py) · [`mcp_client_manager.py`](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [`stdio_catalog_server.py`](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py)

## Architecture

```mermaid
flowchart LR
    N0["Project request and API key"] -->|"request"| N1["HTTP gateway"]
    N1["HTTP gateway"] -->|"validation"| N2["Auth and quota"]
    N2["Auth and quota"] -->|"dispatch"| N3["MCP service"]
```

## Control and data flow

```mermaid
flowchart LR
    N0["项目客户 / Project client"] -->|"input"| N1["授权与配额 / Auth and quota"]
    N1["授权与配额 / Auth and quota"] -->|"state"| N2["MCP 会话 / MCP sessions"]
    N2["MCP 会话 / MCP sessions"] -->|"result"| N3["下游服务 / Downstream result"]
```

## Interaction sequence

```mermaid
sequenceDiagram
    participant C as Project request and API key
    participant K as HTTP gateway
    participant G as Auth and quota
    participant S as MCP service
    C->>K: Submit
    K->>G: Authorize project
    alt Eligible
        G-->>K: Validated state
        K->>S: Dispatch configured service
        S-->>K: Result or reference
        K-->>C: Tool result or clear error
    else Rejected or unavailable
        G-->>K: Error or empty evidence
        K-->>C: Explicit status
    end
```

## Lifecycle and failure handling

```mermaid
stateDiagram-v2
    [*] --> Input
    state "Project request and API key" as Input
    state "HTTP gateway" as Check
    state "Auth and quota" as Work
    state "Outcome persisted or reported" as Done
    Input --> Check
    Check --> Work: allowed
    Check --> Failed: blocked
    Work --> Done: completed
    Work --> Failed: error
    Work --> Check: Browse another tool
    Done --> [*]
    Failed --> [*]
```

These diagrams describe business or execution states. Diagram aliases are explanatory labels; use the source links above for exact API and persistence names.

无项目 Key 拒绝受保护接口；配额进程内且重启清空；存活或工具发现不代替真实 Provider 测试。

## Architecture comparison / 技术取舍

| Concern | Implemented design | Comparison or validation |
| --- | --- | --- |
| 协议边界 | 前端使用业务 HTTP；网关到服务使用 MCP。 | 解释 Tool Calling 与 MCP 的层次差异。 |
| 项目身份 | X-API-Key 对应项目，门户 JWT 不等价。RAG 和 Memory 工具的 project_id 由当前认证项目绑定，冲突时在转发前拒绝。 | 匿名 /api/quota/usage 的受保护状态。 |
| stdio | 目录工具以独立子进程处理 SDK 协议。 | 对比 streamable HTTP 的地址与生命周期。 |

## Technical Deep Dive

### 协议边界

前端使用业务 HTTP；网关到服务使用 MCP。

讨论与验证。解释 Tool Calling 与 MCP 的层次差异。

### 工具发现

网关按服务连接管理并调用 list tools。

讨论与验证。查找健康结果中工具计数的来源。

### 模型路由

LLM 服务独立报告自身模型能力，不能外推全平台共用。

讨论与验证。01 客服和 07 的默认路径区别。

### 项目身份

X-API-Key 对应项目，门户 JWT 不等价。RAG 和 Memory 工具的 project_id 由当前认证项目绑定，冲突时在转发前拒绝。

讨论与验证。匿名 /api/quota/usage 的受保护状态。

### 配额

QuotaTracker 只在进程内。

讨论与验证。如何说明多进程和重启限制？

### HTTP 会话

FastMCP 的 stateless_http 配置修复连续会话边界。

讨论与验证。比较受退出影响的有状态会话与当前路径。

### stdio

目录工具以独立子进程处理 SDK 协议。

讨论与验证。对比 streamable HTTP 的地址与生命周期。

### 目录只读

有共享目录配置时使用专用身份按准确 SKU 查询。

讨论与验证。验证未知 SKU 和失效 token。

### 存储

Chroma 服务处理知识检索，Memory 使用 SQLite。

讨论与验证。解释为什么两者的状态不可混作全平台数据库。

### Prompt

Prompt Hub 提供模板服务，当前没有由此推导出的全平台版本治理。

讨论与验证。说明怎样验收真正的 prompt rollout。

## Engineering cases / 工程案例

### 首次调用后 HTTP 500

- 实现。下游 FastMCP 调整为无状态 HTTP 会话，避免关闭会话破坏任务组。
- 证据。shared/*/server.py；历史连续健康与工具发现。
- 限制。目前证据未涵盖生产并发。

### 需要复用商品查询工具

- 实现。stdio 目录适配通过共享服务读取可售数，保留离线合成路径。
- 证据。stdio_catalog_server.py；历史与 REST 结果核对。
- 限制。示例接入不代表所有业务模块经 07。

## Project namespace boundary

[Gateway regression](../../../tests/test_mcp_project_scope.py) uses synthetic identities and verifies that the authenticated project determines retrieval and memory scope. Downstream services remain on loopback in the supported local topology.

## Evidence and implementation limits

历史验证四个服务、项目鉴权和 stdio 目录读取。当前账户不能据此宣称所有模型调用已通过统一网关。 Earlier runs verified service health, scoped authorization and a catalog stdio call. This is separate from live-model quality.

MCP_Agent-master/mcp-demo。复用共享工具；平台修改会话生命周期、目录适配和联通证据。 Reused the recorded MCP baseline. Platform work includes lifecycle compatibility and a shared catalog adapter.
