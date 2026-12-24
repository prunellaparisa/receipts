import asyncio
import importlib
import json
import os
import subprocess
import sys

import pytest
from mcp import Client

import mcp_server
import search


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def fresh_server(monkeypatch, tmp_path):
    monkeypatch.setenv("RECEIPTS_USER_ID", "user-ana")
    monkeypatch.setenv("RECEIPTS_ENABLE_CREATE_TICKET", "1")
    # The flag is read when the module loads, so reload it to pick up this test's env.
    importlib.reload(mcp_server)
    # A temporary file, so the tests never touch real tickets.
    monkeypatch.setattr(mcp_server, "TICKETS", tmp_path / "tickets.json")


@pytest.fixture
async def client(fresh_server):
    async with Client(mcp_server.server) as c:
        yield c


async def get_tools(client):
    return {t.name: t for t in (await client.list_tools()).tools}


async def create(client, key="key-1", subject="Refund missing", details="It never arrived."):
    return await client.call_tool(
        "create_ticket", {"subject": subject, "details": details, "idempotency_key": key})


def saved(user):
    return json.loads(mcp_server.TICKETS.read_text(encoding="utf-8"))[user]


# What the model sees

@pytest.mark.anyio
async def test_no_access_argument(client):
    """The model must not be able to pick the user or the access level."""
    arguments = {name: set(t.input_schema["properties"]) for name, t in (await get_tools(client)).items()}
    assert arguments == {
        "search_docs": {"query", "k"},
        "get_refund_status": {"order_id"},
        "create_ticket": {"subject", "details", "idempotency_key"},
    }


@pytest.mark.anyio
async def test_only_create_ticket_is_marked_as_a_write(client):
    tools = await get_tools(client)
    assert tools["search_docs"].annotations.read_only_hint
    assert tools["get_refund_status"].annotations.read_only_hint
    hints = tools["create_ticket"].annotations
    assert (hints.read_only_hint, hints.idempotent_hint, hints.destructive_hint) == (False, True, False)


@pytest.mark.anyio
async def test_instructions_name_every_tool(client):
    for name in await get_tools(client):
        assert name in client.instructions


@pytest.mark.anyio
async def test_flag_off_hides_tool(monkeypatch):
    monkeypatch.delenv("RECEIPTS_ENABLE_CREATE_TICKET")
    importlib.reload(mcp_server)
    async with Client(mcp_server.server) as c:
        assert set(await get_tools(c)) == {"search_docs", "get_refund_status"}
        # Naming a tool that isn't there would send the model looking for it.
        assert "search_docs" in c.instructions
        assert "create_ticket" not in c.instructions


# search_docs

@pytest.mark.anyio
async def test_search_returns_only_public_docs(client):
    # With staff access, the best match for this query is a staff-only runbook.
    result = await client.call_tool("search_docs", {"query": "goodwill credits refund exceptions"})
    assert not result.is_error
    passages = result.structured_content["result"]
    assert len(passages) == 4
    public_ids = {c["chunk_id"] for c in search.CHUNKS if c["access"] == "public"}
    assert all(p["chunk_id"] in public_ids for p in passages)


@pytest.mark.anyio
@pytest.mark.parametrize("query", ["", "   "])
async def test_blank_query_rejected(client, query):
    result = await client.call_tool("search_docs", {"query": query})
    assert result.is_error and "Query is empty" in result.content[0].text


# get_refund_status

@pytest.mark.anyio
async def test_own_order_returns_only_needed_fields(client):
    result = await client.call_tool("get_refund_status", {"order_id": "ord-1001"})
    assert not result.is_error
    assert result.structured_content == {
        "order_id": "ord-1001", "refund_status": "approved", "amount": "A$7.99", "expected_by": "2027-01-08"}


@pytest.mark.anyio
async def test_other_users_order_looks_missing(client):
    # ord-2001 is real but belongs to user-ben.
    theirs = await client.call_tool("get_refund_status", {"order_id": "ord-2001"})
    made_up = await client.call_tool("get_refund_status", {"order_id": "nope-123"})
    assert theirs.is_error and "No order found with that id." in theirs.content[0].text
    assert theirs == made_up


# create_ticket

@pytest.mark.anyio
async def test_create_ticket_opens_and_saves_ticket(client):
    result = await create(client)
    assert not result.is_error
    ticket = result.structured_content
    assert ticket.keys() == {"ticket_id", "status", "subject", "created_at"}
    assert ticket["status"] == "open" and ticket["subject"] == "Refund missing"
    assert saved("user-ana")["key-1"] == ticket | {"details": "It never arrived."}


@pytest.mark.anyio
async def test_retry_returns_same_ticket(client):
    first, retry = await create(client), await create(client)
    assert not first.is_error
    assert retry.structured_content == first.structured_content
    assert len(saved("user-ana")) == 1


@pytest.mark.anyio
async def test_new_key_opens_new_ticket(client):
    first, second = await create(client, "key-1"), await create(client, "key-2")
    assert first.structured_content["ticket_id"] != second.structured_content["ticket_id"]
    assert len(saved("user-ana")) == 2


@pytest.mark.anyio
async def test_keys_are_per_user(client, monkeypatch):
    anas = (await create(client)).structured_content
    monkeypatch.setenv("RECEIPTS_USER_ID", "user-ben")
    bens = (await create(client, subject="Ben's problem")).structured_content
    assert bens["ticket_id"] != anas["ticket_id"] and bens["subject"] == "Ben's problem"
    assert saved("user-ana")["key-1"]["ticket_id"] == anas["ticket_id"]


@pytest.mark.anyio
async def test_overlapping_retries_make_one_ticket(client):
    results = await asyncio.gather(*(create(client) for _ in range(10)))
    assert not any(r.is_error for r in results)
    assert len({r.structured_content["ticket_id"] for r in results}) == 1


@pytest.mark.anyio
async def test_overlapping_tickets_are_all_saved(client):
    await asyncio.gather(*(create(client, f"key-{i}") for i in range(10)))
    assert len(saved("user-ana")) == 10


@pytest.mark.anyio
@pytest.mark.parametrize("bad", [
    {"subject": "  "}, {"subject": "x" * 121}, {"details": ""}, {"details": "x" * 2001}, {"key": " "},
], ids=["blank-subject", "long-subject", "blank-details", "long-details", "blank-key"])
async def test_bad_ticket_rejected(client, bad):
    result = await create(client, **bad)
    assert result.is_error and "must" in result.content[0].text
    assert not mcp_server.TICKETS.exists(), "bad input must not be saved"


@pytest.mark.anyio
async def test_ticket_at_length_limits_accepted(client):
    assert not (await create(client, subject="x" * 120, details="x" * 2000)).is_error


# Startup

@pytest.mark.parametrize("user", [None, " "], ids=["unset", "blank"])
def test_missing_user_exits(monkeypatch, user):
    if user is None:
        monkeypatch.delenv("RECEIPTS_USER_ID")
    else:
        monkeypatch.setenv("RECEIPTS_USER_ID", user)
    run = subprocess.run([sys.executable, mcp_server.__file__], env=os.environ, stdin=subprocess.DEVNULL,
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 1 and "RECEIPTS_USER_ID" in run.stderr
    assert run.stdout == "", "stdout is only for MCP messages"
