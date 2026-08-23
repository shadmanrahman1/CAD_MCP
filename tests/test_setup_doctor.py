from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from opencad_mcp.cli import main
from opencad_mcp.public_contract import PUBLIC_TOOL_NAMES
from opencad_mcp.setup.discovery import (
    AddonCopy,
    AddonDiscovery,
    CandidateSource,
    FreeCADCandidate,
    FreeCADDiscovery,
    FreeCADProbe,
)
from opencad_mcp.setup.doctor import (
    AddonObservation,
    BridgeObservation,
    BundleObservation,
    DoctorConfig,
    McpObservation,
    _parse_mcp_probe,
    _safe_process_environment,
    run_doctor,
)
from opencad_mcp.setup.installer import AddonCopyClassification
from opencad_mcp.setup.models import CheckStatus, ExitCode


class FakeProvider:
    def __init__(self, tmp_path: Path) -> None:
        executable = tmp_path / "FreeCADCmd.exe"
        executable.write_bytes(b"MZ")
        active = tmp_path / "Mod" / "OpenCADBridge"
        active.mkdir(parents=True)
        self.platform = "Windows-11-64-bit"
        self.discovery = FreeCADDiscovery(
            candidates=(FreeCADCandidate(executable, CandidateSource.EXPLICIT, "high"),),
            selected=FreeCADCandidate(executable, CandidateSource.EXPLICIT, "high"),
            truncated=False,
        )
        self.probe = FreeCADProbe(
            freecad_version="1.1.1",
            build_id="fixture",
            python_version="3.11.14",
            pyside_version="6.8.3",
            qt_version="6.8.3",
            occt_version="7.8.1",
        )
        addon_discovery = AddonDiscovery(
            copies=(
                AddonCopy(
                    path=active,
                    relative_display="OpenCADBridge",
                    classification=AddonCopyClassification.ACTIVE_CANDIDATE,
                    reparse_point=False,
                ),
            ),
            truncated=False,
        )
        self.addon = AddonObservation(
            addon_discovery,
            active,
            "0.1.0",
            "0.1",
            (),
            (),
        )
        self.bridge = BridgeObservation(
            host="127.0.0.1",
            port=9787,
            endpoint_valid=True,
            listener=True,
            connected=True,
            protocol_version="0.1",
            bridge_version="0.1.0",
            freecad_version="1.1.1",
            python_version="3.11.14",
            occt_version="7.8.1",
            capabilities=("health", "document_read", "targeted_object_inspection"),
        )
        self.mcp = McpObservation(
            distribution_version="0.8.0",
            editable=False,
            entrypoint_valid=True,
            executable_present=True,
            tools=PUBLIC_TOOL_NAMES,
            initialized=True,
            clean_shutdown=True,
            python_version="3.11.14",
            mcp_sdk_version="1.28.1",
        )
        self.bundle = BundleObservation(
            applicable=True,
            valid=True,
            version="0.8.0",
            source_commit="1" * 40,
        )

    def platform_name(self) -> str:
        return self.platform

    def freecad_discovery(self, config: DoctorConfig) -> FreeCADDiscovery:
        _ = config
        return self.discovery

    def freecad_probe(self, path: Path, timeout_seconds: float) -> FreeCADProbe:
        _ = (path, timeout_seconds)
        return self.probe

    def addon_observation(self, config: DoctorConfig) -> AddonObservation:
        _ = config
        return self.addon

    def bridge_observation(self, config: DoctorConfig) -> BridgeObservation:
        _ = config
        return self.bridge

    def mcp_observation(self, config: DoctorConfig) -> McpObservation:
        _ = config
        return self.mcp

    def bundle_observation(self, config: DoctorConfig) -> BundleObservation:
        _ = config
        return self.bundle


def check(report, check_id: str):  # type: ignore[no-untyped-def]
    return next(item for item in report.checks if item.check_id == check_id)


def test_all_healthy_observations_produce_usable_report(tmp_path: Path) -> None:
    report = run_doctor(
        DoctorConfig(repository_root=tmp_path),
        provider=FakeProvider(tmp_path),
        now=None,
        run_id="doc_0123456789abcdef",
    )
    assert tuple(item.check_id for item in report.checks) == (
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
        "versions.alignment",
        "bundle.integrity",
    )
    assert all(item.status is CheckStatus.HEALTHY for item in report.checks)
    assert report.exit_code() is ExitCode.USABLE


