"""Read-only implementation of the CADForge setup doctor."""

from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import re
import socket
import sys
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from opencad_freecad_adapter.bridge_client import BridgeClient
from opencad_freecad_adapter.settings import (
    DEFAULT_BRIDGE_HOST,
    DEFAULT_BRIDGE_PORT,
    BridgeSettings,
)
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import ConnectedConnectionStatus
from opencad_protocol.version import PROTOCOL_VERSION

from opencad_mcp import __version__
from opencad_mcp.public_contract import (
    PUBLIC_TOOL_NAMES,
    SUPPORTED_BRIDGE_VERSION,
    SUPPORTED_FREECAD_VERSION,
)
from opencad_mcp.setup.bundle import AlphaBundleManifest
from opencad_mcp.setup.discovery import (
    AddonDiscovery,
    Compatibility,
    FreeCADDiscovery,
    FreeCADProbe,
    classify_freecad_compatibility,
    discover_addons,
    discover_freecad,
    parse_freecad_probe,
    validate_freecad_executable_identity,
)
from opencad_mcp.setup.installer import AddonCopyClassification, file_sha256
from opencad_mcp.setup.models import (
    CHECK_IDS,
    CheckResult,
    CheckStatus,
    DoctorReport,
    Severity,
    clean_text,
)
from opencad_mcp.setup.process import run_bounded_process

MAX_METADATA_BYTES = 65_536
SAFE_PROCESS_ENVIRONMENT_KEYS = frozenset(
    {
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
)
ADDON_REQUIRED_FILES = (
    "__init__.py",
    "Init.py",
    "InitGui.py",
    "README.md",
    "bridge_server.py",
    "commands.py",
    "dependency_cleanup.py",
    "dependency_graph_adapter.py",
    "document_lifecycle.py",
    "generation_state.py",
    "gui_dispatcher.py",
    "identity_session.py",
    "object_listing_adapter.py",
    "readonly_adapter.py",
    "response_encoding.py",
    "targeted_object_adapter.py",
    "typed_property_registry.py",
    "version.py",
    "opencad_protocol/version.py",
    "opencad_protocol/__init__.py",
    "opencad_protocol/dependency_graph.py",
    "opencad_protocol/dependency_inspection.py",
    "opencad_protocol/dispatcher.py",
    "opencad_protocol/document.py",
    "opencad_protocol/envelope.py",
    "opencad_protocol/errors.py",
    "opencad_protocol/handshake.py",
    "opencad_protocol/hierarchy.py",
    "opencad_protocol/identity.py",
    "opencad_protocol/inspection.py",
    "opencad_protocol/inspection_errors.py",
    "opencad_protocol/limits.py",
    "opencad_protocol/object_listing.py",
    "opencad_protocol/object_inspection.py",
    "opencad_protocol/preconditions.py",
    "opencad_protocol/security.py",
    "opencad_protocol/transaction.py",
    "opencad_protocol/validation.py",
)
BUNDLE_REQUIRED_STATIC_PATHS = frozenset(
    {
        "README.md",
        "KNOWN_LIMITATIONS.md",
        "LICENSE",
        "RELEASE_NOTES.md",
        "supported-versions.json",
        "config/codex-config.toml",
        "config/claude-mcp.json",
        "docs/windows-manual-install.md",
        "docs/doctor-reference.md",
        "docs/troubleshooting.md",
        "docs/alpha-bundle.md",
    }
)
FREECAD_PROBE_CODE = """import json, platform, FreeCAD, Part, PySide
from PySide import QtCore
version = FreeCAD.Version()
payload = {
    "freecad_version": ".".join(str(part) for part in version[:3]),
    "build_id": " ".join(str(part) for part in version[3:]) or "unavailable",
    "python_version": platform.python_version(),
    "pyside_version": str(getattr(PySide, "__version__", "unavailable")),
    "qt_version": str(QtCore.qVersion()),
    "occt_version": str(getattr(Part, "OCC_VERSION", "unavailable")),
}
print("CADFORGE_PROBE=" + json.dumps(payload, sort_keys=True, separators=(",", ":")))
"""


@dataclass(frozen=True)
class DoctorConfig:
    freecad_path: Path | None = None
    addon_root: Path | None = None
    bundle_manifest: Path | None = None
    timeout_seconds: float = 2.0
    environment: Mapping[str, str] | None = None
    repository_root: Path | None = None


@dataclass(frozen=True)
class AddonObservation:
    discovery: AddonDiscovery
    active_path: Path | None
    bridge_version: str | None
    protocol_version: str | None
    missing_files: tuple[str, ...]
    hash_mismatches: tuple[str, ...]
    unexpected_files: tuple[str, ...] = ()
    unreadable: bool = False


@dataclass(frozen=True)
class BridgeObservation:
    host: str
    port: int | None
    endpoint_valid: bool
    listener: bool
    connected: bool
    error_code: str | None = None
    protocol_version: str | None = None
    bridge_version: str | None = None
    freecad_version: str | None = None
    python_version: str | None = None
    occt_version: str | None = None
    capabilities: tuple[str, ...] = ()


@dataclass(frozen=True)
class McpObservation:
    distribution_version: str | None
    editable: bool
    entrypoint_valid: bool
    executable_present: bool
    tools: tuple[str, ...]
    initialized: bool
    clean_shutdown: bool
    error: str | None = None
    python_version: str | None = None
    mcp_sdk_version: str | None = None


@dataclass(frozen=True)
class BundleObservation:
    applicable: bool
    valid: bool
    version: str | None = None
    source_commit: str | None = None
    error: str | None = None
    source_dirty: bool | None = None
    source_tag: str | None = None


class DoctorProvider(Protocol):
    def platform_name(self) -> str: ...

    def freecad_discovery(self, config: DoctorConfig) -> FreeCADDiscovery: ...

    def freecad_probe(self, path: Path, timeout_seconds: float) -> FreeCADProbe: ...

    def addon_observation(self, config: DoctorConfig) -> AddonObservation: ...

    def bridge_observation(self, config: DoctorConfig) -> BridgeObservation: ...

    def mcp_observation(self, config: DoctorConfig) -> McpObservation: ...

    def bundle_observation(self, config: DoctorConfig) -> BundleObservation: ...


def _parse_constant(path: Path, name: str) -> str | None:
    try:
        if path.stat().st_size > MAX_METADATA_BYTES:
            return None
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    match = re.search(
        rf"^{re.escape(name)}\s*=\s*[\"']([^\"']{{1,64}})[\"']\s*$", text, re.MULTILINE
    )
    return clean_text(match.group(1), max_length=64) if match else None


def _safe_process_environment(environment: Mapping[str, str]) -> dict[str, str]:
    return {
        key: value
        for key, value in environment.items()
        if key in SAFE_PROCESS_ENVIRONMENT_KEYS and len(value) <= 8192
    }


def _repository_commit(repository_root: Path | None) -> str | None:
    if repository_root is None:
        return None
    git_directory = repository_root / ".git"
    head = git_directory / "HEAD"
    try:
        if not git_directory.is_dir() or head.is_symlink() or head.stat().st_size > 1024:
            return None
        value = head.read_text(encoding="ascii").strip()
        if value.startswith("ref: "):
            relative = value[5:]
            from opencad_mcp.setup.installer import safe_destination

            reference = safe_destination(git_directory, relative)
            if not reference.is_file() or reference.stat().st_size > 128:
                return None
            value = reference.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError, ValueError):
        return None
    return value if re.fullmatch(r"[0-9a-f]{40}", value) else None


