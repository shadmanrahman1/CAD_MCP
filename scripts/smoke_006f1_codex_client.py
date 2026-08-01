"""Run the actual Codex CLI against an isolated installed CADForge wheel."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from opencad_mcp.setup.process import run_bounded_process

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPOSITORY / "tests" / "evidence" / "setup-doctor" / "codex-client.json"
SAFE_ENVIRONMENT_KEYS = frozenset(
    {
        "APPDATA",
        "CODEX_HOME",
        "COMSPEC",
        "HOME",
        "LOCALAPPDATA",
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SystemRoot",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "WINDIR",
    }
)
EXPECTED_CALLS = ("cadforge_health", "cadforge_capabilities")


def _parse_final(text: str) -> dict[str, object]:
    stripped = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(\{.*\})\s*```", stripped, re.DOTALL)
    if fenced:
        stripped = fenced.group(1)
    payload = json.loads(stripped)
    if not isinstance(payload, dict) or set(payload) != {
        "all_tools_read_only",
        "calls_succeeded",
        "health_status",
        "product_version",
        "public_tool_count",
        "writes_enabled",
    }:
        raise ValueError("Codex final response did not match the expected result object")
    return payload


def _completed_mcp_calls(stdout: str) -> tuple[str, ...]:
    calls: list[str] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("type") != "item.completed":
            continue
        item = event.get("item")
        if not isinstance(item, dict) or item.get("type") != "mcp_tool_call":
            continue
        server = item.get("server") or item.get("server_name")
        tool = item.get("tool") or item.get("name")
        if server == "cadforge" and isinstance(tool, str):
            calls.append(tool)
    return tuple(calls)


def _calls_match_expected(calls: tuple[str, ...]) -> bool:
    return len(calls) == len(EXPECTED_CALLS) and set(calls) == set(EXPECTED_CALLS)


def run_smoke(codex: Path, python: Path, output: Path) -> dict[str, object]:
    if not codex.is_file() or codex.name.casefold() != "codex.exe":
        raise ValueError("Codex executable is unavailable or invalid")
    if not python.is_file() or python.name.casefold() != "python.exe":
        raise ValueError("isolated Python executable is unavailable or invalid")
    version_result = run_bounded_process(
        (str(codex), "--version"),
        timeout_seconds=5,
        environment={
            key: value
            for key, value in os.environ.items()
            if key in SAFE_ENVIRONMENT_KEYS and len(value) <= 8192
        },
        max_output_bytes=1024,
    )
    if version_result.returncode != 0 or version_result.timed_out:
        raise RuntimeError("Codex version probe failed")
    client_version = version_result.stdout.strip()
    if not re.fullmatch(r"codex-cli [A-Za-z0-9.+-]{1,64}", client_version):
        raise ValueError("Codex version output is malformed")
    temporary_root = REPOSITORY / ".cache" / "006f1-codex-smoke"
    temporary_root.mkdir(parents=True, exist_ok=True)
    final_path = temporary_root / "last-message.txt"
    final_path.unlink(missing_ok=True)
    prompt = (
        "Use only the CADForge MCP server. Do not use shell, terminal, filesystem, browser, "
        "or any non-CADForge tool. Call cadforge_health with detail basic and call "
        "cadforge_capabilities with empty arguments. Return one compact JSON object with "
        "health_status, product_version, public_tool_count, all_tools_read_only, "
        "writes_enabled, and calls_succeeded. Do not include paths or environment values."
    )
    environment = {
        key: value
        for key, value in os.environ.items()
        if key in SAFE_ENVIRONMENT_KEYS and len(value) <= 8192
    }
    result = run_bounded_process(
        (
            str(codex),
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--ignore-rules",
            "--sandbox",
            "read-only",
            "--json",
            "-o",
            str(final_path),
            "-C",
            str(REPOSITORY),
            "-c",
            f"mcp_servers.cadforge.command='{python}'",
            "-c",
            "mcp_servers.cadforge.args=['-m','opencad_mcp.server']",
            "-c",
            "mcp_servers.cadforge.enabled=true",
            "-c",
            "mcp_servers.cadforge.required=true",
            "-c",
            "mcp_servers.cadforge.startup_timeout_sec=20",
            "-c",
            "mcp_servers.cadforge.tool_timeout_sec=20",
            "-c",
            (
                "mcp_servers.cadforge.enabled_tools=['cadforge_health',"
                "'cadforge_capabilities','cadforge_active_document',"
                "'cadforge_list_objects','cadforge_dependencies']"
            ),
            prompt,
        ),
        timeout_seconds=30,
        cwd=REPOSITORY,
        environment=environment,
        max_output_bytes=1_048_576,
        max_arguments=40,
    )
    if result.timed_out or result.output_truncated or result.returncode != 0:
        raise RuntimeError("actual Codex client invocation failed within its bounded process")
    if not final_path.is_file() or final_path.stat().st_size > 16_384:
        raise RuntimeError("actual Codex client did not produce a bounded final response")
    final = _parse_final(final_path.read_text(encoding="utf-8"))
    calls = _completed_mcp_calls(result.stdout)
    passed = (
        _calls_match_expected(calls)
        and final.get("calls_succeeded") is True
        and final.get("product_version") == "0.7.1"
        and final.get("public_tool_count") == 5
        and final.get("all_tools_read_only") is True
        and final.get("writes_enabled") is False
        and "Traceback" not in result.stdout + result.stderr
    )
    evidence = {
        "schema": "cadforge.006f1-codex-client/0.1",
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "client": "Codex CLI",
        "client_version": client_version,
        "execution": "ephemeral read-only sandbox with isolated installed wheel",
        "tool_calls": list(calls),
        "result": final,
        "bridge_credential_provided": False,
        "repository_write_requested": False,
        "passed": passed,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    final_path.unlink(missing_ok=True)
    try:
        temporary_root.rmdir()
    except OSError:
        pass
    return evidence


def install_bundle_wheel_and_run(codex: Path, wheel: Path, output: Path) -> dict[str, object]:
    if (
        not wheel.is_file()
        or wheel.is_symlink()
        or not re.fullmatch(r"opencad_forge-0\.7\.1-py3-none-any\.whl", wheel.name)
    ):
        raise ValueError("bundle wheel is unavailable or invalid")
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required for the isolated Codex client smoke")
    cache_root = REPOSITORY / ".cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["UV_CACHE_DIR"] = str(cache_root / "uv")
    with tempfile.TemporaryDirectory(prefix="006f1-codex-client-", dir=cache_root) as temporary:
        root = Path(temporary)
        install_root = root / "environment"
        for arguments in (
            (uv, "venv", "--python", "3.11", str(install_root)),
            (
                uv,
                "pip",
                "install",
                "--python",
                str(install_root / "Scripts" / "python.exe"),
                str(wheel),
            ),
        ):
            result = run_bounded_process(
                arguments,
                timeout_seconds=30,
                cwd=root,
                environment=environment,
                max_output_bytes=262_144,
            )
            if result.returncode != 0 or result.timed_out or result.output_truncated:
                raise RuntimeError("isolated Codex client wheel installation failed")
        return run_smoke(codex, install_root / "Scripts" / "python.exe", output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    evidence = install_bundle_wheel_and_run(args.codex, args.wheel, args.output)
    if evidence["passed"] is not True:
        raise SystemExit("actual Codex client evidence failed")
    print(args.output)


if __name__ == "__main__":
    main()
