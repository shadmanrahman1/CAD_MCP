"""Real sidecar integration: runs only when CADFORGE_GENERATION_SIDECAR_EXE is set."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes.bracket import build_source as bracket_source
from opencad_generation.recipes.bracket import default_parameters as bracket_defaults
from opencad_generation.service import GenerationService, sidecar_config_for

_SIDECAR = os.environ.get("CADFORGE_GENERATION_SIDECAR_EXE", "")

pytestmark = pytest.mark.skipif(
    not _SIDECAR,
    reason="real integration requires CADFORGE_GENERATION_SIDECAR_EXE",
)


def _table_spec() -> dict:
    parameters = [
        {
            "name": name,
            "description": name,
            "minimum": minimum,
            "maximum": maximum,
            "default": default,
        }
        for name, minimum, maximum, default in (
            ("length", 400.0, 2400.0, 1200.0),
            ("width", 300.0, 1200.0, 700.0),
            ("height", 500.0, 900.0, 750.0),
            ("top_thickness", 15.0, 60.0, 30.0),
            ("leg_width", 30.0, 120.0, 60.0),
            ("leg_depth", 30.0, 120.0, 60.0),
            ("leg_inset_x", 20.0, 200.0, 50.0),
            ("leg_inset_y", 20.0, 150.0, 50.0),
        )
    ]
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "kitchen-table-01",
        "units": "mm",
        "family": "table",
        "description": "Rectangular table with four inset square legs",
        "parameters": parameters,
        "components": [
            {
                "component_id": "tabletop",
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": ["length"],
            },
            {
                "component_id": "legs",
                "kind": "rectangular_post",
                "quantity": 4,
                "parameter_refs": [],
            },
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "length_mm": 1200.0,
                "width_mm": 700.0,
                "height_mm": 750.0,
            },
            {"assertion": "wall_thickness", "thickness_mm": 30.0},
            {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def _bracket_spec(spacing_mm: float) -> dict:
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "bracket-bench",
        "units": "mm",
        "family": "bracket",
        "description": "Two-hole mounting bracket benchmark",
        "parameters": [
            {
                "name": "length",
                "description": "x",
                "minimum": 40.0,
                "maximum": 400.0,
                "default": 100.0,
            },
            {
                "name": "width",
                "description": "y",
                "minimum": 20.0,
                "maximum": 200.0,
                "default": 60.0,
            },
            {
                "name": "thickness",
                "description": "z",
                "minimum": 2.0,
                "maximum": 50.0,
                "default": 10.0,
            },
            {
                "name": "hole_diameter",
                "description": "d",
                "minimum": 1.0,
                "maximum": 20.0,
                "default": 5.0,
            },
            {
                "name": "hole_center_spacing",
                "description": "s",
                "minimum": 10.0,
                "maximum": 90.0,
                "default": spacing_mm,
            },
        ],
        "components": [
            {
                "component_id": "bracket",
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": ["length"],
            }
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "length_mm": 100.0,
                "width_mm": 60.0,
                "height_mm": 10.0,
            },
            {"assertion": "wall_thickness", "thickness_mm": 10.0},
            {"assertion": "hole_count", "count": 2},
            {"assertion": "hole_diameter", "diameter_mm": 5.0},
            {"assertion": "hole_spacing", "spacing_mm": spacing_mm},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }


def test_real_sidecar_generates_and_verifies_table(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    backend = Build123dMcpBackend(sidecar_config_for(Path(_SIDECAR), workspace))
    service = GenerationService(backend)
    spec = DesignSpec.model_validate(_table_spec())
    try:
        result = service.generate(spec, workspace)
        assert result.status == "GENERATED_AND_VERIFIED"
        report_path = workspace / (result.report_relative_path or "")
        report = json.loads(report_path.read_bytes().decode("utf-8"))
        by_kind = {a["kind"]: a for a in report["assertions"]}
        height = by_kind["bounding_height"]
        assert height["actual"]["value_mm"] == pytest.approx(750.0, abs=1e-6)
        thickness = by_kind["dimension_from_bbox_axis"]
        assert thickness["actual"]["value_mm"] == pytest.approx(30.0, abs=1e-6)
        manifest = json.loads(
            (workspace / (result.manifest_relative_path or "")).read_bytes().decode("utf-8")
        )
        verification = manifest["verification"]
        assert verification["overall_status"] == "pass"
        report_bytes = report_path.read_bytes()
        assert hashlib.sha256(report_bytes).hexdigest() == verification["sha256"]
    finally:
        service.close()


def test_real_sidecar_bracket_positive_and_negative(tmp_path: Path) -> None:
    backend = Build123dMcpBackend(sidecar_config_for(Path(_SIDECAR), tmp_path / "ws"))
    service = GenerationService(backend)
    try:
        good = DesignSpec.model_validate(_bracket_spec(spacing_mm=70.0))
        result = service.generate(good, tmp_path / "ws")
        assert result.status == "GENERATED_AND_VERIFIED"

        wrong_spec = DesignSpec.model_validate(_bracket_spec(spacing_mm=70.0))
        values = wrong_spec.validate_values(
            dict(bracket_defaults()) | {"hole_center_spacing": 68.0}
        )
        negative = service.generate(wrong_spec, tmp_path / "ws-negative", values=values)
        assert negative.status == "GENERATED_BUT_VERIFICATION_FAILED"
        failed_kinds = {
            a["kind"] for a in negative.verification["assertions"] if a["status"] == "fail"
        }
        assert "hole_center_spacing" in failed_kinds
        spacing = next(
            a for a in negative.verification["assertions"] if a["kind"] == "hole_center_spacing"
        )
        assert spacing["actual"]["value_mm"] == pytest.approx(68.0, abs=1e-6)
        assert spacing["expected"]["value_mm"] == 70.0
    finally:
        service.close()


def test_real_sidecar_refuses_filesystem_and_network(tmp_path: Path) -> None:
    workspace = tmp_path / "ws-sec"
    workspace.mkdir(parents=True)
    backend = Build123dMcpBackend(sidecar_config_for(Path(_SIDECAR), workspace))
    backend.start()
    try:
        backend.warmup()
        for code, expected in (
            ("f = open('probe.txt', 'w')", GenerationErrorCode.SOURCE_SECURITY_REFUSAL),
            ("import subprocess\nresult = 'x'", GenerationErrorCode.SOURCE_SECURITY_REFUSAL),
            ("import socket\ns = socket.socket()", GenerationErrorCode.SOURCE_SECURITY_REFUSAL),
            ("result = eval('1')", GenerationErrorCode.SOURCE_SECURITY_REFUSAL),
        ):
            with pytest.raises(GenerationError) as excinfo:
                backend.run_source(code)
            assert excinfo.value.code is expected
    finally:
        backend.close()
    assert not (workspace / "probe.txt").exists()


def test_real_sidecar_bracket_observation_payload_precision(tmp_path: Path) -> None:
    workspace = tmp_path / "ws-prec"
    workspace.mkdir(parents=True, exist_ok=True)
    backend = Build123dMcpBackend(sidecar_config_for(Path(_SIDECAR), workspace))
    backend.start()
    try:
        backend.warmup()
        values = dict(bracket_defaults()) | {"hole_diameter": 5.00003}
        from opencad_designspec import DesignSpec

        spec_payload = _bracket_spec(70.0)
        spec = DesignSpec.model_validate(spec_payload)
        backend.run_source(bracket_source(spec, spec.validate_values(values)))
        observations = backend.observe(("bracket",), hole_target="bracket")
        diameters = [hole.diameter_mm for hole in observations.holes]
        assert len(diameters) == 2
        assert all(d == pytest.approx(5.00003, abs=1e-9) for d in diameters)
    finally:
        backend.close()
