"""Regression: gate-depth recording against realistic upstream validate payloads."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any


def _validator_backend() -> Any:
    path = Path("packages/generation/opencad_generation/backend.py")
    spec = importlib.util.spec_from_file_location("gen_backend", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _payload(mesh_check: str, warnings: list[str]) -> str:
    report = {
        "object": "table",
        "passes_gate": True,
        "checks": {"solid_valid": True, "mesh_check": mesh_check},
        "mesh_check": mesh_check,
        "warnings": warnings,
    }
    return f"Validity gate: PASS\n{json.dumps(report)}"


def test_shallow_mesh_gate_is_visible_in_summary() -> None:
    module = _validator_backend()

    class ControllerStub:
        def call_tool(self, name: str, arguments: dict, *, timeout_s: float) -> str:
            return _payload("skipped", ["Mesh checks were skipped; geometry may be non-manifold"])

    backend = object.__new__(module.Build123dMcpBackend)
    backend._controller = ControllerStub()
    backend._config = SimpleNamespace(request_timeout_s=1)

    valid, note = backend.validate_part("table")
    assert valid is True
    assert "gate_passes_gate=true" in note
    assert "mesh_check=skipped" in note
    assert "warnings=" in note


def test_exact_gate_reports_no_skip_markers() -> None:
    module = _validator_backend()

    class ControllerStub:
        def call_tool(self, name: str, arguments: dict, *, timeout_s: float) -> str:
            return _payload("exact", [])

    backend = object.__new__(module.Build123dMcpBackend)
    backend._controller = ControllerStub()
    backend._config = SimpleNamespace(request_timeout_s=1)

    valid, note = backend.validate_part("table")
    assert valid is True
    assert "mesh_check=exact" in note
    assert "skipped=" not in note
