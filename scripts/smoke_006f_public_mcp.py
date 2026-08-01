"""Run a redacted real-runtime 006F MCP smoke through an actual STDIO process."""

from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
from copy import deepcopy
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

import anyio
from mcp import ClientSession, StdioServerParameters, stdio_client

EXPECTED_TOOLS = [
    "cadforge_active_document",
    "cadforge_capabilities",
    "cadforge_dependencies",
    "cadforge_health",
    "cadforge_list_objects",
]


async def _call_session(
    command: Path,
    calls: list[tuple[str, dict[str, Any]]],
    *,
    token_override: str | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    environment = dict(os.environ)
    if token_override is not None:
        environment["OPENCAD_BRIDGE_TOKEN"] = token_override
    parameters = StdioServerParameters(
        command=str(command),
        args=[],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=environment,
    )
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            discovery = await session.list_tools()
            names = sorted(tool.name for tool in discovery.tools)
            results: list[dict[str, Any]] = []
            for tool_name, arguments in calls:
                outcome = await session.call_tool(tool_name, arguments)
                results.append(
                    {
                        "tool": tool_name,
                        "is_error": outcome.isError,
                        "structured": outcome.structuredContent,
                    }
                )
            return names, results


def _stable_active(result: dict[str, Any]) -> dict[str, Any]:
    stable = deepcopy(result["structured"]["data"])
    stable.pop("snapshot_ref", None)
    return stable


def _stable_listing(result: dict[str, Any]) -> dict[str, Any]:
    stable = deepcopy(result["structured"]["data"])
    stable.pop("revision", None)
    stable.pop("offset", None)
    stable.pop("returned_count", None)
    return stable


def _stable_graph(result: dict[str, Any]) -> dict[str, Any]:
    stable = deepcopy(result["structured"]["data"])
    stable.pop("revision", None)
    return stable


async def _no_active(command: Path) -> dict[str, Any]:
    calls = [
        ("cadforge_health", {"detail": "diagnostic"}),
        ("cadforge_capabilities", {}),
        ("cadforge_active_document", {}),
        ("cadforge_list_objects", {"limit": 2}),
        ("cadforge_dependencies", {"depth": 1, "max_nodes": 100, "max_edges": 100}),
        ("cadforge_active_document", {"command": "document.save"}),
    ]
    names, results = await _call_session(command, calls)
    _wrong_names, wrong_token = await _call_session(
        command,
        [("cadforge_active_document", {})],
        token_override=secrets.token_urlsafe(32),
    )
    error_codes = [item["structured"]["error"]["code"] for item in results[2:5]]
    return {
        "phase": "no-active",
        "tool_names": names,
        "discovery_exact": names == EXPECTED_TOOLS,
        "health": results[0],
        "capabilities": results[1],
        "document_error_codes": error_codes,
        "mutation_smuggling": results[5],
        "authentication_failure": wrong_token[0],
        "checks": {
            "no_active_document_typed": error_codes
            == ["NO_ACTIVE_DOCUMENT", "NO_ACTIVE_DOCUMENT", "NO_ACTIVE_DOCUMENT"],
            "mutation_rejected": results[5]["structured"]["error"]["code"] == "INVALID_REQUEST",
            "authentication_failure_safe": wrong_token[0]["structured"]["error"]["code"]
            == "BRIDGE_AUTHENTICATION_FAILED",
        },
    }


async def _active(command: Path) -> dict[str, Any]:
    initial_calls = [
        ("cadforge_health", {"detail": "diagnostic"}),
        ("cadforge_capabilities", {}),
        ("cadforge_active_document", {}),
        ("cadforge_list_objects", {"limit": 2}),
        ("cadforge_dependencies", {"depth": 1, "max_nodes": 100, "max_edges": 100}),
    ]
    names, initial = await _call_session(command, initial_calls)
    cursor = initial[3]["structured"].get("next_cursor")
    page_two: dict[str, Any] | None = None
    if cursor:
        _names, page_results = await _call_session(
            command,
            [("cadforge_list_objects", {"limit": 2, "cursor": cursor})],
        )
        page_two = page_results[0]

    _names, repeated = await _call_session(
        command,
        [
            ("cadforge_active_document", {}),
            ("cadforge_list_objects", {"limit": 2}),
            ("cadforge_dependencies", {"depth": 1, "max_nodes": 100, "max_edges": 100}),
        ],
    )
    _names, repeated_health = await _call_session(
        command,
        [("cadforge_health", {"detail": "basic"}) for _index in range(10)],
    )
    invariance = {
        "active_document": _stable_active(initial[2]) == _stable_active(repeated[0]),
        "object_page": _stable_listing(initial[3]) == _stable_listing(repeated[1]),
        "dependency_graph": _stable_graph(initial[4]) == _stable_graph(repeated[2]),
    }
    return {
        "phase": "active",
        "tool_names": names,
        "discovery_exact": names == EXPECTED_TOOLS,
        "health": initial[0],
        "capabilities": initial[1],
        "active_document_before": initial[2],
        "object_page_one": initial[3],
        "object_page_two": page_two,
        "dependencies_before": initial[4],
        "active_document_after": repeated[0],
        "object_page_after": repeated[1],
        "dependencies_after": repeated[2],
        "repeated_health_request_count": len(repeated_health),
        "invariance": invariance,
        "checks": {
            "all_calls_succeeded": all(not item["is_error"] for item in initial + repeated),
            "pagination_exercised": page_two is not None and not page_two["is_error"],
            "all_state_invariant": all(invariance.values()),
            "repeated_requests_succeeded": all(not item["is_error"] for item in repeated_health),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("no-active", "active"), required=True)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()

    if not os.environ.get("OPENCAD_BRIDGE_TOKEN"):
        raise SystemExit("OPENCAD_BRIDGE_TOKEN must be set without printing it")
    result = anyio.run(
        _no_active if arguments.phase == "no-active" else _active,
        arguments.server.resolve(),
    )
    report = {
        "schema": "cadforge-006f-real-runtime/0.7",
        "captured_at": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "mcp_sdk": version("mcp"),
        "cadforge": version("opencad-forge"),
        "server": "<repository>/.venv/Scripts/opencad-mcp.exe",
        "result": result,
    }
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=True, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"phase": arguments.phase, "checks": result["checks"]}, sort_keys=True))


if __name__ == "__main__":
    main()
