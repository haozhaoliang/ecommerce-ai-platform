# Enterprise MCP Tool and Model Gateway

[中文](README_CN.md) · [Architecture](ARCHITECTURE.md) · [Résumé](RESUME.md) · [Interview guide](INTERVIEW.md) · [Module source guide](../../../07-mcp-agent-platform/README_CN.md)

Applications need a consistent, project-scoped gateway to discover and call model, retrieval, memory and prompt tools.

## Roles and stack

app developers, platform operators and service identities. FastAPI, FastMCP, streamable HTTP, stdio, Chroma, SQLite.

This project is part of the monorepo. The deployment guide documents shared services, permissions and data prerequisites. [Setup and ports](../../deployment/LOCAL_DEVELOPMENT.md) · [Evidence](../../public/VERIFICATION.md) · [Source manifest](../../SOURCE_MANIFEST.md)

## Shortest demo

Start the HTTP gateway and four MCP services. Compare public health with authenticated project usage and inspect the separate catalog stdio tool.

![Enterprise MCP Tool and Model Gateway running example](../../screenshots/07-mcp-health.png)

## Architecture and workflow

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
