from __future__ import annotations

import anyio
from mcp.shared.memory import create_connected_server_and_client_session
from opencad_mcp.public_contract import PUBLIC_TOOL_NAMES
from opencad_mcp.server import mcp


def test_discovery_exposes_exactly_eight_tools() -> None:
    tools = mcp._tool_manager.list_tools()
    assert sorted(tool.name for tool in tools) == sorted(PUBLIC_TOOL_NAMES)
    readonly_tools = {
        "cadforge_health",
        "cadforge_capabilities",
        "cadforge_active_document",
        "cadforge_list_objects",
        "cadforge_dependencies",
        "cadforge_inspect_object",
    }
    generation_tools = {"cadforge_generation_capabilities", "cadforge_generate"}
    all_names = {tool.name for tool in tools}
    assert readonly_tools | generation_tools == all_names
    for tool in tools:
        assert tool.annotations is not None
        if tool.name in readonly_tools:
            assert tool.parameters.get("additionalProperties") is False
            assert tool.annotations.readOnlyHint is True


def test_protocol_client_can_discover_and_call_health(monkeypatch) -> None:
    monkeypatch.delenv("OPENCAD_BRIDGE_TOKEN", raising=False)

    async def scenario() -> None:
        async with create_connected_server_and_client_session(mcp) as session:
            tools = await session.list_tools()
            assert sorted(t.name for t in tools.tools) == sorted(PUBLIC_TOOL_NAMES)
            result = await session.call_tool("cadforge_health", {"detail": "basic"})
            assert result.isError is False
            assert result.structuredContent is not None
            assert result.structuredContent["tool"] == "cadforge_health"
            assert result.structuredContent["data"]["overall"] == "unavailable"

    anyio.run(scenario)


def test_protocol_client_gets_structured_invalid_request_for_unknown_field(monkeypatch) -> None:
    monkeypatch.delenv("OPENCAD_BRIDGE_TOKEN", raising=False)

    async def scenario() -> None:
        async with create_connected_server_and_client_session(mcp) as session:
            result = await session.call_tool(
                "cadforge_capabilities",
                {"unexpected": "must-not-echo"},
            )
            assert result.isError is True
            assert result.structuredContent is not None
            assert result.structuredContent["error"]["code"] == "INVALID_REQUEST"
            assert "must-not-echo" not in str(result.structuredContent)

    anyio.run(scenario)


def test_command_and_mutation_smuggling_is_rejected_before_bridge_use(monkeypatch) -> None:
    monkeypatch.delenv("OPENCAD_BRIDGE_TOKEN", raising=False)

    async def scenario() -> None:
        async with create_connected_server_and_client_session(mcp) as session:
            for payload in (
                {"command": "document.save"},
                {"python": "__import__('os').system('whoami')"},
                {"property": "Proxy.__class__.__mro__"},
                {"transaction": {"action": "commit"}},
                {"recompute": True},
                {"path": r"C:\Users\USER\secret.FCStd"},
                {"bridge_method": "document.get_dependency_graph"},
                {"encoded": "ZG9jdW1lbnQuc2F2ZQ=="},
                {"unicode_control": "save\u202eFCStd"},
                {"nested": {"level": {"command": "document.save"}}},
                {"oversized": "x" * 100_000},
            ):
                result = await session.call_tool("cadforge_active_document", payload)
                assert result.isError is True
                assert result.structuredContent is not None
                assert result.structuredContent["error"]["code"] == "INVALID_REQUEST"
                assert not any(
                    str(value) in str(result.structuredContent) for value in payload.values()
                )

    anyio.run(scenario)