def _default_addon_roots(config: DoctorConfig, environment: Mapping[str, str]) -> tuple[Path, ...]:
    if config.addon_root is not None:
        return (config.addon_root,)
    if value := environment.get("CADFORGE_FREECAD_ADDON_ROOT"):
        return (Path(value),)
    appdata = environment.get("APPDATA")
    if not appdata:
        return ()
    base = Path(appdata) / "FreeCAD"
    return (base / "v1-1" / "Mod", base / "Mod")


def _source_addon_root(config: DoctorConfig) -> Path | None:
    if config.repository_root is None:
        return None
    candidate = config.repository_root / "apps" / "freecad_addon" / "OpenCADBridge"
    return candidate if candidate.is_dir() else None


def _inspect_addon(config: DoctorConfig) -> AddonObservation:
    environment = dict(os.environ if config.environment is None else config.environment)
    backup_roots = (
        (Path(environment["CADFORGE_FREECAD_ADDON_BACKUP_ROOT"]),)
        if environment.get("CADFORGE_FREECAD_ADDON_BACKUP_ROOT")
        else ()
    )
    discovery = discover_addons(
        _default_addon_roots(config, environment),
        backup_roots=backup_roots,
    )
    active = [
        item.path
        for item in discovery.copies
        if item.classification is AddonCopyClassification.ACTIVE_CANDIDATE
    ]
    active_path = active[0] if len(active) == 1 else None
    if active_path is None:
        return AddonObservation(discovery, None, None, None, (), ())
    missing: list[str] = []
    unreadable = False
    for name in ADDON_REQUIRED_FILES:
        candidate = active_path / name
        try:
            if not candidate.is_file():
                missing.append(name)
            else:
                file_sha256(candidate)
        except (OSError, ValueError):
            unreadable = True
    bridge_version = _parse_constant(active_path / "version.py", "BRIDGE_VERSION")
    protocol_version = _parse_constant(
        active_path / "opencad_protocol" / "version.py", "PROTOCOL_VERSION"
    )
    mismatches: list[str] = []
    source_root = _source_addon_root(config)
    if source_root is not None:
        for name in ADDON_REQUIRED_FILES:
            installed = active_path / name
            source = (
                source_root.parents[2] / "packages" / "protocol" / "opencad_protocol" / "version.py"
                if name == "opencad_protocol/version.py"
                else source_root / name
            )
            if installed.is_file() and source.is_file():
                try:
                    if file_sha256(installed) != file_sha256(source):
                        mismatches.append(name)
                except (OSError, ValueError):
                    mismatches.append(name)
    expected = set(ADDON_REQUIRED_FILES)
    unexpected: list[str] = []
    try:
        top_level = sorted(active_path.iterdir(), key=lambda item: item.name.casefold())
        protocol_root = active_path / "opencad_protocol"
        protocol_level = (
            sorted(protocol_root.iterdir(), key=lambda item: item.name.casefold())
            if protocol_root.is_dir()
            else []
        )
        if len(top_level) + len(protocol_level) > 128:
            unreadable = True
        for entry in top_level[:128]:
            relative = entry.name
            if entry.is_file() and entry.suffix.casefold() == ".py" and relative not in expected:
                unexpected.append(relative)
        for entry in protocol_level[:128]:
            relative = f"opencad_protocol/{entry.name}"
            if entry.is_file() and entry.suffix.casefold() == ".py" and relative not in expected:
                unexpected.append(relative)
    except OSError:
        unreadable = True
    return AddonObservation(
        discovery=discovery,
        active_path=active_path,
        bridge_version=bridge_version,
        protocol_version=protocol_version,
        missing_files=tuple(missing),
        hash_mismatches=tuple(mismatches[:16]),
        unexpected_files=tuple(unexpected[:16]),
        unreadable=unreadable,
    )


def _probe_listener(host: str, port: int, timeout_seconds: float) -> bool:
    try:
        connection = socket.create_connection((host, port), timeout=min(timeout_seconds, 1.0))
    except OSError:
        return False
    connection.close()
    return True


def _bridge_observation(config: DoctorConfig) -> BridgeObservation:
    environment = dict(os.environ if config.environment is None else config.environment)
    host = environment.get("OPENCAD_BRIDGE_HOST", DEFAULT_BRIDGE_HOST)
    try:
        port = int(environment.get("OPENCAD_BRIDGE_PORT", str(DEFAULT_BRIDGE_PORT)))
    except ValueError:
        return BridgeObservation(
            host=clean_text(host), port=None, endpoint_valid=False, listener=False, connected=False
        )
    if host != DEFAULT_BRIDGE_HOST or not 1 <= port <= 65535:
        return BridgeObservation(
            host=clean_text(host), port=port, endpoint_valid=False, listener=False, connected=False
        )
    listener = _probe_listener(host, port, config.timeout_seconds)
    if not listener:
        return BridgeObservation(
            host=host, port=port, endpoint_valid=True, listener=False, connected=False
        )
    token = environment.get("OPENCAD_BRIDGE_TOKEN", "")
    credential_unavailable = (
        not token or len(token) > 4096 or any(ord(character) < 32 for character in token)
    )
    probe_token = "cadforge-doctor-credential-probe" if credential_unavailable else token
    settings = BridgeSettings(
        host=host,
        port=port,
        session_token=probe_token,
        timeout_seconds=config.timeout_seconds,
    )
    status = BridgeClient(settings).get_connection_status(request_id="doctor-bridge-handshake")
    if isinstance(status, ConnectedConnectionStatus):
        if credential_unavailable:
            return BridgeObservation(
                host=host,
                port=port,
                endpoint_valid=True,
                listener=True,
                connected=False,
                error_code="UNEXPECTED_UNAUTHENTICATED_BRIDGE",
            )
        return BridgeObservation(
            host=host,
            port=port,
            endpoint_valid=True,
            listener=True,
            connected=True,
            protocol_version=status.protocol_version,
            bridge_version=status.bridge_version,
            freecad_version=status.freecad_version,
            python_version=status.python_version,
            occt_version=status.occt_version,
            capabilities=status.capabilities,
        )
    error_code = status.error.code.value
    if credential_unavailable and status.error.code is BridgeErrorCode.AUTHENTICATION_FAILED:
        error_code = "CREDENTIAL_UNAVAILABLE"
    return BridgeObservation(
        host=host,
        port=port,
        endpoint_valid=True,
        listener=True,
        connected=False,
        error_code=error_code,
    )


