from __future__ import annotations

import os
import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters, stdio_client
from opencad_mcp.public_contract import PUBLIC_TOOL_NAMES


def test_real_stdio_process_discovery_repeated_requests_and_clean_shutdown() -> None:
    repository = Path(__file__).resolve().parents[1]
    executable = Path(sys.executable).with_name("opencad-mcp.exe")
    assert executable.is_file()
    clean_environment = {
        key: value for key, value in os.environ.items() if not key.startswith("OPENCAD_BRIDGE_")
    }

    async def scenario() -> None:
        parameters = StdioServerParameters(
            command=str(executable),
            args=[],
            cwd=str(repository),
            env=clean_environment,
        )
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                discovery = await session.list_tools()
                assert tuple(sorted(tool.name for tool in discovery.tools)) == PUBLIC_TOOL_NAMES
                for _index in range(3):
                    result = await session.call_tool("cadforge_health", {"detail": "basic"})
                    assert result.isError is False
                    assert result.structuredContent is not None
                    assert result.structuredContent["data"]["overall"] == "unavailable"

    anyio.run(scenario)
