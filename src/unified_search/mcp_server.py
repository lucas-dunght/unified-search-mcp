"""FastMCP stdio server exposing web_search, web_extract, and pool_status."""

from __future__ import annotations

from typing import Optional

from fastmcp import FastMCP

from unified_search.core import (
    execute_web_extract,
    execute_web_search,
    get_pool_status,
)

mcp = FastMCP("Unified Search Pool")


@mcp.tool()
async def web_search(
    query: str,
    num_results: int = 5,
    provider: Optional[str] = "auto",
    mode: Optional[str] = "auto",
) -> str:
    """Smart multi-signal web search across Tavily, Exa, and Linkup with round-robin key pooling.

    Args:
        query: Search query or question.
        num_results: Desired number of results (default 5, max 15).
        provider: Explicit provider ('auto', 'tavily', 'exa', 'linkup'). Default 'auto'.
        mode: Search mode ('auto', 'news', 'legal', 'academic', 'code', 'company', 'deep', 'hybrid'). Default 'auto'.
    """
    return await execute_web_search(
        query=query,
        num_results=num_results,
        provider=provider,
        mode=mode,
    )


@mcp.tool()
async def web_extract(url: str) -> str:
    """Extract full page text from a URL via Tavily Extract with Exa Contents fallback.

    Args:
        url: Target web page URL.
    """
    return await execute_web_extract(url=url)


@mcp.tool()
def pool_status() -> str:
    """Inspect API key pool health, round-robin cursors, usage counts, and cooldown timers."""
    return get_pool_status()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