def _entrypoint_path() -> Path:
    directory = Path(sys.executable).parent
    return directory / ("opencad-mcp.exe" if os.name == "nt" else "opencad-mcp")


def _parse_mcp_probe(stdout: str) -> tuple[tuple[str, ...], bool, bool, str | None]:
    marker = "CADFORGE_MCP_PROBE="
    matches = [line[len(marker) :] for line in stdout.splitlines() if line.startswith(marker)]
    if len(matches) != 1 or len(matches[0].encode("utf-8")) > 8192:
        raise ValueError("MCP probe returned invalid bounded output")
    payload = json.loads(matches[0], object_pairs_hook=_reject_duplicate_json_keys)
    if not isinstance(payload, dict) or not isinstance(payload.get("tools"), list):
        raise ValueError("MCP probe returned an invalid result")
    allowed = {"tools", "initialized", "clean_shutdown", "error"}
    if (
        not {"tools", "initialized", "clean_shutdown"}.issubset(payload)
        or not set(payload) <= allowed
    ):
        raise ValueError("MCP probe returned unexpected fields")
    if len(payload["tools"]) > 32 or any(not isinstance(item, str) for item in payload["tools"]):
        raise ValueError("MCP probe returned a non-text tool name")
    if not isinstance(payload["initialized"], bool) or not isinstance(
        payload["clean_shutdown"], bool
    ):
        raise ValueError("MCP probe returned invalid lifecycle fields")
    if "error" in payload and not isinstance(payload["error"], str):
        raise ValueError("MCP probe returned an invalid error field")
    tools = tuple(sorted(clean_text(item, max_length=128) for item in payload["tools"]))
    return (
        tools,
        payload.get("initialized") is True,
        payload.get("clean_shutdown") is True,
        clean_text(payload["error"]) if "error" in payload else None,
    )


def _inspect_mcp(config: DoctorConfig) -> McpObservation:
    python_version = platform.python_version()
    try:
        mcp_sdk_version = importlib.metadata.version("mcp")
    except importlib.metadata.PackageNotFoundError:
        mcp_sdk_version = None
    try:
        distribution = importlib.metadata.distribution("opencad-forge")
        distribution_version = distribution.version
        direct_url = distribution.read_text("direct_url.json") or ""
        try:
            direct_url_payload = json.loads(direct_url) if direct_url else {}
        except json.JSONDecodeError:
            direct_url_payload = {}
        editable = (
            isinstance(direct_url_payload, dict)
            and isinstance(direct_url_payload.get("dir_info"), dict)
            and direct_url_payload["dir_info"].get("editable") is True
        )
        scripts = {
            entry.name: entry.value
            for entry in distribution.entry_points
            if entry.group == "console_scripts"
        }
    except importlib.metadata.PackageNotFoundError:
        return McpObservation(
            None,
            False,
            False,
            False,
            (),
            False,
            False,
            "distribution missing",
            python_version,
            mcp_sdk_version,
        )
    entrypoint_valid = (
        scripts.get("opencad-mcp") == "opencad_mcp.server:main"
        and scripts.get("cadforge") == "opencad_mcp.cli:main"
    )
    executable = _entrypoint_path()
    if not executable.is_file():
        return McpObservation(
            distribution_version,
            editable,
            entrypoint_valid,
            False,
            (),
            False,
            False,
            "console executable missing",
            python_version,
            mcp_sdk_version,
        )
    result = run_bounded_process(
        (
            sys.executable,
            "-m",
            "opencad_mcp.setup.mcp_probe",
            str(executable),
            str(config.timeout_seconds),
        ),
        timeout_seconds=min(30.0, config.timeout_seconds + 3.0),
        cwd=config.repository_root,
        environment=_safe_process_environment(
            os.environ if config.environment is None else config.environment
        ),
    )
    if result.timed_out or result.output_truncated or result.returncode != 0:
        return McpObservation(
            distribution_version,
            editable,
            entrypoint_valid,
            True,
            (),
            False,
            False,
            "MCP probe failed",
            python_version,
            mcp_sdk_version,
        )
    try:
        tools, initialized, clean_shutdown, error = _parse_mcp_probe(result.stdout)
    except (ValueError, json.JSONDecodeError):
        tools, initialized, clean_shutdown, error = (
            (),
            False,
            False,
            "MCP probe output was malformed",
        )
    return McpObservation(
        distribution_version,
        editable,
        entrypoint_valid,
        True,
        tools,
        initialized,
        clean_shutdown,
        error,
        python_version,
        mcp_sdk_version,
    )


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("manifest contains duplicate fields")
        result[key] = value
    return result