def test_bridge_stopped_is_warning_plus_blocked_without_false_failure(tmp_path: Path) -> None:
    provider = FakeProvider(tmp_path)
    provider.bridge = replace(provider.bridge, listener=False, connected=False)
    report = run_doctor(DoctorConfig(), provider=provider, run_id="doc_0123456789abcdef")
    assert check(report, "bridge.port").status is CheckStatus.WARNING
    assert check(report, "bridge.authentication").status is CheckStatus.BLOCKED
    assert check(report, "bridge.protocol").status is CheckStatus.BLOCKED
    assert check(report, "bridge.version").status is CheckStatus.BLOCKED
    assert report.exit_code() is ExitCode.NOT_USABLE


def test_wrong_credential_is_sanitized_and_failed(tmp_path: Path) -> None:
    provider = FakeProvider(tmp_path)
    provider.bridge = replace(
        provider.bridge,
        connected=False,
        error_code="AUTHENTICATION_FAILED",
        protocol_version=None,
        bridge_version=None,
    )
    report = run_doctor(DoctorConfig(), provider=provider, run_id="doc_0123456789abcdef")
    auth = check(report, "bridge.authentication")
    assert auth.status is CheckStatus.FAILED
    assert "token" not in (auth.observed or "").casefold()


def test_protocol_and_bridge_mismatch_fail_compatibility(tmp_path: Path) -> None:
    provider = FakeProvider(tmp_path)
    provider.bridge = replace(provider.bridge, protocol_version="9", bridge_version="9.0")
    report = run_doctor(DoctorConfig(), provider=provider, run_id="doc_0123456789abcdef")
    assert check(report, "bridge.protocol").status is CheckStatus.FAILED
    assert check(report, "bridge.version").status is CheckStatus.FAILED
    assert check(report, "versions.alignment").status is CheckStatus.FAILED


def test_duplicate_active_addon_and_hash_mismatch_fail(tmp_path: Path) -> None:
    provider = FakeProvider(tmp_path)
    duplicate = AddonCopy(
        path=tmp_path / "Mod" / "opencadbridge",
        relative_display="opencadbridge",
        classification=AddonCopyClassification.DUPLICATE_ACTIVE,
        reparse_point=False,
    )
    provider.addon = replace(
        provider.addon,
        discovery=AddonDiscovery(provider.addon.discovery.copies + (duplicate,), False),
        hash_mismatches=("bridge_server.py",),
    )
    report = run_doctor(DoctorConfig(), provider=provider, run_id="doc_0123456789abcdef")
    assert check(report, "addon.integrity").status is CheckStatus.FAILED
    assert check(report, "addon.duplicates").status is CheckStatus.FAILED


def test_unexpected_addon_python_file_fails_integrity(tmp_path: Path) -> None:
    provider = FakeProvider(tmp_path)
    provider.addon = replace(provider.addon, unexpected_files=("unexpected.py",))
    report = run_doctor(DoctorConfig(), provider=provider, run_id="doc_0123456789abcdef")
    integrity = check(report, "addon.integrity")
    assert integrity.status is CheckStatus.FAILED
    assert "unexpected=unexpected.py" in integrity.evidence


def test_editable_install_is_warning_not_mismatch(tmp_path: Path) -> None:
    provider = FakeProvider(tmp_path)
    provider.mcp = replace(provider.mcp, editable=True)
    report = run_doctor(DoctorConfig(), provider=provider, run_id="doc_0123456789abcdef")
    alignment = check(report, "versions.alignment")
    assert alignment.status is CheckStatus.WARNING
    assert "editable=true" in (alignment.observed or "")


def test_old_same_version_bridge_without_targeted_capability_fails_alignment(
    tmp_path: Path,
) -> None:
    provider = FakeProvider(tmp_path)
    provider.bridge = replace(
        provider.bridge,
        capabilities=("health", "document_read"),
    )

    report = run_doctor(
        DoctorConfig(repository_root=tmp_path),
        provider=provider,
        run_id="doc_0123456789abcdef",
    )

    assert len(report.checks) == 19
    alignment = check(report, "versions.alignment")
    assert alignment.status is CheckStatus.FAILED
    assert alignment.observed is not None
    assert "targeted inspection capability" in alignment.observed


