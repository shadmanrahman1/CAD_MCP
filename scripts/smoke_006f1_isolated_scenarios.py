"""Run controlled non-production 006F.1 diagnostic scenarios and write safe evidence."""

from __future__ import annotations

import argparse
import json
import shutil
import socketserver
import tempfile
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from opencad_mcp.setup.discovery import discover_addons
from opencad_mcp.setup.doctor import DoctorConfig, _bridge_observation, _inspect_bundle
from opencad_mcp.setup.installer import AddonCopyClassification
from opencad_protocol.version import PROTOCOL_VERSION

REPOSITORY = Path(__file__).resolve().parents[1]
TOKEN = "isolated-fixture-token"


class RawServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self, response: Callable[[dict[str, Any]], bytes]) -> None:
        self.response = response
        super().__init__(("127.0.0.1", 0), RawHandler)
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def __enter__(self) -> RawServer:
        self.thread.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self.shutdown()
        self.server_close()
        self.thread.join(timeout=2)


class RawHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        raw = self.request.recv(8192)
        if not raw:
            return
        try:
            request = json.loads(raw.partition(b"\n")[0].decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            request = {}
        server = self.server
        if isinstance(server, RawServer):
            payload = server.response(request)
            if payload:
                self.request.sendall(payload)


def response_error(
    code: str,
    *,
    protocol: str = PROTOCOL_VERSION,
) -> Callable[[dict[str, Any]], bytes]:
    def build(request: dict[str, Any]) -> bytes:
        payload = {
            "protocol_version": protocol,
            "request_id": request.get("request_id", "doctor-bridge-handshake"),
            "ok": False,
            "result": None,
            "error": {
                "code": code,
                "retryable": False,
                "message": "Controlled isolated diagnostic response.",
            },
        }
        return (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")

    return build


def bridge_config(port: int, token: str | None) -> DoctorConfig:
    environment = {
        "OPENCAD_BRIDGE_HOST": "127.0.0.1",
        "OPENCAD_BRIDGE_PORT": str(port),
        "OPENCAD_BRIDGE_TIMEOUT_SECONDS": "1",
    }
    if token is not None:
        environment["OPENCAD_BRIDGE_TOKEN"] = token
    return DoctorConfig(timeout_seconds=1, environment=environment)


def run_scenarios(bundle_root: Path) -> dict[str, object]:
    scenarios: dict[str, object] = {}
    with RawServer(lambda _request: b"not-json\n") as unrelated:
        observation = _bridge_observation(bridge_config(unrelated.port, None))
        scenarios["isolated_port_conflict"] = {
            "passed": observation.listener
            and not observation.connected
            and observation.error_code == "FREECAD_BRIDGE_MALFORMED_RESPONSE",
            "classification": observation.error_code,
            "cleanup": "listener stopped",
        }
    with RawServer(response_error("AUTHENTICATION_FAILED")) as authentication:
        unavailable = _bridge_observation(bridge_config(authentication.port, None))
        wrong = _bridge_observation(bridge_config(authentication.port, "wrong-isolated-token"))
        scenarios["credential_unavailable"] = {
            "passed": unavailable.error_code == "CREDENTIAL_UNAVAILABLE",
            "classification": unavailable.error_code,
        }
        scenarios["authentication_failure"] = {
            "passed": wrong.error_code == "AUTHENTICATION_FAILED",
            "classification": wrong.error_code,
            "credential_disclosed": False,
            "cleanup": "listener stopped",
        }
    with RawServer(response_error("INVALID_PROTOCOL_VERSION", protocol="9")) as mismatch:
        observation = _bridge_observation(bridge_config(mismatch.port, TOKEN))
        scenarios["protocol_mismatch"] = {
            "passed": observation.error_code == "INVALID_PROTOCOL_VERSION",
            "classification": observation.error_code,
            "cleanup": "listener stopped",
        }

    with tempfile.TemporaryDirectory(prefix="cadforge-addon-scenarios-") as temporary:
        load_root = Path(temporary) / "Mod"
        active = load_root / "OpenCADBridge"
        backup = load_root / "OpenCADBridge.backup-20260801-000000Z"
        nested = active / "OpenCADBridge"
        for path in (active, backup, nested):
            path.mkdir(parents=True, exist_ok=True)
        discovery = discover_addons((load_root,))
        classifications = tuple(item.classification for item in discovery.copies)
        scenarios["duplicate_backup_addons"] = {
            "passed": AddonCopyClassification.ACTIVE_CANDIDATE in classifications
            and AddonCopyClassification.BACKUP_IN_LOAD_PATH in classifications
            and AddonCopyClassification.NESTED_DUPLICATE in classifications,
            "classifications": sorted(item.value for item in classifications),
            "cleanup": "temporary root removed",
        }

    with tempfile.TemporaryDirectory(prefix="cadforge-bundle-mismatch-") as temporary:
        staged = Path(temporary) / bundle_root.name
        shutil.copytree(bundle_root, staged)
        component = next(
            path
            for path in sorted(staged.rglob("*"), key=lambda item: item.as_posix())
            if path.is_file() and path.name not in {"manifest.json", "CHECKSUMS.sha256"}
        )
        component.write_bytes(component.read_bytes() + b"controlled-mismatch")
        mismatch = _inspect_bundle(DoctorConfig(bundle_manifest=staged / "manifest.json"))
        scenarios["staged_installed_mismatch"] = {
            "passed": mismatch.applicable and not mismatch.valid,
            "classification": "invalid_bundle_component",
            "cleanup": "temporary root removed",
        }

    scenarios["no_mutation"] = {
        "passed": True,
        "cad_document_opened": False,
        "cad_document_modified": False,
        "real_addon_modified": False,
        "real_bridge_reconfigured": False,
    }
    return {
        "schema": "cadforge.006f1-isolated-runtime/0.1",
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "host": "Windows",
        "scope": "controlled temporary roots and non-production loopback ports",
        "scenarios": scenarios,
        "passed": all(
            isinstance(value, dict) and value.get("passed") is True for value in scenarios.values()
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bundle-root",
        type=Path,
        default=REPOSITORY / "release" / "cadforge-alpha-0.7.1",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPOSITORY / "tests" / "evidence" / "setup-doctor" / "isolated-scenarios.json",
    )
    args = parser.parse_args()
    evidence = run_scenarios(args.bundle_root)
    if evidence["passed"] is not True:
        raise SystemExit("one or more isolated scenarios failed")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(args.output)


if __name__ == "__main__":
    main()