def _inspect_bundle(config: DoctorConfig) -> BundleObservation:
    environment = dict(os.environ if config.environment is None else config.environment)
    manifest = config.bundle_manifest
    if manifest is None and environment.get("CADFORGE_BUNDLE_MANIFEST"):
        manifest = Path(environment["CADFORGE_BUNDLE_MANIFEST"])
    if manifest is None and config.repository_root is not None:
        candidate = (
            config.repository_root / "release" / f"cadforge-alpha-{__version__}" / "manifest.json"
        )
        if candidate.is_file():
            manifest = candidate
    if manifest is None:
        return BundleObservation(applicable=False, valid=False)
    try:
        if manifest.is_symlink():
            raise ValueError("bundle manifest must not be a symbolic link")
        if manifest.stat().st_size > MAX_METADATA_BYTES:
            raise ValueError("bundle manifest exceeds the supported bound")
        manifest_text = manifest.read_text(encoding="utf-8")
        json.loads(manifest_text, object_pairs_hook=_reject_duplicate_json_keys)
        parsed = AlphaBundleManifest.model_validate_json(manifest_text)
        root = manifest.parent
        seen: set[str] = set()
        checksum_lines: list[str] = []
        for component in parsed.components:
            relative = component.path
            digest = component.sha256
            size = component.size_bytes
            from opencad_mcp.setup.installer import safe_destination, validate_relative_path

            portable = validate_relative_path(relative)
            key = portable.casefold()
            if key in seen:
                raise ValueError("bundle contains a normalized path collision")
            seen.add(key)
            path = safe_destination(root, portable)
            if not path.is_file() or path.stat().st_size != size or file_sha256(path) != digest:
                raise ValueError("bundle component hash or size mismatch")
            checksum_lines.append(f"{digest}  {portable}")
        actual_paths = {component.path for component in parsed.components}
        required_paths = set(BUNDLE_REQUIRED_STATIC_PATHS)
        required_paths.update(f"freecad/OpenCADBridge/{name}" for name in ADDON_REQUIRED_FILES)
        wheel_paths = {
            component.path
            for component in parsed.components
            if component.component.value == "mcp_wheel"
            and component.version == __version__
            and re.fullmatch(
                rf"artifacts/opencad_forge-{re.escape(__version__)}-.*\.whl", component.path
            )
        }
        sdist_paths = {
            component.path
            for component in parsed.components
            if component.component.value == "mcp_sdist"
            and component.version == __version__
            and component.path == f"artifacts/opencad_forge-{__version__}.tar.gz"
        }
        required_paths.update(wheel_paths)
        required_paths.update(sdist_paths)
        if (
            len(wheel_paths) != 1
            or len(sdist_paths) != 1
            or actual_paths != required_paths
            or not all(component.required for component in parsed.components)
        ):
            raise ValueError("bundle component inventory differs from the approved alpha layout")
        checksum_path = root / "CHECKSUMS.sha256"
        if (
            checksum_path.is_symlink()
            or not checksum_path.is_file()
            or checksum_path.stat().st_size > 1_048_576
            or checksum_path.read_text(encoding="utf-8").splitlines() != checksum_lines
        ):
            raise ValueError("bundle checksum catalogue mismatch")
        return BundleObservation(
            True,
            True,
            parsed.product_version,
            parsed.source_commit,
            source_dirty=parsed.source_dirty,
            source_tag=parsed.source_tag,
        )
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
        return BundleObservation(
            True, False, error="bundle manifest or component validation failed"
        )


class DefaultDoctorProvider:
    def platform_name(self) -> str:
        return platform.platform(aliased=True, terse=True)

    def freecad_discovery(self, config: DoctorConfig) -> FreeCADDiscovery:
        return discover_freecad(
            explicit_path=config.freecad_path,
            environment=dict(os.environ if config.environment is None else config.environment),
        )

    def freecad_probe(self, path: Path, timeout_seconds: float) -> FreeCADProbe:
        validate_freecad_executable_identity(path)
        result = run_bounded_process(
            (str(path), "-c", FREECAD_PROBE_CODE),
            timeout_seconds=timeout_seconds,
            cwd=path.parent,
            environment=_safe_process_environment(os.environ),
            max_output_bytes=8192,
        )
        if result.timed_out:
            raise TimeoutError("FreeCAD version probe timed out")
        if result.output_truncated:
            raise ValueError("FreeCAD version probe output exceeded its bound")
        if result.returncode != 0:
            raise ValueError("FreeCAD version probe failed")
        return parse_freecad_probe(result.stdout)

    def addon_observation(self, config: DoctorConfig) -> AddonObservation:
        return _inspect_addon(config)

    def bridge_observation(self, config: DoctorConfig) -> BridgeObservation:
        return _bridge_observation(config)

    def mcp_observation(self, config: DoctorConfig) -> McpObservation:
        return _inspect_mcp(config)

    def bundle_observation(self, config: DoctorConfig) -> BundleObservation:
        return _inspect_bundle(config)


def _result(
    check_id: str,
    component: str,
    status: CheckStatus,
    severity: Severity,
    summary: str,
    *,
    observed: object | None = None,
    expected: object | None = None,
    evidence: tuple[object, ...] = (),
    remediation: str | None = None,
    started_at: float,
    retryable: bool = False,
    user_action: bool = False,
) -> CheckResult:
    return CheckResult(
        check_id=check_id,  # type: ignore[arg-type]
        component=clean_text(component, max_length=64),
        status=status,
        severity=severity,
        summary=clean_text(summary),
        observed=None if observed is None else clean_text(observed),
        expected=None if expected is None else clean_text(expected),
        evidence=tuple(clean_text(item) for item in evidence[:8]),
        remediation=None if remediation is None else clean_text(remediation),
        duration_ms=max(0, min(600_000, round((time.perf_counter() - started_at) * 1000))),
        retryable=retryable,
        user_action_required=user_action,
    )


