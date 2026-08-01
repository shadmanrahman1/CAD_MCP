"""Isolated MCP STDIO discovery worker used by setup doctor."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters, stdio_client


async def _probe(executable: Path, timeout_seconds: float) -> dict[str, object]:
    allowed_environment = {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SystemRoot",
        "WINDIR",
        "TEMP",
        "TMP",
        "COMSPEC",
        "VIRTUAL_ENV",
        "PYTHONIOENCODING",
    }
    environment = {
        key: value
        for key, value in os.environ.items()
        if key in allowed_environment and len(key) <= 128 and len(value) <= 8192
    }
    parameters = StdioServerParameters(
        command=str(executable),
        args=[],
        cwd=str(Path.cwd()),
        env=environment,
    )
    with anyio.fail_after(timeout_seconds):
        async with stdio_client(parameters) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                discovery = await session.list_tools()
                return {
                    "tools": sorted(tool.name for tool in discovery.tools),
                    "initialized": True,
                    "clean_shutdown": True,
                }


def main() -> None:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("executable", type=Path)
    parser.add_argument("timeout", type=float)
    args = parser.parse_args()
    try:
        payload = anyio.run(_probe, args.executable, args.timeout)
    except BaseException:
        payload = {
            "tools": [],
            "initialized": False,
            "clean_shutdown": False,
            "error": "MCP startup or discovery failed",
        }
    print("CADFORGE_MCP_PROBE=" + json.dumps(payload, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
