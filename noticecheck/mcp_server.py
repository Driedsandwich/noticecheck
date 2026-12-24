"""Serve the local checker via Model Context Protocol over stdio."""

from . import check_notice


def main():
    try:
        from mcp.server.fastmcp import FastMCP
    except ModuleNotFoundError as error:
        if error.name != "mcp":
            raise
        raise SystemExit("Install the optional MCP dependency with pip install '.[mcp]'.") from error

    class StrictArguments(FastMCP):
        """Reject misspelled argument names. The SDK would drop them and use the defaults."""

        async def call_tool(self, name, arguments, *args, **kwargs):
            for tool in await self.list_tools():
                if tool.name == name:
                    allowed = list(tool.inputSchema.get("properties", {}))
                    unknown = [key for key in arguments or {} if key not in allowed]
                    if unknown:
                        raise ValueError(f"Unknown argument: {', '.join(unknown)}. "
                                        f"{name} accepts: {', '.join(allowed) or '(no arguments)'}.")
            return await super().call_tool(name, arguments, *args, **kwargs)

    server = StrictArguments("noticecheck")

    @server.tool(name="check_notice")
    def check_notice_tool(text: str) -> dict[str, list[dict[str, object]] | int]:
        """Extract a local, quote-verified checklist from the notice text."""
        return check_notice(text)

    server.run(transport="stdio")


if __name__ == "__main__":
    main()
