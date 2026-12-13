# Enterprise MCP Tool and Model Gateway

<!-- portfolio:project -->
[Open the interactive project page](https://haozhaoliang.github.io/ecommerce-ai-platform/en/07-mcp-tool-gateway/)

![transport and services](../../portfolio/artwork/07-overview-en.svg)

HTTP and the catalog stdio adapter have separate call paths. The quota tracker counts in-process by project and day.

[Runtime health capture · four MCP services](../../screenshots/07-mcp-health.png)

### Use case and design

- **Target users** · Agent platform engineers, tool owners and integration developers
- **Business problem** · Clients need to discover heterogeneous tools, retain authenticated scope and support an independent catalog stdio transport.
- **Engineering approach** · The HTTP gateway binds identity and in-process quota. FastMCP connects four services, while catalog lookup uses independent read-only stdio.

**How to reproduce this workflow** · Inspect public health, then use an authorized independent setup for tool discovery or memory reads. Treat these as separate checks.

**Engineering contribution** · Integrated MCP session compatibility, the shared catalog adapter and isolated connectivity verification.

**Recorded engineering results** · Health, project authorization, offline tool discovery and memory reads have separate evidence. Complete external tool coverage remains unverified.

**Known limits** · The capture shows health. Tool discovery and memory have separate offline verification.

#### What each technology does

| Technology | Role in project 07 |
| --- | --- |
| [FastAPI / Gateway :8007](../../../docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | Expose discovery, calls and public health. Authenticate protected requests first. |
| [X-API-Key / QuotaTracker](../../../docs/projects/07-mcp-tool-gateway/diagrams/auth-and-quota.mmd) | Bind project identity and track daily process-local usage when Chat reports it. |
| [FastMCP / Streamable HTTP](../../../docs/projects/07-mcp-tool-gateway/diagrams/http-tool-sequence.mmd) | Open per-operation sessions to configured downstream MCP servers. |
| [LLM Gateway / Prompt Hub](../../../docs/projects/07-mcp-tool-gateway/diagrams/service-topology.mmd) | 9001 uses separately configured Chat and Embedding. 9004 reads JSON prompt templates. |
| [Chroma / SQLite](../../../docs/projects/07-mcp-tool-gateway/diagrams/service-data-paths.mmd) | 9002 uses per-project Chroma collections. 9003 keys SQLite memory by project and session. |
| [FastMCP / stdio](../../../docs/projects/07-mcp-tool-gateway/diagrams/stdio-catalog.mmd) | The independent read-only catalog adapter runs as a subprocess and can use the shared catalog API. |

![HTTP gateway and four MCP services](../../portfolio/artwork/07-topology-en.svg)

![Project identity, isolation and quota](../../portfolio/artwork/07-authorization-en.svg)
<!-- /portfolio -->

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../07-mcp-agent-platform/README_CN.md)

Applications need a consistent, project-scoped gateway to discover and call model, retrieval, memory and prompt tools.

## Shortest demo

Start the HTTP gateway and four MCP services. Compare public health with authenticated project usage and inspect the separate catalog stdio tool.

![Enterprise MCP Tool and Model Gateway running example](../../screenshots/07-mcp-health.png)

## Technical architecture and execution

<details>
<summary>Open the original figures and Mermaid source</summary>

Palette and legend: the SVG uses blue for decisions, green for knowledge, amber for human review, violet for tools, slate for infrastructure and red for exceptions. Follow labeled arrows for execution order. On a narrow screen, open the SVG for full-size labels or expand native Mermaid.

### Gateway and four MCP services

The HTTP Gateway is used by the two example clients and the management page reads health. The 01 application has a separate MCP bridge. The read-only catalog stdio server is another independent path; it is not registered among the HTTP gateway’s four services.

[Mermaid](diagrams/service-topology.mmd) · [SVG](diagrams/service-topology.svg) · [main.py](../../../07-mcp-agent-platform/gateway/main.py) · [config.yaml](../../../07-mcp-agent-platform/gateway/config.yaml) · [mcp_client_manager.py](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [stdio_catalog_server.py](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py) · [mcp_bridge.py](../../../01-ai-customer-service/customer-service/app/enterprise/mcp_bridge.py)

![Gateway and four MCP services](diagrams/service-topology.svg)

<details>
<summary>View native Mermaid</summary>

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

### HTTP tool discovery and call lifecycle

HTTP uses a short-lived streamable session per operation. Prompt get/list use the same manager with MCP prompt methods. Downstream transport errors surface as 502; health reports degraded if a service fails.

[Mermaid](diagrams/http-tool-sequence.mmd) · [SVG](diagrams/http-tool-sequence.svg) · [mcp_client_manager.py](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [router.py L44](../../../07-mcp-agent-platform/gateway/router.py#L44) · [router.py L99](../../../07-mcp-agent-platform/gateway/router.py#L99) · [router.py L144](../../../07-mcp-agent-platform/gateway/router.py#L144)

![HTTP tool discovery and call lifecycle](diagrams/http-tool-sequence.svg)

<details>
<summary>View native Mermaid</summary>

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

### Project namespace and quota boundary

Both named stateful services receive the authenticated project namespace. Quota is checked before protected routing and updated from returned chat usage only, per project and date in this process. It is not a distributed or pre-reserved budget; HTTP health and docs are exempt.

[Mermaid](diagrams/auth-and-quota.mmd) · [SVG](diagrams/auth-and-quota.svg) · [auth.py](../../../07-mcp-agent-platform/gateway/auth.py) · [quota.py](../../../07-mcp-agent-platform/gateway/quota.py) · [router.py L46](../../../07-mcp-agent-platform/gateway/router.py#L46) · [test_mcp_project_scope.py](../../../tests/test_mcp_project_scope.py)

![Project namespace and quota boundary](diagrams/auth-and-quota.svg)

<details>
<summary>View native Mermaid</summary>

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

## Roles and stack

app developers, platform operators and service identities. FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Code and contracts

[`auth.py`](../../../07-mcp-agent-platform/gateway/auth.py) · [`quota.py`](../../../07-mcp-agent-platform/gateway/quota.py) · [`router.py`](../../../07-mcp-agent-platform/gateway/router.py) · [`mcp_client_manager.py`](../../../07-mcp-agent-platform/gateway/mcp_client_manager.py) · [`stdio_catalog_server.py`](../../../07-mcp-agent-platform/scripts/stdio_catalog_server.py)

8007 HTTP gateway; 9001–9004 MCP; optional shared catalog for the separate stdio server.

## Engineering trade-offs

- HTTP request with key
- Authenticate and route project
- List tools or dispatch validated calls
- LLM, RAG, memory or prompt service

- Authenticate and route project.
- LLM, RAG, memory or prompt service.

## Evidence and contributions

Earlier runs verified service health, scoped authorization and a catalog stdio call. Six new isolated gateway tests cover authenticated retrieval and memory scope. This is separate from live-model quality.

Reused the recorded MCP baseline. Platform work includes lifecycle compatibility and a shared catalog adapter.

See the architecture dossier for failure boundaries, alternatives and supporting code.
