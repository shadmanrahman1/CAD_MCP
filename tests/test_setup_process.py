from __future__ import annotations

import sys
from pathlib import Path

import pytest
from opencad_mcp.setup.process import run_bounded_process


def test_bounded_process_captures_clean_stdout_and_stderr(tmp_path: Path) -> None:
    result = run_bounded_process(
        (
            sys.executable,
            "-c",
            "import sys; print('out'); print('err', file=sys.stderr)",
        ),
        timeout_seconds=2,
        cwd=tmp_path,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "out"
    assert result.stderr.strip() == "err"
    assert result.timed_out is False
    assert result.output_truncated is False


def test_bounded_process_kills_timeout(tmp_path: Path) -> None:
    result = run_bounded_process(
        (sys.executable, "-c", "import time; time.sleep(5)"),
        timeout_seconds=0.1,
        cwd=tmp_path,
    )
    assert result.timed_out is True
    assert result.returncode != 0


def test_bounded_process_kills_oversized_output(tmp_path: Path) -> None:
    result = run_bounded_process(
        (sys.executable, "-c", "print('x' * 10000)"),
        timeout_seconds=2,
        cwd=tmp_path,
        max_output_bytes=1024,
    )
    assert result.output_truncated is True
    assert len(result.stdout.encode("utf-8")) <= 1024


@pytest.mark.parametrize(
    ("arguments", "timeout"),
    [
        ((), 1),
        (("x",) * 17, 1),
        (("",), 1),
        (("x",), 0.01),
        (("x",), 31),
    ],
)
def test_bounded_process_rejects_invalid_contract(
    arguments: tuple[str, ...], timeout: float
) -> None:
    with pytest.raises(ValueError):
        run_bounded_process(arguments, timeout_seconds=timeout)


def test_bounded_process_allows_an_explicit_higher_argument_bound(tmp_path: Path) -> None:
    result = run_bounded_process(
        (sys.executable, "-c", "print('ok')", *("value" for _index in range(14))),
        timeout_seconds=2,
        cwd=tmp_path,
        max_arguments=20,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "ok"


def test_autonomous_runtime_controller_uses_shared_lifecycle_and_owned_cleanup() -> None:
    repository = Path(__file__).resolve().parents[1]
    bootstrap = (repository / "scripts" / "freecad_006f1_runtime_bootstrap.py").read_text(
        encoding="utf-8"
    )
    controller = (repository / "scripts" / "run_006f1_runtime_controller.ps1").read_text(
        encoding="utf-8"
    )

    assert "start_bridge_from_environment()" in bootstrap
    assert "stop_bridge()" in bootstrap
    assert "QTimer" in bootstrap
    assert "Gui.runCommand" not in bootstrap
    assert "pyautogui" not in bootstrap.casefold()
    assert "cadforge-006f1-" in controller
    assert "ProcessWindowStyle]::Hidden" in controller
    assert "Stop-Process -Id $OwnedProcess.Id" in controller
    assert "Remove-ValidatedRuntimeRoot" in controller
    assert "OPENCAD_BRIDGE_TOKEN" in controller
    assert "Set-Content -LiteralPath $CleanupEvidenceOutput" not in controller
    assert "--output $EvidenceOutput" in controller


def test_006g_controller_installs_reviewed_payload_and_owns_runtime_cleanup() -> None:
    repository = Path(__file__).resolve().parents[1]
    bootstrap = (repository / "scripts" / "freecad_006g_runtime_bootstrap.py").read_text(
        encoding="utf-8"
    )
    controller = (repository / "scripts" / "run_006g_runtime_controller.ps1").read_text(
        encoding="utf-8"
    )

    assert 'action == "empty"' in bootstrap
    assert 'action == "populate"' in bootstrap
    assert 'action == "delete"' in bootstrap
    assert 'action == "recreate"' in bootstrap
    assert "start_bridge_from_environment()" in bootstrap
    assert "stop_bridge()" in bootstrap
    assert "document.recompute()" in bootstrap
    assert "_create_gui_modified_state_reader(FreeCADGui)" in bootstrap
    assert "document.isModified()" not in bootstrap
    assert 'body.newObject("Sketcher::SketchObject", "Sketch")' in bootstrap
    assert 'body.newObject("PartDesign::Pad", "Pad")' in bootstrap
    assert 'document.addObject("Part::Feature", "Unsupported")' in bootstrap
    assert 'document.addObject("App::Feature", "Unsupported")' not in bootstrap
    assert "len(self.events) >= 32" in bootstrap
    assert '"exact_proxy": object_proxy is self._target' in bootstrap
    assert "repr(" not in bootstrap
    assert "document.recompute()" not in (
        repository / "apps" / "freecad_addon" / "OpenCADBridge" / "targeted_object_adapter.py"
    ).read_text(encoding="utf-8")
    assert "Get-Process -Name FreeCAD" in controller
    assert "Duplicate OpenCADBridge" in controller
    assert "Move-Item -LiteralPath $InstalledRoot" in controller
    assert "Get-TreeDigest -Root $StagedRoot" in controller
    assert "ProcessWindowStyle]::Hidden" in controller
    assert "Stop-Process -Id $OwnedProcess.Id" in controller
    assert "Remove-ValidatedRuntimeRoot" in controller
    assert "OPENCAD_BRIDGE_TOKEN" in controller
    assert "Write-Output $env:OPENCAD_BRIDGE_TOKEN" not in controller
    assert "--allow-pending" not in controller
    assert 'sequence = 8; action = "shutdown"' in controller
