"""MCP server entrypoint for OpenCAD Forge."""

from typing import Any

from mcp.server.fastmcp import FastMCP

from opencad_mcp.health import build_health_check

mcp = FastMCP("OpenCAD Forge")


def health_check_tool() -> dict[str, Any]:
    """Return MCP server health without touching FreeCAD."""
    return build_health_check().model_dump(mode="json")


@mcp.tool(name="health_check", description="Check OpenCAD Forge MCP server readiness.")
def health_check() -> dict[str, Any]:
    return health_check_tool()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
