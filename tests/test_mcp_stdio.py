"""End to end: start the real server and talk to it over the MCP protocol."""
import asyncio
import os
import sys

from conftest import ROOT
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio_round_trip(tmp_path):
    env = {**os.environ, "PMS_DB_PATH": str(tmp_path / "e2e.db"), "MCP_TRANSPORT": "stdio"}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], env=env)

    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                assert {"save_memory", "search_memory", "purge_memory"} <= names
                saved = await session.call_tool("save_memory", {"title": "t", "content": "hello"})
                assert not saved.isError
                found = await session.call_tool("search_memory", {"query": "hello"})
                assert '"count": 1' in found.content[0].text

    asyncio.run(asyncio.wait_for(run(), 30))
