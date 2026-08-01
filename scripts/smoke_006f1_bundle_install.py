"""Verify the alpha archive in a clean extracted Python 3.11 environment."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from build_alpha_bundle import validate_archive_names
from opencad_mcp.public_contract import PUBLIC_TOOL_NAMES
from opencad_mcp.setup.installer import safe_destination
from opencad_mcp.setup.process import BoundedProcessResult, run_bounded_process

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_ARCHIVE = REPOSITORY / "release" / "cadforge-alpha-0.7.1.zip"
DEFAULT_OUTPUT = REPOSITORY / "tests" / "evidence" / "setup-doctor" / "bundle-fresh-install.json"
MAX_ARCHIVE_FILES = 4096
MAX_EXTRACTED_BYTES = 250_000_000


def _run(
    arguments: tuple[str, ...],
    *,
    cwd: Path,
    environment: dict[str, str],
    timeout: float = 120,
) -> BoundedProcessResult:
    result = run_bounded_process(
        arguments,
        timeout_seconds=min(timeout, 30),
        cwd=cwd,
        environment=environment,
        max_output_bytes=262_144,
    )
    if result.timed_out or result.output_truncated or result.returncode != 0:
        raise RuntimeError(f"isolated command failed: {Path(arguments[0]).name}")
    return result


def _safe_extract(archive: Path, destination: Path) -> tuple[str, ...]:
    with zipfile.ZipFile(archive) as source:
        infos = source.infolist()
        if not 1 <= len(infos) <= MAX_ARCHIVE_FILES:
            raise ValueError("archive member count is outside the supported bound")
        names = tuple(info.filename for info in infos)
        validate_archive_names(names)
        total = sum(info.file_size for info in infos)
        if total > MAX_EXTRACTED_BYTES:
            raise ValueError("archive extraction size exceeds the supported bound")
        for info in infos:
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError("archive contains a symbolic-link member")
            target = safe_destination(destination, info.filename)
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open(info) as reader, target.open("wb") as writer:
                shutil.copyfileobj(reader, writer, length=1024 * 1024)
        return names


def _parse_prefixed_json(stdout: str, marker: str) -> dict[str, object]:
    matches = [line[len(marker) :] for line in stdout.splitlines() if line.startswith(marker)]
    if len(matches) != 1 or len(matches[0].encode("utf-8")) > 16_384:
        raise ValueError("isolated probe output is malformed or oversized")
    payload = json.loads(matches[0])
    if not isinstance(payload, dict):
        raise ValueError("isolated probe result is not an object")
    return payload


def run_smoke(archive: Path) -> dict[str, object]:
    cache_root = REPOSITORY / ".cache"
    cache_root.mkdir(parents=True, exist_ok=True)
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required for the isolated install smoke")
    archive_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
    cleanup = False
    summary: dict[str, object] = {}
    with tempfile.TemporaryDirectory(prefix="006f1-bundle-install-", dir=cache_root) as temporary:
        temporary_root = Path(temporary)
        extraction = temporary_root / "extracted"
        extraction.mkdir()
        names = _safe_extract(archive, extraction)
        bundle_root = extraction / "cadforge-alpha-0.7.1"
        manifest = bundle_root / "manifest.json"
        wheel_candidates = tuple((bundle_root / "artifacts").glob("*.whl"))
        if len(wheel_candidates) != 1:
            raise ValueError("bundle does not contain exactly one wheel")
        environment_root = temporary_root / "environment"
        environment = os.environ.copy()
        environment["UV_CACHE_DIR"] = str(REPOSITORY / ".cache" / "uv")
        _run(
            (uv, "venv", "--python", "3.11", str(environment_root)),
            cwd=temporary_root,
            environment=environment,
        )
        python = environment_root / "Scripts" / "python.exe"
        cadforge = environment_root / "Scripts" / "cadforge.exe"
        mcp = environment_root / "Scripts" / "opencad-mcp.exe"
        _run(
            (
                uv,
                "pip",
                "install",
                "--python",
                str(python),
                str(wheel_candidates[0]),
            ),
            cwd=temporary_root,
            environment=environment,
        )
        version = _run(
            (str(cadforge), "--version"),
            cwd=temporary_root,
            environment=environment,
        ).stdout.strip()
        mcp_probe = _run(
            (
                str(python),
                "-m",
                "opencad_mcp.setup.mcp_probe",
                str(mcp),
                "5",
            ),
            cwd=temporary_root,
            environment=environment,
        )
        mcp_payload = _parse_prefixed_json(mcp_probe.stdout, "CADFORGE_MCP_PROBE=")
        doctor = run_bounded_process(
            (
                str(cadforge),
                "doctor",
                "--format",
                "json",
                "--bundle-manifest",
                str(manifest),
                "--timeout",
                "5",
            ),
            timeout_seconds=30,
            cwd=temporary_root,
            environment=environment,
            max_output_bytes=262_144,
        )
        if doctor.timed_out or doctor.output_truncated or doctor.returncode not in {0, 1, 2}:
            raise RuntimeError("installed doctor failed to return its documented result")
        doctor_payload = json.loads(doctor.stdout)
        checks = {
            item["check_id"]: item["status"]
            for item in doctor_payload.get("checks", [])
            if isinstance(item, dict) and "check_id" in item and "status" in item
        }
        expected_tools = list(PUBLIC_TOOL_NAMES)
        summary = {
            "archive_member_count": len(names),
            "archive_sha256": archive_hash,
            "wheel_sha256": hashlib.sha256(wheel_candidates[0].read_bytes()).hexdigest(),
            "cadforge_version": version,
            "mcp_initialized": mcp_payload.get("initialized") is True,
            "mcp_tools": mcp_payload.get("tools"),
            "mcp_clean_shutdown": mcp_payload.get("clean_shutdown") is True,
            "doctor_exit_code": doctor.returncode,
            "doctor_overall": doctor_payload.get("overall"),
            "doctor_package": checks.get("mcp.package"),
            "doctor_entrypoint": checks.get("mcp.entrypoint"),
            "doctor_discovery": checks.get("mcp.discovery"),
            "doctor_bundle": checks.get("bundle.integrity"),
            "passed": (
                version == "CADForge 0.7.1"
                and mcp_payload.get("tools") == expected_tools
                and mcp_payload.get("initialized") is True
                and mcp_payload.get("clean_shutdown") is True
                and checks.get("mcp.package") == "healthy"
                and checks.get("mcp.entrypoint") == "healthy"
                and checks.get("mcp.discovery") == "healthy"
                and checks.get("bundle.integrity") == "healthy"
            ),
        }
    cleanup = not any(cache_root.glob("006f1-bundle-install-*"))
    summary["cleanup"] = cleanup
    return {
        "schema": "cadforge.006f1-bundle-install/0.1",
        "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "commands": [
            "uv venv --python 3.11 <temporary-environment>",
            "uv pip install --python <temporary-python> <bundle-wheel>",
            "cadforge --version",
            "python -m opencad_mcp.setup.mcp_probe <installed-opencad-mcp> 5",
            "cadforge doctor --format json --bundle-manifest <extracted-manifest> --timeout 5",
        ],
        "result": summary,
        "passed": summary.get("passed") is True and cleanup,
        "credential_disclosed": False,
        "cad_document_opened": False,
        "cad_document_modified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    evidence = run_smoke(args.archive)
    if evidence["passed"] is not True:
        raise SystemExit("isolated bundle install smoke failed")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(args.output)


if __name__ == "__main__":
    main()
