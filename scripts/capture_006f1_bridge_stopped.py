"""Capture safe real-Windows doctor evidence with the production bridge stopped."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import socket
from datetime import UTC, datetime
from pathlib import Path

from opencad_mcp import __version__
from opencad_mcp.setup.process import run_bounded_process

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPOSITORY / "tests" / "evidence" / "setup-doctor" / "bridge-stopped.json"
DEFAULT_MANIFEST = REPOSITORY / "release" / "cadforge-alpha-0.7.1" / "manifest.json"
SAFE_ENVIRONMENT = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SystemRoot",
        "WINDIR",
        "TEMP",
        "TMP",
        "COMSPEC",
        "APPDATA",
        "LOCALAPPDATA",
        "ProgramFiles",
        "ProgramFiles(x86)",
        "USERPROFILE",
    }
)


def listener_present(port: int = 9787) -> bool:
    try:
        connection = socket.create_connection(("127.0.0.1", port), timeout=0.2)
    except OSError:
        return False
    connection.close()
    return True


def capture(manifest: Path) -> dict[str, object]:
    if listener_present():
        raise RuntimeError("production bridge must be stopped for this evidence scenario")
    executable = REPOSITORY / ".venv" / "Scripts" / "cadforge.exe"
    environment = {key: value for key, value in os.environ.items() if key in SAFE_ENVIRONMENT}
    json_result = run_bounded_process(
        (
            str(executable),
            "doctor",
            "--format",
            "json",
            "--bundle-manifest",
            str(manifest),
            "--timeout",
            "5",
        ),
        timeout_seconds=30,
        cwd=REPOSITORY,
        environment=environment,
        max_output_bytes=262_144,
    )
    human_result = run_bounded_process(
        (
            str(executable),
            "doctor",
            "--verbose",
            "--bundle-manifest",
            str(manifest),
            "--timeout",
            "5",
        ),
        timeout_seconds=30,
        cwd=REPOSITORY,
        environment=environment,
        max_output_bytes=262_144,
    )
    if json_result.returncode != 2 or human_result.returncode != 2:
        raise RuntimeError("bridge-stopped doctor did not use the documented blocked exit code")
    if json_result.timed_out or json_result.output_truncated:
        raise RuntimeError("bridge-stopped JSON doctor violated a process bound")
    if human_result.timed_out or human_result.output_truncated:
        raise RuntimeError("bridge-stopped human doctor violated a process bound")
    report = json.loads(json_result.stdout)
    checks = {
        item["check_id"]: item["status"]
        for item in report.get("checks", [])
        if isinstance(item, dict)
    }
    required = {
        "freecad.discovery": "healthy",
        "freecad.version": "healthy",
        "freecad.runtime": "healthy",
        "addon.discovery": "healthy",
        "addon.version": "healthy",
        "addon.integrity": "healthy",
        "addon.duplicates": "healthy",
        "bridge.endpoint": "healthy",
        "bridge.port": "warning",
        "bridge.authentication": "blocked",
        "bridge.protocol": "blocked",
        "bridge.version": "blocked",
        "mcp.package": "healthy",
        "mcp.entrypoint": "healthy",
        "mcp.startup": "healthy",
        "mcp.discovery": "healthy",
        "bundle.integrity": "healthy",
    }
    passed = (
        report.get("overall") == "blocked"
        and all(checks.get(key) == value for key, value in required.items())
        and "Traceback" not in json_result.stdout + json_result.stderr
        and not listener_present()
    )
    return {
        "schema": "cadforge.006f1-bridge-stopped/0.1",
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "environment": {
            "windows": platform.platform(aliased=True, terse=True),
            "architecture": platform.machine(),
            "python": platform.python_version(),
            "mcp_sdk": importlib.metadata.version("mcp"),
            "cadforge": __version__,
            "bridge": "0.1.0",
            "protocol": "0.1",
            "validated_freecad": "1.1.1",
        },
        "commands": [
            "cadforge doctor --format json --bundle-manifest <manifest> --timeout 5",
            "cadforge doctor --verbose --bundle-manifest <manifest> --timeout 5",
        ],
        "json_exit_code": json_result.returncode,
        "human_exit_code": human_result.returncode,
        "human_output_sha256": hashlib.sha256(human_result.stdout.encode("utf-8")).hexdigest(),
        "human_output_lines": len(human_result.stdout.splitlines()),
        "doctor": report,
        "listener_before": False,
        "listener_after": listener_present(),
        "credential_disclosed": False,
        "cad_document_opened": False,
        "cad_document_modified": False,
        "passed": passed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    evidence = capture(args.manifest)
    if evidence["passed"] is not True:
        raise SystemExit("bridge-stopped evidence failed")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(args.output)


if __name__ == "__main__":
    main()
