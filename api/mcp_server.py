import json
import os

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from embed import ROOT
from search import search

ORDERS = {o["order_id"]: o for o in json.loads((ROOT / "data" / "orders.json").read_text(encoding="utf-8"))}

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


if __name__ == "__main__":
    server.run()
