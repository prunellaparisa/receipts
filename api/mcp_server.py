from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from search import search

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
    # The model picks k, so treat it like any untrusted request field.
    k = max(1, min(k, 10))
    # Access is fixed here, never a tool argument, so the model can't ask for staff docs.
    return search(query, k=k, access="public")


if __name__ == "__main__":
    server.run()
