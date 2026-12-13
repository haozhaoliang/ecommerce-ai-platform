# 企业 MCP 工具与模型服务网关

<!-- portfolio:project -->
[查看交互式项目页](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/07-mcp-tool-gateway/)

![传输与服务拓扑](../../portfolio/artwork/07-overview-zh.svg)

HTTP 与商品目录 stdio 是独立调用路径。配额在进程内按项目和日期计量。

[运行健康检查 · 四个 MCP 服务](../../screenshots/07-mcp-health.png)

### 业务场景与设计

- **目标用户** · Agent 平台工程师、工具提供方和集成开发者
- **业务痛点** · 调用方需要发现异构工具，租户信息不能由下游请求任意覆盖，目录工具还需要独立 stdio 接入。
- **解决方案与选型** · HTTP Gateway 统一身份与进程内额度，FastMCP 对接四类服务；商品目录走独立只读 stdio。

**如何复现此流程** · 先查看公开健康状态。独立配置下再进行授权工具发现或记忆读取，区分健康和工具结果。

**个人工程贡献** · 集成 MCP 会话生命周期兼容、共享目录适配和隔离连通性验收。

**已有工程验证** · 健康检查、项目鉴权、离线工具发现和记忆读取是不同证据。外部工具全量能力未验收。

**已知限制** · 截图展示健康状态。工具发现和记忆读取有独立的离线验证。

#### 技术栈各负责什么

| 技术 | 在 07 中的职责 |
| --- | --- |
| [FastAPI / Gateway :8007](../../../docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | 对外提供工具发现、调用和公开健康检查；受保护请求先经过鉴权。 |
| [X-API-Key / QuotaTracker](../../../docs/projects/07-mcp-tool-gateway/diagrams/auth-and-quota.mmd) | 映射项目身份。按进程、项目、日期统计；有效 Chat 用量返回后计数。 |
| [FastMCP / Streamable HTTP](../../../docs/projects/07-mcp-tool-gateway/diagrams/http-tool-sequence.mmd) | 由 MCPClientManager 建立单次会话，调用配置的本地 MCP 下游。 |
| [LLM Gateway / Prompt Hub](../../../docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | 9001 对接分开配置的 Chat 与 Embedding；9004 读 JSON Prompt 模板。 |
| [Chroma / SQLite](../../../docs/projects/07-mcp-tool-gateway/diagrams/service-data-paths.mmd) | 9002 RAG 用项目 Chroma 集合，9003 Memory 用项目与会话键存 SQLite。 |
| [FastMCP / stdio](../../../docs/projects/07-mcp-tool-gateway/diagrams/stdio-catalog.mmd) | 独立只读商品目录工具通过子进程运行；可配置共享目录后端。 |

![HTTP Gateway 与四个 MCP 服务](../../portfolio/artwork/07-topology-zh.svg)

![项目鉴权、隔离与配额](../../portfolio/artwork/07-authorization-zh.svg)
<!-- /portfolio -->

[English](README.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../07-mcp-agent-platform/README_CN.md)

不同工具服务需要统一发现和调用，项目身份、配额和错误状态要与模型效果分开。

## 最短操作路径

启动独立网关与四个工具服务，先看公开 health，再用独立项目 Key 查询受保护接口；可单独展示目录 stdio。

![企业 MCP 工具与模型服务网关 running example](../../screenshots/07-mcp-health.png)

## 技术架构与执行机制

<details>
<summary>展开原始技术图与 Mermaid 源文件</summary>

展示图用蓝色表示编排与决策，绿色表示知识，琥珀色表示人工审核，紫色表示工具，灰蓝色表示基础设施，红色表示异常。执行顺序以有向连线和文字标注为准。 窄屏可打开每张图的 SVG 或展开原生 Mermaid，以查看完整标签。

### 网关与四个 MCP 服务

两个示例客户端使用 HTTP 网关，管理页读取健康检查。01 有自己的 MCP 工具桥。只读商品 stdio 工具是独立接入，未注册进 HTTP 网关的四个下游。

[Mermaid](diagrams/service-topology.mmd) · [SVG](diagrams/service-topology.svg) · [main.py](../../../07-mcp-agent-platform/gateway/main.py) · [config.yaml](../../../07-mcp-agent-platform/gateway/config.yaml) · [mcp_client_manager.py](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [stdio_catalog_server.py](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py) · [mcp_bridge.py](../../../01-ai-customer-service/customer-service/app/enterprise/mcp_bridge.py)

![网关与四个 MCP 服务](diagrams/service-topology.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

### HTTP 工具发现与调用时序

HTTP 每次操作使用短生命周期的 Streamable 会话。Prompt 获取与列表也经同一管理器调用 MCP Prompt 方法。下游调用异常返回 502，健康检查按服务显示 degraded。

[Mermaid](diagrams/http-tool-sequence.mmd) · [SVG](diagrams/http-tool-sequence.svg) · [mcp_client_manager.py](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [router.py L44](../../../07-mcp-agent-platform/gateway/router.py#L44) · [router.py L99](../../../07-mcp-agent-platform/gateway/router.py#L99) · [router.py L144](../../../07-mcp-agent-platform/gateway/router.py#L144)

![HTTP 工具发现与调用时序](diagrams/http-tool-sequence.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

### 项目命名空间与配额边界

两个有状态服务用已认证项目作为命名空间。网关在受保护请求前检查配额，只有返回 Chat 使用量后才累加，按进程、项目和日期计数。它不是分布式硬预算或预留配额，健康检查和 API 文档走豁免路径。

[Mermaid](diagrams/auth-and-quota.mmd) · [SVG](diagrams/auth-and-quota.svg) · [auth.py](../../../07-mcp-agent-platform/gateway/auth.py) · [quota.py](../../../07-mcp-agent-platform/gateway/quota.py) · [router.py L46](../../../07-mcp-agent-platform/gateway/router.py#L46) · [test_mcp_project_scope.py](../../../tests/test_mcp_project_scope.py)

![项目命名空间与配额边界](diagrams/auth-and-quota.svg)

<details>
<summary>查看原生 Mermaid</summary>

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

</details>

</details>

## 角色与技术栈

应用开发者、网关维护者及服务账号. FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite.

此展示页属于同一平台。共享服务、权限和数据先决条件见部署说明。 [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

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
