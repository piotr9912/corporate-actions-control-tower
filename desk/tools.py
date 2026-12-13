"""Public, read-only MCP interface to the fictional control library."""

import json
from pathlib import Path

from mcp.server.fastmcp import FastMCP

BOOK = json.loads(Path(__file__).with_name("book.json").read_text(encoding="utf-8"))
server = FastMCP("Beacon controls")


@server.tool()
def lookup_controls(codes: list[str]) -> dict:
    """Get control reference, required action and extra check by code."""
    return {c: BOOK[c] for c in sorted(set(codes)) if c in BOOK}


if __name__ == "__main__":
    server.run(transport="stdio")
