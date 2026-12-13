# Architecture and technical deep dive / 企业 MCP 工具与模型服务网关

[中文项目页](README_CN.md) · [English](README.md) · [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

不同工具服务需要统一发现和调用，项目身份、配额和错误状态要与模型效果分开。 Applications need a consistent, project-scoped gateway to discover and call model, retrieval, memory and prompt tools.

## Runtime and contracts

FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite. 8007 HTTP gateway; 9001–9004 MCP; optional shared catalog for the separate stdio server.. GET /api/health；POST /api/tool/list、/api/tool/call；GET /api/quota/usage。

[`auth.py`](../../../07-mcp-agent-platform/gateway/auth.py) · [`quota.py`](../../../07-mcp-agent-platform/gateway/quota.py) · [`router.py`](../../../07-mcp-agent-platform/gateway/router.py) · [`mcp_client_manager.py`](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [`stdio_catalog_server.py`](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py)

## Technical diagrams / 技术图解

Blue marks control gates, violet model or provider work, green tools, amber data and red failure paths. Uncolored nodes describe local steps. Mode and runtime boundaries follow the linked source.

流程图用蓝色表示权限或规则，紫色表示模型或 Provider，绿色表示工具，黄色表示存储，红色表示失败。图中标注的模式以源码配置为准。

### Gateway and four MCP services

The HTTP Gateway is used by the two example clients and the management page reads health. The 01 application has a separate MCP bridge. The read-only catalog stdio server is another independent path; it is not registered among the HTTP gateway’s four services.

两个示例客户端使用 HTTP 网关，管理页读取健康检查。01 有自己的 MCP 工具桥。只读商品 stdio 工具是独立接入，未注册进 HTTP 网关的四个下游。

[Mermaid](diagrams/service-topology.mmd) · [SVG](diagrams/service-topology.svg) · [main.py](../../../07-mcp-agent-platform/gateway/main.py) · [config.yaml](../../../07-mcp-agent-platform/gateway/config.yaml) · [mcp_client_manager.py](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [stdio_catalog_server.py](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py) · [mcp_bridge.py](../../../01-ai-customer-service/customer-service/app/enterprise/mcp_bridge.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  UI["07 examples: customer-service / writing-assistant"] --> HTTP["FastAPI HTTP Gateway :8007<br/>X-API-Key, Logger, Auth, QuotaTracker"]:::control
  MG["07 management page"] -->|public health| HTTP
  HTTP --> ROUTE["router.py · tool/list, tool/call, prompt/get"]
  ROUTE --> MCP["MCPClientManager · config.yaml<br/>Streamable HTTP sessions"]:::tool
  subgraph Services["Loopback MCP servers"]
    MCP --> L["LLM Gateway :9001"]
    MCP --> R["RAG Service :9002"]
    MCP --> M["Memory Service :9003"]
    MCP --> P["Prompt Hub :9004"]
  end
  L -->|"separate configured Chat and Embedding"| PR["OpenAI-compatible endpoints"]:::llm
  R --> CH[("Per-project Chroma collections")]:::data
  M --> SQ[("SQLite keyed by project/session")]:::data
  P --> J["JSON prompt templates"]
  CLIENT["Separate MCP stdio client"] --> STD["catalog-stdio subprocess<br/>catalog_lookup(sku_code)"]
  STD -->|"scoped login + availability"| CAT["Shared read-only catalog API"]
  STD -. "synthetic result when catalog URL unset" .-> OFF["CATALOG_DATA_JSON"]
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### HTTP tool discovery and call lifecycle

HTTP uses a short-lived streamable session per operation. Prompt get/list use the same manager with MCP prompt methods. Downstream transport errors surface as 502; health reports degraded if a service fails.

HTTP 每次操作使用短生命周期的 Streamable 会话。Prompt 获取与列表也经同一管理器调用 MCP Prompt 方法。下游调用异常返回 502，健康检查按服务显示 degraded。

[Mermaid](diagrams/http-tool-sequence.mmd) · [SVG](diagrams/http-tool-sequence.svg) · [mcp_client_manager.py](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [router.py L44](../../../07-mcp-agent-platform/gateway/router.py#L44) · [router.py L99](../../../07-mcp-agent-platform/gateway/router.py#L99) · [router.py L144](../../../07-mcp-agent-platform/gateway/router.py#L144)

```mermaid
sequenceDiagram
  participant A as Authenticated example client
  participant G as 07 HTTP Gateway
  participant M as MCPClientManager
  participant S as Configured FastMCP service
  A->>G: POST /api/tool/list with service
  G->>M: Resolve service endpoint from config
  M->>S: Open streamable HTTP and initialize session
  M->>S: list_tools
  S-->>A: Discovered names via Gateway
  A->>G: POST /api/tool/call with arguments
  G->>G: Validate project namespace where required
  G->>M: call_tool on selected service
  M->>S: New session, call tool with schema
  alt Tool/transport returns successfully
    S-->>M: Tool result
    M-->>G: Parsed payload
    G-->>A: HTTP response with result
  else Downstream call fails
    M-->>G: MCPCallError or transport failure
    G-->>A: 502 with trace_id
  end
```

### Project namespace and quota boundary

Both named stateful services receive the authenticated project namespace. Quota is checked before protected routing and updated from returned chat usage only, per project and date in this process. It is not a distributed or pre-reserved budget; HTTP health and docs are exempt.

两个有状态服务用已认证项目作为命名空间。网关在受保护请求前检查配额，只有返回 Chat 使用量后才累加，按进程、项目和日期计数。它不是分布式硬预算或预留配额，健康检查和 API 文档走豁免路径。

[Mermaid](diagrams/auth-and-quota.mmd) · [SVG](diagrams/auth-and-quota.svg) · [auth.py](../../../07-mcp-agent-platform/gateway/auth.py) · [quota.py](../../../07-mcp-agent-platform/gateway/quota.py) · [router.py L46](../../../07-mcp-agent-platform/gateway/router.py#L46) · [test_mcp_project_scope.py](../../../tests/test_mcp_project_scope.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  R["HTTP request"] --> T{"Health or API docs?"}
  T -->|public| PUB["Health probes / docs; no project budget"]
  T -->|protected| A{"AuthMiddleware maps X-API-Key"}
  A -->|invalid| X["401"]:::error
  A -->|valid| Q{"QuotaTracker daily project usage below limit?"}
  Q -->|no| TOO["429"]:::error
  Q -->|yes| ROUTE{"RAG or Memory tool call?"}
  ROUTE -->|yes| B{"Provided project_id conflicts?"}
  B -->|conflict| F["403 before forwarding"]:::error
  B -->|matches or omitted| NS["Bind authenticated project_id"]
  NS --> MCP["Dispatch to downstream MCP"]
  ROUTE -->|other protected operation| MCP
  MCP -->|chat completion usage present| UP["Increment process-local tokens"]
  MCP -->|other result| OUT["Return response"]
  UP --> OUT
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### RAG, memory and prompt execution

RAG uses Chroma’s built-in embedding and project collection, independently of the LLM Gateway embedding tool. Memory reads and writes use a project key in SQLite. Prompt Hub formats local templates. The latest 07 isolated smoke checked discovery and memory recall; it did not run paid providers.

RAG 使用 Chroma 内置向量化和项目集合，独立于 LLM Gateway Embedding 工具。Memory 用项目标识读写 SQLite，Prompt Hub 格式化本地模板。隔离烟测覆盖工具发现和记忆读取，未调用付费 Provider。

[Mermaid](diagrams/service-data-paths.mmd) · [SVG](diagrams/service-data-paths.svg) · [retriever.py](../../../07-mcp-agent-platform/shared/rag_service/retriever.py) · [server.py](../../../07-mcp-agent-platform/shared/rag_service/server.py) · [store.py](../../../07-mcp-agent-platform/shared/memory_service/store.py) · [server.py](../../../07-mcp-agent-platform/shared/prompt_hub/server.py)

```mermaid
---
config:
  flowchart:
    subGraphTitleMargin:
      top: 8
      bottom: 16
---
flowchart TB
  Q["Authorized MCP operator"] --> TYPE{"Service and method"}
  TYPE -->|ingest_document| CHUNK["chunk_document: text, heading and offsets"]
  CHUNK --> INS["Chroma collection upsert<br/>built-in embedding"]:::data
  TYPE -->|search_knowledge| RET["Open project collection<br/>empty collection returns no hits"]
  RET -->|"nonempty"| MATCH["Chroma query_texts → top_k<br/>document and score"]
  TYPE -->|"save / recall memory"| SQLITE["SQLite query or write<br/>project_id + session_id or user_id"]:::data
  TYPE -->|"get_prompt"| TMP["Select template<br/>format given arguments"]
  MATCH --> OUT["Structured tool result or rendered prompt"]
  SQLITE --> OUT
  TMP --> OUT
  classDef llm fill:#E8DDFB,stroke:#6744A6,color:#261543
  classDef control fill:#DFF3FB,stroke:#116486,color:#113240
  classDef tool fill:#E0F5EB,stroke:#167452,color:#123B2D
  classDef data fill:#FFF0D6,stroke:#9D6109,color:#4D2D00
  classDef error fill:#FBE0E3,stroke:#9D3746,color:#52151F
```

### Independent stdio catalog adapter

The catalog adapter is a FastMCP stdio process. It reads availability via the shared REST catalog when configured; when the API URL is absent, it uses the provided synthetic fixture rather than contacting the gateway.

catalog-stdio 通过 FastMCP 子进程运行。有目录 URL 时读取共享 REST 可售库存，未配置时读注入的合成夹具，不经过 HTTP Gateway。

[Mermaid](diagrams/stdio-catalog.mmd) · [SVG](diagrams/stdio-catalog.svg) · [stdio_catalog_server.py](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py) · [catalog.py](../../../shared/ai-sale-suite/backend/app/routers/catalog.py)

```mermaid
sequenceDiagram
  participant C as MCP stdio client
  participant S as catalog-stdio process
  participant A as Shared auth
  participant R as Shared catalog API
  C->>S: Initialize over stdin and stdout
  C->>S: list_tools then catalog_lookup(sku_code)
  alt Catalog API is configured
    S->>A: POST /api/auth/login as scoped service
    A-->>S: Bearer token
    S->>R: GET /api/catalog/skus/{sku}/availability
    R-->>S: Availability, denial or unknown SKU
  else Explicit synthetic process data
    S->>S: Search CATALOG_DATA_JSON
  end
  S-->>C: Read-only result or tool error
```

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
