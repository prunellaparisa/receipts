import asyncio
import os

os.environ["RECEIPTS_USER_ID"] = "user-ana"

from mcp import Client

from mcp_server import server


async def main():
    async with Client(server) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
        print(tools)
        print(await c.call_tool("search_docs", {"query": "how do refunds work"}))

        for blank in ("", "   "):
            empty = await c.call_tool("search_docs", {"query": blank})
            assert empty.is_error and "Query is empty" in empty.content[0].text, "blank query ran a search"

        refund = tools["get_refund_status"]
        assert set(refund.input_schema["properties"]) == {"order_id"}, "the model must not be able to pick the user"
        assert refund.annotations.read_only_hint

        mine = await c.call_tool("get_refund_status", {"order_id": "ord-1001"})
        print(mine)
        assert not mine.is_error
        assert mine.structured_content == {"order_id": "ord-1001", "refund_status": "approved",
                                           "amount": "A$7.99", "expected_by": "2027-01-08"}

        # ord-2001 is real but belongs to user-ben: it must look exactly like an id that doesn't exist.
        theirs = await c.call_tool("get_refund_status", {"order_id": "ord-2001"})
        made_up = await c.call_tool("get_refund_status", {"order_id": "nope-123"})
        print(theirs)
        assert theirs.is_error and theirs == made_up
        assert "No order found with that id." in theirs.content[0].text
    print("ok")


asyncio.run(main())
