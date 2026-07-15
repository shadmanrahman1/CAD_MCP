"""MCP server entrypoint for OpenCAD Forge."""

from typing import Any

from mcp.server.fastmcp import FastMCP

from opencad_mcp.health import build_health_check
from opencad_mcp.tools.connection import get_connection_status_tool

mcp = FastMCP("OpenCAD Forge")


def health_check_tool() -> dict[str, Any]:
    """Return MCP server health without touching FreeCAD."""
    return build_health_check().model_dump(mode="json")


@mcp.tool(name="health_check", description="Check OpenCAD Forge MCP server readiness.")
def health_check() -> dict[str, Any]:
    return health_check_tool()


@mcp.tool(name="get_connection_status", description="Check the local FreeCAD bridge status.")
def get_connection_status() -> dict[str, Any]:
    return get_connection_status_tool()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
