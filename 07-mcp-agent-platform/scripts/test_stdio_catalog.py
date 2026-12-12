"""验证 MCP Client -> stdio Server -> Tool 的真实进程通信。"""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


async def main() -> None:
    root = Path(__file__).resolve().parents[1]
    server = root / "scripts" / "stdio_catalog_server.py"
    env = dict(os.environ)
    env["CATALOG_DATA_JSON"] = json.dumps([
        {"sku_code": "DEMO-COFFEE-LIGHT", "available": 0},
    ])
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server)],
        cwd=str(root),
        env=env,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = [tool.name for tool in tools.tools]
            assert "catalog_lookup" in names
            result = await session.call_tool(
                "catalog_lookup", {"sku_code": "DEMO-COFFEE-LIGHT"}
            )
            payload = json.loads(result.content[0].text)
            assert payload == {
                "sku_code": "DEMO-COFFEE-LIGHT",
                "available": 0,
                "source": "mcp-stdio-catalog",
            }
            print(json.dumps({
                "transport": "stdio",
                "tools": names,
                "tool": "catalog_lookup",
                "arguments": {"sku_code": "DEMO-COFFEE-LIGHT"},
                "result": payload,
            }, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())

