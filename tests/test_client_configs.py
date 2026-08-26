from __future__ import annotations

import importlib.util
import json
import tomllib
from pathlib import Path
from types import ModuleType

from opencad_mcp.public_contract import PUBLIC_TOOL_NAMES


def load_codex_smoke() -> ModuleType:
    script = Path(__file__).resolve().parents[1] / "scripts" / "smoke_006f1_codex_client.py"
    spec = importlib.util.spec_from_file_location("cadforge_codex_smoke", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_codex_alpha_configuration_matches_current_stdio_contract() -> None:
    repository = Path(__file__).resolve().parents[1]
    payload = tomllib.loads(
        (repository / "packaging" / "alpha" / "codex-config.toml").read_text(encoding="utf-8")
    )
    server = payload["mcp_servers"]["cadforge"]
    assert server["command"] == "<PYTHON_3_11>"
    assert server["args"] == ["-m", "opencad_mcp.server"]
    assert server["enabled"] is True
    assert server["required"] is False
    assert server["startup_timeout_sec"] == 10
    assert server["tool_timeout_sec"] == 10
    assert tuple(sorted(server["enabled_tools"])) == tuple(sorted(PUBLIC_TOOL_NAMES))
    assert server["env_vars"] == [
        "OPENCAD_BRIDGE_HOST",
        "OPENCAD_BRIDGE_PORT",
        "OPENCAD_BRIDGE_TOKEN",
        "OPENCAD_BRIDGE_TIMEOUT_SECONDS",
    ]
    assert "env" not in server


def test_claude_alpha_configuration_is_portable_and_has_no_credential() -> None:
    repository = Path(__file__).resolve().parents[1]
    text = (repository / "packaging" / "alpha" / "claude-mcp.json").read_text(encoding="utf-8")
    payload = json.loads(text)
    server = payload["mcpServers"]["cadforge"]
    assert server["type"] == "stdio"
    assert server["command"] == "<PYTHON_3_11>"
    assert server["args"] == ["-m", "opencad_mcp.server"]
    assert server["env"]["OPENCAD_BRIDGE_TOKEN"] == "${OPENCAD_BRIDGE_TOKEN}"
    assert "F:\\" not in text
    assert "G:\\" not in text
    assert "ephemeral-token" not in text


def test_codex_client_completed_call_validation_is_structural_and_order_independent() -> None:
    smoke = load_codex_smoke()
    stdout = "\n".join(
        json.dumps(
            {
                "type": "item.completed",
                "item": {
                    "type": "mcp_tool_call",
                    "server": "cadforge",
                    "tool": tool,
                },
            }
        )
        for tool in ("cadforge_capabilities", "cadforge_health")
    )
    calls = smoke._completed_mcp_calls(stdout)
    assert calls == ("cadforge_capabilities", "cadforge_health")
    assert smoke._calls_match_expected(calls) is True
    assert smoke._calls_match_expected(("cadforge_health", "cadforge_health")) is False
