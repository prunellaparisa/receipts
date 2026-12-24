import asyncio
import importlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["RECEIPTS_USER_ID"] = "user-ana"
os.environ["RECEIPTS_ENABLE_CREATE_TICKET"] = "1"

from mcp import Client

import mcp_server
from mcp_server import server


async def check_tickets(c, tool):
    assert set(tool.input_schema["properties"]) == {"subject", "details", "idempotency_key"}
    hints = tool.annotations
    assert (hints.read_only_hint, hints.idempotent_hint, hints.destructive_hint) == (False, True, False)

    async def create(key, subject="Refund missing", details="It never arrived."):
        return await c.call_tool("create_ticket", {"subject": subject, "details": details, "idempotency_key": key})

    def saved(user):
        return json.loads(mcp_server.TICKETS.read_text(encoding="utf-8"))[user]

    first = await create("key-1")
    print(first)
    assert not first.is_error
    ticket = first.structured_content
    assert ticket.keys() == {"ticket_id", "status", "subject", "created_at"}
    assert ticket["status"] == "open" and ticket["subject"] == "Refund missing"

    assert (await create("key-1")).structured_content == ticket, "a retry must return the same ticket"
    assert len(saved("user-ana")) == 1

    assert (await create("key-2")).structured_content["ticket_id"] != ticket["ticket_id"]
    assert len(saved("user-ana")) == 2

    # Ben reuses Ana's key: he must get his own ticket, and hers must stay as it was.
    os.environ["RECEIPTS_USER_ID"] = "user-ben"
    bens = (await create("key-1", subject="Ben's problem")).structured_content
    os.environ["RECEIPTS_USER_ID"] = "user-ana"
    assert bens["ticket_id"] != ticket["ticket_id"] and bens["subject"] == "Ben's problem"
    assert len(saved("user-ben")) == 1 and len(saved("user-ana")) == 2

    # Overlapping calls: the same key still makes one ticket, and different keys don't overwrite each other.
    same = await asyncio.gather(*(create("key-3") for _ in range(10)))
    assert len({r.structured_content["ticket_id"] for r in same}) == 1
    await asyncio.gather(*(create(f"many-{i}") for i in range(10)))
    assert len(saved("user-ana")) == 13

    for bad in ({"subject": "  "}, {"details": ""}, {"subject": "x" * 121}, {"details": "x" * 2001}, {"key": " "}):
        result = await create(**{"key": "bad", **bad})
        assert result.is_error and "must" in result.content[0].text, bad
    assert not (await create("limits", subject="x" * 120, details="x" * 2000)).is_error
    assert len(saved("user-ana")) == 14, "bad input must not be saved"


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

        # A temporary file, so the checks never touch real tickets.
        with tempfile.TemporaryDirectory() as folder:
            mcp_server.TICKETS = Path(folder) / "tickets.json"
            await check_tickets(c, tools["create_ticket"])

    # The flag is read when the server module loads, so reload it with the flag off.
    del os.environ["RECEIPTS_ENABLE_CREATE_TICKET"]
    async with Client(importlib.reload(mcp_server).server) as c:
        assert {t.name for t in (await c.list_tools()).tools} == {"search_docs", "get_refund_status"}

    # Started without a user, the server must exit with a clear message instead of failing on every call.
    for user in ({}, {"RECEIPTS_USER_ID": " "}):
        env = {k: v for k, v in os.environ.items() if k != "RECEIPTS_USER_ID"} | user
        run = subprocess.run([sys.executable, mcp_server.__file__], env=env, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=60)
        assert run.returncode == 1 and "RECEIPTS_USER_ID" in run.stderr, run
        assert run.stdout == "", "stdout is only for MCP messages"
    print("ok")


asyncio.run(main())
