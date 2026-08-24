"""Real sidecar integration: runs only when CADFORGE_GENERATION_SIDECAR_EXE is set."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes.table import build_source, default_parameters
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
            {"component_id": "top", "kind": "panel", "quantity": 1, "parameter_refs": ["length"]},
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
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def test_real_sidecar_generates_verified_table(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    backend = Build123dMcpBackend(sidecar_config_for(Path(_SIDECAR), workspace))
    service = GenerationService(backend)
    spec = DesignSpec.model_validate(_table_spec())
    try:
        result = service.generate(spec, workspace)
        assert result.validation["backend_valid"] is True
        assert result.measurements["overall"]["height_mm"] == pytest.approx(750.0, abs=1e-6)
        assert result.measurements["top_thickness_mm"] == pytest.approx(30.0, abs=1e-6)
        assert result.measurements["leg_count"] == 4
        manifest_path = workspace / (result.manifest_relative_path or "")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for artifact in manifest["artifacts"]:
            absolute = workspace / artifact["relative_path"]
            assert absolute.is_file() and absolute.stat().st_size == artifact["size_bytes"]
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


def test_real_sidecar_table_source_is_parametric_second_set(tmp_path: Path) -> None:
    workspace = tmp_path / "ws-param"
    backend = Build123dMcpBackend(sidecar_config_for(Path(_SIDECAR), workspace))
    service = GenerationService(backend)
    spec = DesignSpec.model_validate(_table_spec())
    values = default_parameters() | {
        "length": 1400.0,
        "width": 800.0,
        "height": 760.0,
        "top_thickness": 25.0,
    }
    source = build_source(spec, spec.validate_values(values))
    try:
        generation = backend.generate_parts(
            source,
            (
                "tabletop",
                "leg_front_left",
                "leg_front_right",
                "leg_rear_left",
                "leg_rear_right",
                "table",
            ),
            (("table", workspace / "second" / "t.step", "step"),),
        )
        dims = generation.measurements_by_part["table"]
        assert dims["length"] == pytest.approx(1400.0, abs=1e-6)
        assert dims["width"] == pytest.approx(800.0, abs=1e-6)
        assert dims["height"] == pytest.approx(760.0, abs=1e-6)
        assert generation.measurements_by_part["tabletop"]["height"] == pytest.approx(
            25.0, abs=1e-6
        )
    finally:
        service.close()
