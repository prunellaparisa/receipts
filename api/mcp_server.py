import fcntl
import json
import os
import sys
from datetime import datetime, timezone
from uuid import uuid4

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from embed import ROOT
from search import search

ORDERS = {o["order_id"]: o for o in json.loads((ROOT / "data" / "orders.json").read_text(encoding="utf-8"))}
TICKETS = ROOT / "tickets.json"  # {user_id: {idempotency_key: ticket}}

server = MCPServer("receipts")


@server.tool(annotations=ToolAnnotations(read_only_hint=True))
def search_docs(query: str, k: int = 4) -> list[dict]:
    """Search Yap's public help-center docs (accounts, posting, privacy, Yap Plus billing and refunds,
    Yap Eats orders, creators, safety) and return the best-matching passages.

    Use this before answering any question about how the product or its policies work, and answer
    only from what it returns. Each result has a title, url, the passage text, and a relevance score
    (higher is better; only compare scores within one call). Cite the url of any passage you rely on.

    Args:
        query: The user's question or keywords, in plain language, e.g. "how do refunds work".
        k: How many passages to return, 1 to 10. Defaults to 4; ask for more only if the first ones miss.
    """
    # A blank query matches no words, so dense search would return its nearest chunks, all irrelevant.
    if not query.strip():
        raise ToolError("Query is empty. Pass the user's question or keywords.")
    # The model picks k, so treat it like any untrusted request field.
    k = max(1, min(k, 10))
    # Access is fixed here, never a tool argument, so the model can't ask for staff docs.
    return search(query, k=k, access="public")


@server.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_refund_status(order_id: str) -> dict[str, str | None]:
    """Look up the refund status of one of the signed-in user's own orders (Yap Plus or Yap Eats).

    Use this when the user asks about a refund on a specific order. For how refunds work in general,
    use search_docs. If you don't have the order id, ask the user for it; don't guess.

    Returns the order_id, the amount, the refund_status (none, requested, approved or paid), and
    expected_by: the date the refund should arrive by, or null if there isn't one yet.

    Args:
        order_id: The order's id, exactly as the user gave it, e.g. "ord-1234".
    """
    # The app that starts this server sets the user, so the model can't ask for someone else's orders.
    # A hosted HTTP version would take it from the user's OAuth token instead.
    user_id = os.environ["RECEIPTS_USER_ID"]
    order = ORDERS.get(order_id)
    # Same reply for "not yours" and "doesn't exist", so nobody can probe which ids are real.
    if order is None or order["user_id"] != user_id:
        raise ToolError("No order found with that id.")
    return {key: order[key] for key in ("order_id", "refund_status", "amount", "expected_by")}


def create_ticket(subject: str, details: str, idempotency_key: str) -> dict[str, str]:
    """Open a support ticket for the signed-in user, for a problem the help docs can't solve.

    Use this only when the user wants to contact support or agrees to a ticket. Try search_docs first
    for questions about how things work. Returns the ticket_id, status, subject and created_at.

    Args:
        subject: A one-line summary of the problem, at most 120 characters.
        details: What happened and what the user needs, at most 2,000 characters.
        idempotency_key: A new unique id, such as a UUID, for each new ticket. If a call fails or times
            out, retry with the same key: you get the same ticket back instead of a duplicate.
    """
    user_id = os.environ["RECEIPTS_USER_ID"]
    # The model writes these, so check them like a request body.
    subject, details = subject.strip(), details.strip()
    if not subject or len(subject) > 120:
        raise ToolError("subject must be 1 to 120 characters and not blank.")
    if not details or len(details) > 2000:
        raise ToolError("details must be 1 to 2,000 characters and not blank.")
    # Otherwise every ticket sent with a blank key would count as a retry of the first one.
    if not idempotency_key.strip():
        raise ToolError("idempotency_key must not be blank.")

    # Lock from read to write: calls run in threads, and each user's server process shares this file.
    # ponytail: rewrites the whole file, and a crash mid-write could corrupt it; use SQLite if tickets matter.
    with TICKETS.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)  # released when the file closes; macOS and Linux only
        f.seek(0)
        tickets = json.loads(f.read() or "{}")
        mine = tickets.setdefault(user_id, {})
        if idempotency_key not in mine:
            mine[idempotency_key] = {
                "ticket_id": f"tkt-{uuid4().hex[:12]}", "status": "open", "subject": subject, "details": details,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            f.seek(0)
            f.truncate()
            json.dump(tickets, f, indent=2)
        ticket = mine[idempotency_key]
    return {key: ticket[key] for key in ("ticket_id", "status", "subject", "created_at")}


# With the flag off the tool isn't registered, so the model never sees it.
if os.environ.get("RECEIPTS_ENABLE_CREATE_TICKET") == "1":
    server.tool(annotations=ToolAnnotations(
        read_only_hint=False, idempotent_hint=True, destructive_hint=False))(create_ticket)


if __name__ == "__main__":
    # Fail at startup with a clear reason, not on every call with a generic error.
    if not os.environ.get("RECEIPTS_USER_ID", "").strip():
        sys.exit("RECEIPTS_USER_ID isn't set. Set it in the env of your MCP client's config for this server.")
    server.run()
