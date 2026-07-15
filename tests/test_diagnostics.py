from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

POWERSHELL = shutil.which("powershell") or "powershell"


def metadata_payload(
    *,
    freecad_version: object = "1.0.2",
    freecad_python_version: object = "3.11.15",
    occt_version: object = "7.8.1",
    omit: tuple[str, ...] = (),
) -> str:
    payload = {
        "freecad_python_version": freecad_python_version,
        "freecad_version": freecad_version,
        "occt_version": occt_version,
    }
    for key in omit:
        del payload[key]
    return json.dumps(payload, separators=(",", ":"))


def command_script(output: str, exit_code: int = 0) -> str:
    script = f"@echo off\r\necho {output}\r\n"
    if exit_code:
        script += f"exit /b {exit_code}\r\n"
    return script


SUCCESS_PROBE_SCRIPT = command_script(metadata_payload())


def run_diagnostics(
    tmp_path: Path,
    script: str | None = None,
    extra_env: dict[str, str] | None = None,
    *,
    include_fake_freecad: bool = True,
):
    env = os.environ.copy()
    if include_fake_freecad:
        assert script is not None
        fake_dir = tmp_path / "fake FreeCAD bin"
        fake_dir.mkdir()
        fake = fake_dir / "FreeCADCmd.cmd"
        fake.write_text(script, encoding="utf-8")
        env["PATH"] = str(fake_dir) + os.pathsep + env["PATH"]
    else:
        empty_path = tmp_path / "empty path"
        empty_path.mkdir()
        path_parts = [str(empty_path)]
        uv = shutil.which("uv")
        if uv:
            path_parts.append(str(Path(uv).parent))
        env["PATH"] = os.pathsep.join(path_parts)
        for env_name in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            root = tmp_path / env_name.replace("(", "_").replace(")", "")
            root.mkdir()
            env[env_name] = str(root)
    if extra_env:
        env.update(extra_env)

    return subprocess.run(
        [
            POWERSHELL,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            ".\\scripts\\diagnose-environment.ps1",
        ],
        cwd=Path.cwd(),
        env=env,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )


def diagnostics_payload(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def assert_invalid_metadata(payload: dict[str, object]) -> None:
    assert payload["freecad_candidate_found"] is True
    assert payload["freecad_detected"] is False
    assert payload["freecad_probe_status"] == "invalid_metadata"
    assert payload["freecad_path"]
    assert payload["freecad_version"] is None
    assert payload["freecad_python_version"] is None
    assert payload["occt_version"] is None


def test_diagnostics_freecad_probe_success_returns_validated_json(tmp_path) -> None:
    result = run_diagnostics(tmp_path, SUCCESS_PROBE_SCRIPT)

    payload = diagnostics_payload(result)
    assert payload["freecad_candidate_found"] is True
    assert payload["freecad_detected"] is True
    assert payload["freecad_probe_status"] == "success"
    assert "fake FreeCAD bin" in str(payload["freecad_path"])
    assert payload["freecad_version"] == "1.0.2"
    assert payload["freecad_python_version"] == "3.11.15"
    assert payload["occt_version"] == "7.8.1"


@pytest.mark.parametrize(
    "payload",
    [
        metadata_payload(freecad_version="unknown"),
        metadata_payload(freecad_python_version="unknown"),
        metadata_payload(occt_version="unknown"),
        metadata_payload(freecad_version=""),
        metadata_payload(freecad_version="   "),
        metadata_payload(omit=("freecad_version",)),
        metadata_payload(freecad_version=["1", "0", "2"]),
        metadata_payload(freecad_version="1.beta.2"),
        metadata_payload(freecad_version=None),
        metadata_payload(freecad_version="not available"),
    ],
)
def test_diagnostics_invalid_metadata_is_not_detected(tmp_path, payload: str) -> None:
    result = run_diagnostics(tmp_path, command_script(payload))

    assert_invalid_metadata(diagnostics_payload(result))


@pytest.mark.parametrize("payload", ["[1,2]", "123", "null", '"text"', "not-json"])
def test_diagnostics_invalid_probe_output_is_not_detected(tmp_path, payload: str) -> None:
    result = run_diagnostics(tmp_path, command_script(payload))

    parsed = diagnostics_payload(result)
    assert parsed["freecad_candidate_found"] is True
    assert parsed["freecad_detected"] is False
    assert parsed["freecad_probe_status"] == "invalid_output"
    assert parsed["freecad_path"]
    assert parsed["freecad_version"] is None
    assert parsed["freecad_python_version"] is None
    assert parsed["occt_version"] is None


def test_diagnostics_freecad_probe_timeout_returns_json(tmp_path) -> None:
    result = run_diagnostics(
        tmp_path,
        "@echo off\r\nping -n 5 127.0.0.1 >nul\r\n",
        {"OPENCAD_FREECAD_PROBE_TIMEOUT_SECONDS": "1"},
    )

    payload = diagnostics_payload(result)
    assert payload["freecad_candidate_found"] is True
    assert payload["freecad_detected"] is False
    assert payload["freecad_probe_status"] == "timeout"
    assert payload["freecad_version"] is None


def test_diagnostics_nonzero_probe_returns_json(tmp_path) -> None:
    result = run_diagnostics(tmp_path, command_script("nope", exit_code=7))

    payload = diagnostics_payload(result)
    assert payload["freecad_candidate_found"] is True
    assert payload["freecad_detected"] is False
    assert payload["freecad_probe_status"] == "probe_failed"


def test_diagnostics_freecad_executable_not_found_returns_json(tmp_path) -> None:
    result = run_diagnostics(
        tmp_path,
        extra_env={"OPENCAD_SKIP_FREECAD_REGISTRY_DISCOVERY": "1"},
        include_fake_freecad=False,
    )

    payload = diagnostics_payload(result)
    assert payload["freecad_candidate_found"] is False
    assert payload["freecad_detected"] is False
    assert payload["freecad_probe_status"] == "not_found"
    assert payload["freecad_path"] is None
    assert payload["freecad_version"] is None
    assert payload["freecad_python_version"] is None
    assert payload["occt_version"] is None


def test_diagnostics_invalid_timeout_env_still_returns_json(tmp_path) -> None:
    result = run_diagnostics(
        tmp_path,
        SUCCESS_PROBE_SCRIPT,
        {"OPENCAD_FREECAD_PROBE_TIMEOUT_SECONDS": "abc"},
    )

    payload = diagnostics_payload(result)
    assert payload["freecad_detected"] is True
    assert payload["freecad_probe_status"] == "success"


def test_start_freecad_dev_rejects_directory_path(tmp_path) -> None:
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            ".\\scripts\\start-freecad-dev.ps1",
            "-FreeCadPath",
            str(tmp_path),
        ],
        cwd=Path.cwd(),
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )

    assert result.returncode != 0
    assert "FreeCAD.exe" in result.stderr
