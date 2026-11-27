"""Serve the local checker via Model Context Protocol over stdio."""

from . import check_notice


def main():
    try:
        from mcp.server.fastmcp import FastMCP
    except ModuleNotFoundError as error:
        if error.name != "mcp":
            raise
        raise SystemExit("Install the optional MCP dependency with pip install '.[mcp]'.") from error
    server = FastMCP("noticecheck")

    @server.tool(name="check_notice")
    def check_notice_tool(text: str) -> dict[str, list[dict[str, object]] | int]:
        """Extract a local, quote-verified checklist from the notice text."""
        return check_notice(text)

    server.run(transport="stdio")


if __name__ == "__main__":
    main()
