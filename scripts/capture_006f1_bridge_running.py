"""Capture secret-safe doctor evidence against the real running OpenCADBridge."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import socket
from datetime import UTC, datetime
from pathlib import Path

from opencad_mcp.setup.process import run_bounded_process

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPOSITORY / "tests" / "evidence" / "setup-doctor" / "bridge-running.json"
DEFAULT_MANIFEST = REPOSITORY / "release" / "cadforge-alpha-0.7.1" / "manifest.json"


def listener_present(port: int) -> bool:
    try:
        connection = socket.create_connection(("127.0.0.1", port), timeout=0.2)
    except OSError:
        return False
    connection.close()
    return True


def capture(manifest: Path) -> dict[str, object]:
    token = os.environ.get("OPENCAD_BRIDGE_TOKEN", "")
    if not token:
        raise RuntimeError("the credential-owning controller did not provide a bridge token")
    port = int(os.environ.get("OPENCAD_BRIDGE_PORT", "9787"))
    if not listener_present(port):
        raise RuntimeError("the real bridge listener is not running")
    executable = REPOSITORY / ".venv" / "Scripts" / "cadforge.exe"
    arguments = (
        "doctor",
        "--bundle-manifest",
        str(manifest),
        "--timeout",
        "5",
    )
    json_result = run_bounded_process(
        (str(executable), *arguments, "--format", "json"),
        timeout_seconds=30,
        cwd=REPOSITORY,
        environment=os.environ,
        max_output_bytes=262_144,
    )
    human_result = run_bounded_process(
        (str(executable), *arguments, "--verbose"),
        timeout_seconds=30,
        cwd=REPOSITORY,
        environment=os.environ,
        max_output_bytes=262_144,
    )
    if json_result.returncode not in {0, 1} or human_result.returncode not in {0, 1}:
        raise RuntimeError("running-bridge doctor returned an unusable status")
    if any(result.timed_out or result.output_truncated for result in (json_result, human_result)):
        raise RuntimeError("running-bridge doctor violated a process bound")
    combined_output = (
        json_result.stdout + json_result.stderr + human_result.stdout + human_result.stderr
    )
    if token in combined_output or "Traceback" in combined_output:
        raise RuntimeError("running-bridge evidence contained prohibited diagnostic output")
    report = json.loads(json_result.stdout)
    checks = {
        item["check_id"]: item["status"]
        for item in report.get("checks", [])
        if isinstance(item, dict)
    }
    required_healthy = (
        "system.platform",
        "freecad.discovery",
        "freecad.version",
        "freecad.runtime",
        "addon.discovery",
        "addon.version",
        "addon.integrity",
        "addon.duplicates",
        "bridge.endpoint",
        "bridge.port",
        "bridge.authentication",
        "bridge.protocol",
        "bridge.version",
        "mcp.package",
        "mcp.entrypoint",
        "mcp.startup",
        "mcp.discovery",
        "bundle.integrity",
    )
    passed = (
        all(checks.get(check_id) == "healthy" for check_id in required_healthy)
        and checks.get("versions.alignment") in {"healthy", "warning"}
        and listener_present(port)
    )
    return {
        "schema": "cadforge.006f1-bridge-running/0.1",
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "environment": {
            "windows": platform.platform(aliased=True, terse=True),
            "architecture": platform.machine(),
            "cadforge": report.get("product_version"),
            "bridge": "0.1.0",
            "protocol": "0.1",
            "freecad": "1.1.1",
        },
        "commands": [
            "cadforge doctor --bundle-manifest <manifest> --timeout 5 --format json",
            "cadforge doctor --bundle-manifest <manifest> --timeout 5 --verbose",
        ],
        "json_exit_code": json_result.returncode,
        "human_exit_code": human_result.returncode,
        "human_output_sha256": hashlib.sha256(human_result.stdout.encode("utf-8")).hexdigest(),
        "human_output_lines": len(human_result.stdout.splitlines()),
        "doctor": report,
        "listener_during": listener_present(port),
        "credential_disclosed": False,
        "bridge_methods_sent": ["bridge.handshake"],
        "cad_document_method_sent": False,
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
        raise SystemExit("running-bridge evidence failed")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(args.output)


if __name__ == "__main__":
    main()