@pytest.mark.parametrize(
    ("python_version", "mcp_sdk_version"),
    [("3.12.0", "1.28.1"), ("3.11.14", "2.0.0"), (None, "1.28.1")],
)
def test_package_check_rejects_unsupported_python_or_mcp_sdk(
    tmp_path: Path,
    python_version: str | None,
    mcp_sdk_version: str,
) -> None:
    provider = FakeProvider(tmp_path)
    provider.mcp = replace(
        provider.mcp,
        python_version=python_version,
        mcp_sdk_version=mcp_sdk_version,
    )
    report = run_doctor(DoctorConfig(), provider=provider, run_id="doc_0123456789abcdef")
    assert check(report, "mcp.package").status is CheckStatus.FAILED


def test_bundle_source_commit_mismatch_fails_alignment(tmp_path: Path) -> None:
    provider = FakeProvider(tmp_path)
    git_directory = tmp_path / ".git"
    git_directory.mkdir()
    (git_directory / "HEAD").write_text("2" * 40 + "\n", encoding="ascii")
    report = run_doctor(
        DoctorConfig(repository_root=tmp_path),
        provider=provider,
        run_id="doc_0123456789abcdef",
    )
    alignment = check(report, "versions.alignment")
    assert alignment.status is CheckStatus.FAILED
    assert "bundle source commit" in (alignment.observed or "")


def test_cli_json_stdout_is_clean_and_strict_changes_warning_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    provider = FakeProvider(tmp_path)
    provider.mcp = replace(provider.mcp, editable=True)

    def runner(config: DoctorConfig):  # type: ignore[no-untyped-def]
        return run_doctor(config, provider=provider, run_id="doc_0123456789abcdef")

    exit_code = main(["doctor", "--format", "json", "--strict"], runner=runner)
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert exit_code == ExitCode.NOT_USABLE
    assert payload["schema"] == "cadforge.doctor/0.8.0"
    assert captured.err == ""


@pytest.mark.parametrize(
    "arguments",
    [
        ["doctor", "--unknown"],
        ["doctor", "--format", "yaml"],
        ["doctor", "--timeout", "0"],
        ["doctor", "--timeout", "100"],
        ["unknown"],
    ],
)
def test_cli_usage_errors_are_stable(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(arguments) == ExitCode.USAGE_ERROR
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage error" in captured.err
    assert "Traceback" not in captured.err


def test_cli_internal_error_json_is_sanitized(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(_config: DoctorConfig):
        raise ValueError("secret-bearing detail")

    assert main(["doctor", "--format", "json"], runner=fail) == ExitCode.INTERNAL_ERROR
    captured = capsys.readouterr()
    assert json.loads(captured.out)["error"] == "internal_failure"
    assert "secret-bearing" not in captured.out + captured.err
    assert "Traceback" not in captured.out + captured.err


@pytest.mark.parametrize(
    "stdout",
    [
        'CADFORGE_MCP_PROBE={"tools":[],"tools":["evil"]}\n',
        'CADFORGE_MCP_PROBE={"tools":[{}],"initialized":true,"clean_shutdown":true}\n',
        'CADFORGE_MCP_PROBE={"tools":[],"initialized":true,"clean_shutdown":true,"extra":1}\n',
        'CADFORGE_MCP_PROBE={"tools":[],"initialized":"yes","clean_shutdown":true}\n',
        "CADFORGE_MCP_PROBE=" + "x" * 9000,
        "not-prefixed-json",
    ],
)
def test_mcp_probe_parser_rejects_duplicate_nontext_oversized_or_missing_output(
    stdout: str,
) -> None:
    with pytest.raises((ValueError, json.JSONDecodeError)):
        _parse_mcp_probe(stdout)


def test_probe_environment_uses_allowlist_and_drops_credentials() -> None:
    environment = _safe_process_environment(
        {
            "SystemRoot": "Windows",
            "PATH": "tools",
            "OPENCAD_BRIDGE_TOKEN": "must-not-pass",
            "UNRELATED_SECRET": "must-not-pass",
        }
    )
    assert environment == {"SystemRoot": "Windows", "PATH": "tools"}


def test_cli_equals_json_mode_keeps_internal_failure_stdout_valid_json(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(_config: DoctorConfig):
        raise RuntimeError("private detail")

    assert main(["doctor", "--format=json"], runner=fail) == ExitCode.INTERNAL_ERROR
    captured = capsys.readouterr()
    assert json.loads(captured.out)["error"] == "internal_failure"
    assert "private detail" not in captured.out + captured.err
