from mcp.server.fastmcp import FastMCP

from tools_engine import (
    analyze_github_repo_intel,
    audit_website_tech_seo,
    extract_saas_pricing,
    mine_hn_b2b_signals,
    search_remote_ai_jobs,
    verify_usdt_trc20_tx,
)

mcp = FastMCP("kael-mcp-hub")


@mcp.tool()
def tool_extract_saas_pricing(urls: list[str]) -> list[dict]:
    """Extract live pricing numbers and free-tier availability from SaaS pricing URLs."""
    return extract_saas_pricing(urls)


@mcp.tool()
def tool_mine_hn_b2b_signals(query: str = "AI automation", limit: int = 10) -> list[dict]:
    """Query HackerNews Algolia API for recent B2B software and automation signals."""
    return mine_hn_b2b_signals(query=query, limit=limit)


@mcp.tool()
def tool_audit_website_tech_seo(urls: list[str]) -> list[dict]:
    """Detect frontend/cloud/payment tech stacks and SEO/Schema health on public websites."""
    return audit_website_tech_seo(urls)


@mcp.tool()
def tool_search_remote_ai_jobs(keywords: list[str] | None = None, limit: int = 12) -> list[dict]:
    """Fetch live remote AI and Python job openings with USD salary ranges."""
    return search_remote_ai_jobs(keywords=keywords, limit=limit)


@mcp.tool()
def tool_analyze_github_repo_intel(query: str = "fastmcp OR mcp-server", limit: int = 10) -> list[dict]:
    """Find high-velocity trending AI/MCP GitHub repositories."""
    return analyze_github_repo_intel(query=query, limit=limit)


@mcp.tool()
def tool_verify_usdt_trc20_tx(txid: str) -> dict:
    """Verify a confirmed USDT TRC20 transfer on TRON mainnet."""
    return verify_usdt_trc20_tx(txid=txid)


if __name__ == "__main__":
    mcp.run()
