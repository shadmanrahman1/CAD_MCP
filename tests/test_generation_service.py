"""End-to-end GenerationService tests over a scripted fake backend (G-03 flow)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.backend import BackendVersions
from opencad_generation.observations import (
    BoundingBoxObservation,
    GeometryObservations,
    VolumeObservation,
)
from opencad_generation.service import GenerationService


def _table_spec(height_mm: float = 750.0) -> dict:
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
                "height_mm": height_mm,
            },
            {"assertion": "wall_thickness", "thickness_mm": 30.0},
            {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def _observations(
    length: float = 1200.0,
    width: float = 700.0,
    height: float = 750.0,
    top: float = 30.0,
    leg_prefix_count: int = 4,
) -> GeometryObservations:
    names = ("tabletop", *(f"leg_{i}" for i in range(leg_prefix_count)), "table")
    volume = length * width * top + leg_prefix_count * 60 * 60 * (height - top)
    return GeometryObservations(
        bounding_boxes={
            "table": BoundingBoxObservation("table", length, width, height),
            "tabletop": BoundingBoxObservation("tabletop", length, width, top),
        },
        volumes={"table": VolumeObservation("table", volume)},
        holes=(),
        part_names=names,
        backend_valid=True,
        validity_note="gate_passes_gate=true; mesh_check=exact",
    )


class FakeBackend:
    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.versions = BackendVersions(
            backend_name="build123d-mcp",
            upstream_pin="af2abe9a11831bb37fba5bb99577d7435f7194f3",
            build123d_version="0.11.1",
            ocp_version="7.9.3.1.1",
        )
        self.observation_override: Any = None

    def start(self) -> None:
        self.started = True

    def warmup(self) -> None:
        return None

    def health(self) -> bool:
        return self.started and not self.closed

    def close(self) -> None:
        self.closed = True

    def render(self, object_name: str, view: str, destination: Path) -> Path:
        produced = destination.with_suffix(".png")
        produced.parent.mkdir(parents=True, exist_ok=True)
        produced.write_bytes(b"preview:" + object_name.encode() + b":" + view.encode())
        return produced

    def generate_parts(
        self,
        source: str,
        expected_parts: tuple[str, ...],
        exports: tuple[tuple[str, Path, str], ...],
        validation_target: str | None = None,
    ) -> Any:
        class _Gen:
            pass

        for _, path, _fmt in exports:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.encode("utf-8"))
        return _Gen()

    def observe(self, targets: tuple[str, ...], hole_target: str) -> GeometryObservations:
        override = self.observation_override
        if callable(override):
            observations = override(targets, hole_target)
            assert isinstance(observations, GeometryObservations)
            return observations
        return _observations()


def _service() -> tuple[GenerationService, FakeBackend]:
    backend = FakeBackend()
    return GenerationService(backend), backend


def test_generate_and_verify_passes_with_report_and_manifest(tmp_path: Path) -> None:
    service, _backend = _service()
    spec = DesignSpec.model_validate(_table_spec())
    result = service.generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_AND_VERIFIED"
    assert result.report_relative_path is not None
    root = tmp_path / "ws"
    report_path = root / result.report_relative_path
    report = json.loads(report_path.read_bytes().decode("utf-8"))
    assert report["verification_schema"] == "cadforge.verification-report/0.1"
    assert report["overall_status"] == "pass"
    kinds = {a["kind"] for a in report["assertions"]}
    assert {"bounding_length", "bounding_width", "bounding_height"} <= kinds
    assert "dimension_from_bbox_axis" in kinds and "component_count_prefix" in kinds
    thickness = next(a for a in report["assertions"] if a["kind"] == "dimension_from_bbox_axis")
    assert thickness["evidence_source"] == "bounding_box.size_z"
    manifest_relative = result.manifest_relative_path
    assert manifest_relative is not None
    manifest = json.loads((root / manifest_relative).read_bytes().decode("utf-8"))
    verification = manifest["verification"]
    assert verification["overall_status"] == "pass"
    assert hashlib.sha256(report_path.read_bytes()).hexdigest() == verification["sha256"]


def test_wrong_dimension_produces_fail_result_not_exception(tmp_path: Path) -> None:
    service, backend = _service()
    backend.observation_override = lambda targets, hole_target: _observations(length=1199.0)
    spec = DesignSpec.model_validate(_table_spec())
    result = service.generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_BUT_VERIFICATION_FAILED"
    length_result = next(
        a for a in result.verification["assertions"] if a["kind"] == "bounding_length"
    )
    assert length_result["status"] == "fail"
    assert length_result["actual"]["value_mm"] == pytest.approx(1199.0)
    assert length_result["expected"]["value_mm"] == 1200.0
    assert length_result["absolute_error"] == pytest.approx(1.0)
    assert result.verification["overall_status"] == "fail"


def test_missing_observation_is_not_evaluable_not_pass(tmp_path: Path) -> None:
    service, backend = _service()

    def missing_bbox(targets, hole_target):  # noqa: ANN001
        obs = _observations()
        return GeometryObservations(
            bounding_boxes={},
            volumes=obs.volumes,
            holes=obs.holes,
            part_names=obs.part_names,
            backend_valid=True,
            validity_note=obs.validity_note,
        )

    backend.observation_override = missing_bbox
    spec = DesignSpec.model_validate(_table_spec())
    result = service.generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_BUT_VERIFICATION_INCOMPLETE"
    assert result.verification["overall_status"] == "not_verified"


def test_second_parameter_set_verifies_against_its_own_values(tmp_path: Path) -> None:
    service, backend = _service()

    def alt(targets, hole_target):  # noqa: ANN001
        return _observations(length=1400.0, width=800.0, height=760.0, top=25.0)

    backend.observation_override = alt
    spec = DesignSpec.model_validate(_table_spec())
    values = spec.validate_values(
        spec.default_values()
        | {"length": 1400.0, "width": 800.0, "height": 760.0, "top_thickness": 25.0}
    )
    spec_payload = _table_spec()
    spec_payload["assertions"][0].update(
        {"length_mm": 1400.0, "width_mm": 800.0, "height_mm": 760.0}
    )
    spec_payload["assertions"][1] = {"assertion": "wall_thickness", "thickness_mm": 25.0}
    spec2 = DesignSpec.model_validate(spec_payload)
    result = service.generate(spec2, tmp_path / "ws", values=values)
    assert result.status == "GENERATED_AND_VERIFIED"


def test_observe_infrastructure_failure_raises_typed_error(tmp_path: Path) -> None:
    from opencad_generation.errors import GenerationError, GenerationErrorCode

    service, backend = _service()

    def dead_sidecar(targets, hole_target):  # noqa: ANN001
        raise GenerationError(GenerationErrorCode.SIDECAR_DIED, "sidecar died during verification")

    backend.observation_override = dead_sidecar
    spec = DesignSpec.model_validate(_table_spec())
    with pytest.raises(GenerationError) as excinfo:
        service.generate(spec, tmp_path / "ws")
    assert excinfo.value.code is GenerationErrorCode.VERIFICATION_INFRASTRUCTURE_FAILED


def test_repeated_generations_keep_reports_distinct(tmp_path: Path) -> None:
    service, _ = _service()
    spec = DesignSpec.model_validate(_table_spec())
    workspace = tmp_path / "ws"
    reports: set[str] = set()
    for _ in range(3):
        result = service.generate(spec, workspace)
        assert result.status == "GENERATED_AND_VERIFIED"
        reports.add(result.report_relative_path or "")
    assert len(reports) == 3