def run_doctor(
    config: DoctorConfig,
    *,
    provider: DoctorProvider | None = None,
    now: datetime | None = None,
    run_id: str | None = None,
) -> DoctorReport:
    """Run all frozen checks without changing files, configuration, bridge, or CAD state."""

    if not 0.1 <= config.timeout_seconds <= 10.0:
        raise ValueError("doctor timeout must be between 0.1 and 10 seconds")
    active = provider or DefaultDoctorProvider()
    checks: list[CheckResult] = []

    started = time.perf_counter()
    platform_name = active.platform_name()
    platform_ok = sys.platform == "win32" or platform_name.casefold().startswith("windows")
    checks.append(
        _result(
            CHECK_IDS[0],
            "system",
            CheckStatus.HEALTHY if platform_ok else CheckStatus.FAILED,
            Severity.INFO if platform_ok else Severity.ERROR,
            "Windows platform is supported."
            if platform_ok
            else "This alpha supports Windows only.",
            observed=platform_name,
            expected="Windows 10/11 64-bit",
            started_at=started,
            remediation=None
            if platform_ok
            else "Run this public alpha on a supported Windows system.",
        )
    )

    started = time.perf_counter()
    freecad = active.freecad_discovery(config)
    if freecad.selected is None:
        checks.append(
            _result(
                CHECK_IDS[1],
                "FreeCAD",
                CheckStatus.FAILED,
                Severity.ERROR,
                "FreeCADCmd was not discovered.",
                expected="A validated FreeCADCmd.exe installation",
                remediation=(
                    "Install FreeCAD 1.1.1 or pass --freecad with the exact FreeCADCmd.exe path."
                ),
                started_at=started,
                user_action=True,
            )
        )
    else:
        discovery_status = (
            CheckStatus.WARNING
            if freecad.truncated or len(freecad.candidates) > 1
            else CheckStatus.HEALTHY
        )
        checks.append(
            _result(
                CHECK_IDS[1],
                "FreeCAD",
                discovery_status,
                Severity.WARNING if discovery_status is CheckStatus.WARNING else Severity.INFO,
                "FreeCADCmd discovery selected a verified candidate.",
                observed=f"{freecad.selected.source.value}; {freecad.selected.path.name}",
                expected="One deterministic candidate",
                evidence=(
                    f"candidate_count={len(freecad.candidates)}",
                    f"confidence={freecad.selected.confidence}",
                ),
                remediation="Use --freecad to select the intended installation."
                if discovery_status is CheckStatus.WARNING
                else None,
                started_at=started,
                user_action=discovery_status is CheckStatus.WARNING,
            )
        )

    started = time.perf_counter()
    freecad_probe: FreeCADProbe | None = None
    if freecad.selected is None:
        checks.append(
            _result(
                CHECK_IDS[2],
                "FreeCAD",
                CheckStatus.BLOCKED,
                Severity.ERROR,
                "FreeCAD compatibility could not be checked.",
                expected=f"Validated {SUPPORTED_FREECAD_VERSION}",
                remediation="Resolve freecad.discovery and retry.",
                started_at=started,
                retryable=True,
                user_action=True,
            )
        )
    else:
        try:
            freecad_probe = active.freecad_probe(freecad.selected.path, config.timeout_seconds)
            compatibility = classify_freecad_compatibility(freecad_probe.freecad_version)
            if compatibility is Compatibility.VALIDATED:
                status, severity, summary = (
                    CheckStatus.HEALTHY,
                    Severity.INFO,
                    "FreeCAD runtime matches the validated version.",
                )
            elif compatibility is Compatibility.SUPPORTED_UNVALIDATED:
                status, severity, summary = (
                    CheckStatus.WARNING,
                    Severity.WARNING,
                    "FreeCAD runtime is supported but not validated.",
                )
            else:
                status, severity, summary = (
                    CheckStatus.FAILED,
                    Severity.ERROR,
                    "FreeCAD runtime is unsupported or unverifiable.",
                )
            checks.append(
                _result(
                    CHECK_IDS[2],
                    "FreeCAD",
                    status,
                    severity,
                    summary,
                    observed=(
                        f"FreeCAD {freecad_probe.freecad_version}; "
                        f"Python {freecad_probe.python_version}; "
                        f"Qt {freecad_probe.qt_version}; "
                        f"PySide {freecad_probe.pyside_version}; "
                        f"OCCT {freecad_probe.occt_version}; "
                        f"build {freecad_probe.build_id}"
                    ),
                    expected="Validated 1.1.1; supported unvalidated 1.1.x",
                    remediation=None
                    if status is CheckStatus.HEALTHY
                    else "Use validated FreeCAD 1.1.1 for release evidence.",
                    started_at=started,
                    user_action=status is not CheckStatus.HEALTHY,
                )
            )
        except (OSError, TimeoutError, ValueError) as exc:
            checks.append(
                _result(
                    CHECK_IDS[2],
                    "FreeCAD",
                    CheckStatus.FAILED,
                    Severity.ERROR,
                    "FreeCAD runtime metadata probe failed safely.",
                    observed=type(exc).__name__,
                    expected=f"Validated {SUPPORTED_FREECAD_VERSION}",
                    remediation="Verify the selected executable and retry with a bounded timeout.",
                    started_at=started,
                    retryable=True,
                    user_action=True,
                )
            )

    started = time.perf_counter()
    if freecad_probe is None:
        checks.append(
            _result(
                CHECK_IDS[3],
                "FreeCAD runtime",
                CheckStatus.BLOCKED,
                Severity.ERROR,
                "Embedded FreeCAD runtime compatibility could not be checked.",
                expected="Python 3.11.x; Qt/PySide 6.8.x; OCCT 7.8.x",
                remediation="Resolve freecad.version and retry.",
                started_at=started,
                retryable=True,
                user_action=True,
            )
        )
    else:
        runtime_versions = (
            ("Python", freecad_probe.python_version, r"3\.11\.\d+"),
            ("PySide", freecad_probe.pyside_version, r"6\.8\.\d+"),
            ("Qt", freecad_probe.qt_version, r"6\.8\.\d+"),
            ("OCCT", freecad_probe.occt_version, r"7\.8\.\d+"),
        )
        incompatible = tuple(
            name
            for name, value, pattern in runtime_versions
            if re.fullmatch(pattern, value) is None
        )
        if incompatible:
            runtime_status, runtime_severity, runtime_summary = (
                CheckStatus.FAILED,
                Severity.ERROR,
                "One or more embedded FreeCAD runtime versions are unsupported or unknown.",
            )
        elif freecad_probe.freecad_version == SUPPORTED_FREECAD_VERSION:
            runtime_status, runtime_severity, runtime_summary = (
                CheckStatus.HEALTHY,
                Severity.INFO,
                "Embedded Python, Qt/PySide, and OCCT versions match the validated runtime family.",
            )
        else:
            runtime_status, runtime_severity, runtime_summary = (
                CheckStatus.WARNING,
                Severity.WARNING,
                "Embedded runtime versions are supported but this combination is not "
                "release-validated.",
            )
        checks.append(
            _result(
                CHECK_IDS[3],
                "FreeCAD runtime",
                runtime_status,
                runtime_severity,
                runtime_summary,
                observed=(
                    f"Python {freecad_probe.python_version}; "
                    f"Qt {freecad_probe.qt_version}; "
                    f"PySide {freecad_probe.pyside_version}; "
                    f"OCCT {freecad_probe.occt_version}"
                ),
                expected="Python 3.11.x; Qt/PySide 6.8.x; OCCT 7.8.x",
                evidence=tuple(f"unsupported={name}" for name in incompatible),
                remediation=None
                if runtime_status is CheckStatus.HEALTHY
                else "Use the validated FreeCAD 1.1.1 runtime for release evidence.",
                started_at=started,
                user_action=runtime_status is not CheckStatus.HEALTHY,
            )
        )

    started = time.perf_counter()
    addon = active.addon_observation(config)
    active_copies = [
        item
        for item in addon.discovery.copies
        if item.classification is AddonCopyClassification.ACTIVE_CANDIDATE
    ]
    if addon.active_path is None:
        checks.append(
            _result(
                CHECK_IDS[4],
                "OpenCADBridge add-on",
                CheckStatus.FAILED,
                Severity.ERROR,
                "Exactly one active OpenCADBridge installation was not found.",
                observed=f"active_candidates={len(active_copies)}",
                expected="One OpenCADBridge directory in a FreeCAD Mod root",
                remediation=(
                    "Install the bundled OpenCADBridge payload after backing up any ambiguous copy."
                ),
                started_at=started,
                user_action=True,
            )
        )
    else:
        checks.append(
            _result(
                CHECK_IDS[4],
                "OpenCADBridge add-on",
                CheckStatus.HEALTHY,
                Severity.INFO,
                "One active OpenCADBridge installation was found.",
                observed=addon.active_path.name,
                expected="OpenCADBridge",
                started_at=started,
            )
        )

    started = time.perf_counter()
    if addon.active_path is None:
        checks.append(
            _result(
                CHECK_IDS[5],
                "OpenCADBridge add-on",
                CheckStatus.BLOCKED,
                Severity.ERROR,
                "Add-on version and file parity could not be checked.",
                expected=f"bridge {SUPPORTED_BRIDGE_VERSION}; protocol {PROTOCOL_VERSION}",
                remediation="Resolve addon.discovery and retry.",
                started_at=started,
                user_action=True,
            )
        )
    else:
        addon_version_valid = (
            addon.bridge_version == SUPPORTED_BRIDGE_VERSION
            and addon.protocol_version == PROTOCOL_VERSION
        )
        checks.append(
            _result(
                CHECK_IDS[5],
                "OpenCADBridge add-on",
                CheckStatus.HEALTHY if addon_version_valid else CheckStatus.FAILED,
                Severity.INFO if addon_version_valid else Severity.ERROR,
                "Add-on version declarations are compatible."
                if addon_version_valid
                else "Add-on bridge or protocol version is incompatible.",
                observed=(
                    f"bridge={addon.bridge_version or 'unknown'}; "
                    f"protocol={addon.protocol_version or 'unknown'}"
                ),
                expected=f"bridge {SUPPORTED_BRIDGE_VERSION}; protocol {PROTOCOL_VERSION}",
                remediation=None
                if addon_version_valid
                else "Install the matching OpenCADBridge payload from the verified alpha bundle.",
                started_at=started,
                user_action=not addon_version_valid,
            )
        )

    started = time.perf_counter()
    if addon.active_path is None:
        checks.append(
            _result(
                CHECK_IDS[6],
                "OpenCADBridge add-on",
                CheckStatus.BLOCKED,
                Severity.ERROR,
                "Add-on file integrity could not be checked.",
                expected=f"{len(ADDON_REQUIRED_FILES)} required files with source parity",
                remediation="Resolve addon.discovery and retry.",
                started_at=started,
                user_action=True,
            )
        )
    else:
        addon_integrity_valid = not (
            addon.missing_files
            or addon.hash_mismatches
            or addon.unexpected_files
            or addon.unreadable
        )
        checks.append(
            _result(
                CHECK_IDS[6],
                "OpenCADBridge add-on",
                CheckStatus.HEALTHY if addon_integrity_valid else CheckStatus.FAILED,
                Severity.INFO if addon_integrity_valid else Severity.ERROR,
                "Required add-on files and source hashes are aligned."
                if addon_integrity_valid
                else "Add-on files are missing, unreadable, or differ from source.",
                observed=(
                    f"missing={len(addon.missing_files)}; "
                    f"mismatched={len(addon.hash_mismatches)}; "
                    f"unexpected={len(addon.unexpected_files)}; "
                    f"unreadable={str(addon.unreadable).lower()}"
                ),
                expected=f"{len(ADDON_REQUIRED_FILES)} required files with source parity",
                evidence=tuple(f"missing={item}" for item in addon.missing_files[:4])
                + tuple(f"hash_mismatch={item}" for item in addon.hash_mismatches[:2])
                + tuple(f"unexpected={item}" for item in addon.unexpected_files[:2]),
                remediation=None
                if addon_integrity_valid
                else (
                    "Reinstall the exact add-on payload from the verified alpha bundle "
                    "after making an external backup."
                ),
                started_at=started,
                user_action=not addon_integrity_valid,
            )
        )

    started = time.perf_counter()
    conflicts = [
        item
        for item in addon.discovery.copies
        if item.classification
        not in {AddonCopyClassification.ACTIVE_CANDIDATE, AddonCopyClassification.HARMLESS_BACKUP}
    ]
    duplicate_failed = any(
        item.classification
        in {
            AddonCopyClassification.DUPLICATE_ACTIVE,
            AddonCopyClassification.LEGACY_CANDIDATE,
            AddonCopyClassification.NESTED_DUPLICATE,
            AddonCopyClassification.UNSAFE_ALIAS,
        }
        for item in conflicts
    )
    duplicate_status = (
        CheckStatus.FAILED
        if duplicate_failed
        else (
            CheckStatus.WARNING if conflicts or addon.discovery.truncated else CheckStatus.HEALTHY
        )
    )
    checks.append(
        _result(
            CHECK_IDS[7],
            "OpenCADBridge add-on",
            duplicate_status,
            Severity.ERROR
            if duplicate_status is CheckStatus.FAILED
            else (Severity.WARNING if duplicate_status is CheckStatus.WARNING else Severity.INFO),
            "No conflicting add-on copies were detected."
            if duplicate_status is CheckStatus.HEALTHY
            else "Potentially conflicting or backup add-on copies require review.",
            observed=(
                f"conflicts={len(conflicts)}; truncated={str(addon.discovery.truncated).lower()}"
            ),
            expected="One active copy and no backup inside a FreeCAD load path",
            evidence=tuple(
                f"{item.relative_display}:{item.classification.value}" for item in conflicts[:8]
            ),
            remediation=None
            if duplicate_status is CheckStatus.HEALTHY
            else "Review the listed copies manually; do not delete an ambiguous directory blindly.",
            started_at=started,
            user_action=duplicate_status is not CheckStatus.HEALTHY,
        )
    )

    bridge = active.bridge_observation(config)
    started = time.perf_counter()
    checks.append(
        _result(
            CHECK_IDS[8],
            "OpenCADBridge process",
            CheckStatus.HEALTHY if bridge.endpoint_valid else CheckStatus.FAILED,
            Severity.INFO if bridge.endpoint_valid else Severity.CRITICAL,
            "Bridge endpoint is loopback-only and valid."
            if bridge.endpoint_valid
            else "Bridge endpoint configuration is invalid.",
            observed=f"{bridge.host}:{bridge.port if bridge.port is not None else 'invalid'}",
            expected=f"127.0.0.1:{DEFAULT_BRIDGE_PORT} or an explicit loopback development port",
            remediation=None
            if bridge.endpoint_valid
            else "Set OPENCAD_BRIDGE_HOST to 127.0.0.1 and choose a port from 1 through 65535.",
            started_at=started,
            user_action=not bridge.endpoint_valid,
        )
    )

    started = time.perf_counter()
    if not bridge.endpoint_valid:
        port_status, port_severity, port_summary = (
            CheckStatus.BLOCKED,
            Severity.ERROR,
            "Port state was not probed because the endpoint is invalid.",
        )
    elif not bridge.listener:
        port_status, port_severity, port_summary = (
            CheckStatus.WARNING,
            Severity.WARNING,
            "No listener is present at the configured bridge endpoint.",
        )
    elif bridge.connected or bridge.error_code in {
        BridgeErrorCode.AUTHENTICATION_FAILED.value,
        "CREDENTIAL_UNAVAILABLE",
    }:
        port_status, port_severity, port_summary = (
            CheckStatus.HEALTHY,
            Severity.INFO,
            "A listener consistent with OpenCADBridge is present.",
        )
    else:
        port_status, port_severity, port_summary = (
            CheckStatus.FAILED,
            Severity.ERROR,
            "The listener did not identify as a compatible OpenCADBridge.",
        )
    checks.append(
        _result(
            CHECK_IDS[9],
            "OpenCADBridge process",
            port_status,
            port_severity,
            port_summary,
            observed=f"listener={str(bridge.listener).lower()}",
            expected="Expected local OpenCADBridge listener",
            remediation="Start Bridge from the OpenCADBridge workbench."
            if not bridge.listener
            else (
                "Stop the unrelated listener or configure an isolated loopback port."
                if port_status is CheckStatus.FAILED
                else None
            ),
            started_at=started,
            retryable=not bridge.listener,
            user_action=port_status is not CheckStatus.HEALTHY,
        )
    )

    started = time.perf_counter()
    if bridge.connected:
        auth_status, auth_severity, auth_summary = (
            CheckStatus.HEALTHY,
            Severity.INFO,
            "Bridge authentication succeeded.",
        )
    elif bridge.error_code == BridgeErrorCode.AUTHENTICATION_FAILED.value:
        auth_status, auth_severity, auth_summary = (
            CheckStatus.FAILED,
            Severity.ERROR,
            "Bridge authentication failed.",
        )
    else:
        auth_status, auth_severity, auth_summary = (
            CheckStatus.BLOCKED,
            Severity.WARNING,
            "Bridge authentication could not be completed.",
        )
    checks.append(
        _result(
            CHECK_IDS[10],
            "OpenCADBridge process",
            auth_status,
            auth_severity,
            auth_summary,
            observed=bridge.error_code or ("authenticated" if bridge.connected else "unavailable"),
            expected="Authenticated read-only handshake",
            remediation=None
            if bridge.connected
            else (
                "Start the bridge and provide its ephemeral token only through "
                "OPENCAD_BRIDGE_TOKEN."
            ),
            started_at=started,
            retryable=True,
            user_action=not bridge.connected,
        )
    )

    started = time.perf_counter()
    if bridge.connected and bridge.protocol_version == PROTOCOL_VERSION:
        protocol_status, protocol_severity, protocol_summary = (
            CheckStatus.HEALTHY,
            Severity.INFO,
            "Bridge protocol version is compatible.",
        )
    elif bridge.connected:
        protocol_status, protocol_severity, protocol_summary = (
            CheckStatus.FAILED,
            Severity.ERROR,
            "Bridge protocol version is incompatible.",
        )
    else:
        protocol_status, protocol_severity, protocol_summary = (
            CheckStatus.BLOCKED,
            Severity.WARNING,
            "Bridge protocol version could not be confirmed.",
        )
    checks.append(
        _result(
            CHECK_IDS[11],
            "OpenCADBridge process",
            protocol_status,
            protocol_severity,
            protocol_summary,
            observed=bridge.protocol_version or "unknown",
            expected=PROTOCOL_VERSION,
            remediation=None
            if protocol_status is CheckStatus.HEALTHY
            else "Align the running bridge protocol with this CADForge alpha.",
            started_at=started,
            retryable=not bridge.connected,
            user_action=protocol_status is not CheckStatus.HEALTHY,
        )
    )

    started = time.perf_counter()
    if bridge.connected and bridge.bridge_version == SUPPORTED_BRIDGE_VERSION:
        bridge_version_status, bridge_version_severity, bridge_version_summary = (
            CheckStatus.HEALTHY,
            Severity.INFO,
            "Running bridge version is compatible.",
        )
    elif bridge.connected:
        bridge_version_status, bridge_version_severity, bridge_version_summary = (
            CheckStatus.FAILED,
            Severity.ERROR,
            "Running bridge version is incompatible.",
        )
    else:
        bridge_version_status, bridge_version_severity, bridge_version_summary = (
            CheckStatus.BLOCKED,
            Severity.WARNING,
            "Running bridge version could not be confirmed.",
        )
    checks.append(
        _result(
            CHECK_IDS[12],
            "OpenCADBridge process",
            bridge_version_status,
            bridge_version_severity,
            bridge_version_summary,
            observed=bridge.bridge_version or "unknown",
            expected=SUPPORTED_BRIDGE_VERSION,
            remediation=None
            if bridge_version_status is CheckStatus.HEALTHY
            else "Align the running OpenCADBridge version with this CADForge alpha.",
            started_at=started,
            retryable=not bridge.connected,
            user_action=bridge_version_status is not CheckStatus.HEALTHY,
        )
    )

    mcp_state = active.mcp_observation(config)
    started = time.perf_counter()
    package_ok = (
        mcp_state.distribution_version == __version__
        and mcp_state.python_version is not None
        and re.fullmatch(r"3\.11\.\d+", mcp_state.python_version) is not None
        and mcp_state.mcp_sdk_version is not None
        and re.fullmatch(r"1\.(?:28|29)(?:\.\d+)?", mcp_state.mcp_sdk_version) is not None
    )
    checks.append(
        _result(
            CHECK_IDS[13],
            "CADForge MCP package",
            CheckStatus.HEALTHY if package_ok else CheckStatus.FAILED,
            Severity.INFO if package_ok else Severity.ERROR,
            "The installed Python distribution version is aligned."
            if package_ok
            else "The CADForge Python distribution is missing or mismatched.",
            observed=(
                f"package={mcp_state.distribution_version or 'not installed'}; "
                f"Python={mcp_state.python_version or 'unknown'}; "
                f"MCP={mcp_state.mcp_sdk_version or 'unknown'}"
            ),
            expected=f"package {__version__}; Python >=3.11,<3.12; MCP >=1.28,<1.30",
            evidence=(f"editable={str(mcp_state.editable).lower()}",),
            remediation=None
            if package_ok
            else (
                "Install the wheel from the verified alpha bundle into the intended "
                "Python 3.11 environment."
            ),
            started_at=started,
            user_action=not package_ok,
        )
    )

    started = time.perf_counter()
    entry_ok = mcp_state.entrypoint_valid and mcp_state.executable_present
    checks.append(
        _result(
            CHECK_IDS[14],
            "CADForge MCP package",
            CheckStatus.HEALTHY if entry_ok else CheckStatus.FAILED,
            Severity.INFO if entry_ok else Severity.ERROR,
            "MCP and doctor console entry points are installed."
            if entry_ok
            else "A required console entry point is missing or incorrect.",
            observed=(
                f"metadata={str(mcp_state.entrypoint_valid).lower()}; "
                f"executable={str(mcp_state.executable_present).lower()}"
            ),
            expected="opencad-mcp and cadforge entry points",
            remediation=None
            if entry_ok
            else "Reinstall the matching wheel in the active environment.",
            started_at=started,
            user_action=not entry_ok,
        )
    )

    started = time.perf_counter()
    startup_ok = mcp_state.initialized and mcp_state.clean_shutdown and mcp_state.error is None
    checks.append(
        _result(
            CHECK_IDS[15],
            "CADForge MCP server",
            CheckStatus.HEALTHY if startup_ok else CheckStatus.FAILED,
            Severity.INFO if startup_ok else Severity.ERROR,
            "MCP startup, initialization, and clean shutdown succeeded."
            if startup_ok
            else "MCP startup, initialization, or clean shutdown failed.",
            observed=(
                f"initialized={str(mcp_state.initialized).lower()}; "
                f"shutdown={str(mcp_state.clean_shutdown).lower()}; "
                f"error={mcp_state.error or 'none'}"
            ),
            expected="initialized=true; shutdown=true; error=none",
            remediation=None
            if startup_ok
            else (
                "Run opencad-mcp from the installed environment and inspect stderr; "
                "stdout must remain MCP-only."
            ),
            started_at=started,
            retryable=True,
            user_action=not startup_ok,
        )
    )

    started = time.perf_counter()
    discovery_ok = startup_ok and mcp_state.tools == PUBLIC_TOOL_NAMES
    checks.append(
        _result(
            CHECK_IDS[16],
            "CADForge MCP server",
            CheckStatus.HEALTHY if discovery_ok else CheckStatus.FAILED,
            Severity.INFO if discovery_ok else Severity.ERROR,
            "The exact six-tool MCP surface was discovered."
            if discovery_ok
            else "MCP tool discovery differs from the frozen public surface.",
            observed=",".join(mcp_state.tools) or "none",
            expected=",".join(PUBLIC_TOOL_NAMES),
            remediation=None
            if discovery_ok
            else "Reinstall the matching package and inspect the MCP tool catalogue.",
            started_at=started,
            retryable=True,
            user_action=not discovery_ok,
        )
    )

    bundle = active.bundle_observation(config)
    started = time.perf_counter()
    alignment_failures: list[str] = []
    if mcp_state.distribution_version != __version__:
        alignment_failures.append("distribution")
    if addon.bridge_version is not None and addon.bridge_version != SUPPORTED_BRIDGE_VERSION:
        alignment_failures.append("add-on bridge")
    if addon.protocol_version is not None and addon.protocol_version != PROTOCOL_VERSION:
        alignment_failures.append("add-on protocol")
    if bridge.connected and bridge.bridge_version != SUPPORTED_BRIDGE_VERSION:
        alignment_failures.append("running bridge")
    if bridge.connected and (bridge.capabilities.count("targeted_object_inspection") != 1):
        alignment_failures.append("targeted inspection capability")
    if bundle.applicable and (not bundle.valid or bundle.version != __version__):
        alignment_failures.append("bundle")
    repository_commit = _repository_commit(config.repository_root)
    if bundle.valid and repository_commit is not None and bundle.source_commit != repository_commit:
        alignment_failures.append("bundle source commit")
    bundle_commit_matches = repository_commit is None or bundle.source_commit == repository_commit
    if alignment_failures:
        alignment_status, alignment_severity, alignment_summary = (
            CheckStatus.FAILED,
            Severity.ERROR,
            "One or more installed, staged, or running components are incompatible.",
        )
    elif mcp_state.editable or not bridge.connected or bundle.source_dirty is True:
        alignment_status, alignment_severity, alignment_summary = (
            CheckStatus.WARNING,
            Severity.WARNING,
            (
                "Known components align, but development or unavailable runtime state "
                "prevents an exact release match."
            ),
        )
    else:
        alignment_status, alignment_severity, alignment_summary = (
            CheckStatus.HEALTHY,
            Severity.INFO,
            "Source, installed package, add-on, bridge, and protocol are aligned.",
        )
    checks.append(
        _result(
            CHECK_IDS[17],
            "CADForge installation",
            alignment_status,
            alignment_severity,
            alignment_summary,
            observed=(
                f"product={__version__}; bridge={addon.bridge_version or 'unknown'}; "
                f"protocol={addon.protocol_version or 'unknown'}; "
                f"targeted_capability="
                f"{str(bridge.capabilities.count('targeted_object_inspection') == 1).lower()}; "
                f"editable={str(mcp_state.editable).lower()}; "
                f"bundle_commit_match="
                f"{str(bundle_commit_matches).lower()}; "
                f"bundle_dirty={str(bundle.source_dirty).lower()}; "
                f"mismatches={','.join(alignment_failures) or 'none'}"
            ),
            expected=(
                f"product {__version__}; bridge {SUPPORTED_BRIDGE_VERSION}; "
                f"protocol {PROTOCOL_VERSION}; targeted_object_inspection"
            ),
            remediation=None
            if alignment_status is CheckStatus.HEALTHY
            else (
                "Use one verified alpha bundle and rerun doctor from the target "
                "non-editable environment."
            ),
            started_at=started,
            user_action=alignment_status is not CheckStatus.HEALTHY,
        )
    )

    started = time.perf_counter()
    if not bundle.applicable:
        bundle_status, bundle_severity, bundle_summary = (
            CheckStatus.NOT_APPLICABLE,
            Severity.INFO,
            "No alpha-bundle manifest was selected or found.",
        )
    elif bundle.valid:
        bundle_status, bundle_severity, bundle_summary = (
            CheckStatus.HEALTHY,
            Severity.INFO,
            "Alpha-bundle component sizes and SHA-256 hashes are valid.",
        )
    else:
        bundle_status, bundle_severity, bundle_summary = (
            CheckStatus.FAILED,
            Severity.ERROR,
            "Alpha-bundle integrity validation failed.",
        )
    checks.append(
        _result(
            CHECK_IDS[18],
            "CADForge alpha bundle",
            bundle_status,
            bundle_severity,
            bundle_summary,
            observed=bundle.error or (bundle.version if bundle.valid else "not applicable"),
            expected=f"CADForge alpha {__version__} strict manifest and component hashes",
            remediation=None
            if bundle_status in {CheckStatus.HEALTHY, CheckStatus.NOT_APPLICABLE}
            else (
                "Download or rebuild the bundle and verify its adjacent SHA-256 "
                "checksum before installation."
            ),
            started_at=started,
            user_action=bundle_status is CheckStatus.FAILED,
        )
    )

    timestamp = now or datetime.now(UTC)
    identifier = run_id or "doc_" + uuid.uuid4().hex[:24]
    return DoctorReport.from_results(run_id=identifier, generated_at=timestamp, results=checks)
