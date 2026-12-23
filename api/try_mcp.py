import asyncio

from mcp import Client

from mcp_server import server


async def main():
    async with Client(server) as c:
        print(await c.list_tools())
        print(await c.call_tool("search_docs", {"query": "how do refunds work"}))


asyncio.run(main())
