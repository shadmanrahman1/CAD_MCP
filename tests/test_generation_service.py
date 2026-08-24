"""End-to-end GenerationService tests over a scripted fake backend."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.backend import BackendGeneration, BackendVersions
from opencad_generation.errors import GenerationErrorCode
from opencad_generation.service import DIMENSION_TOLERANCE_MM, GenerationService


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


class FakeBackend:
    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.generate_calls: list[Any] = []
        self.versions = BackendVersions(
            backend_name="build123d-mcp",
            upstream_pin="af2abe9a11831bb37fba5bb99577d7435f7194f3",
            build123d_version="0.11.1",
            ocp_version="7.9",
        )
        self.mutate_generation: Any = None

    def start(self) -> None:
        self.started = True

    def warmup(self) -> None:
        return None

    def health(self) -> bool:
        return self.started and not self.closed

    def close(self) -> None:
        self.closed = True

    def generate_parts(
        self,
        source: str,
        expected_parts: tuple[str, ...],
        exports: tuple[tuple[str, Path, str], ...],
        validation_target: str | None = None,
    ) -> BackendGeneration:
        values = {
            "length": 1200.0,
            "width": 700.0,
            "height": 750.0,
            "top_thickness": 30.0,
        }
        generation = BackendGeneration(
            part_names=expected_parts,
            measurements_by_part={
                "table": {"length": 1200.0, "width": 700.0, "height": 750.0},
                "tabletop": {"height": 30.0},
                **{name: {} for name in expected_parts if name.startswith("leg_")},
            },
            volume_by_part={"table": 25200000.0 + 4 * 60 * 60 * 720},
            backend_valid=True,
            validation_summary="gate_passes_gate=true; skipped=[]",
            gate_depth_note="in_process_mode_gate_depth_recorded_in_validation_summary",
        )
        mutated: BackendGeneration | None = None
        if callable(self.mutate_generation):
            candidate = self.mutate_generation(generation)
            if isinstance(candidate, BackendGeneration):
                mutated = candidate
        generation = mutated or generation
        for _, path, _fmt in exports:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = source.encode("utf-8") + json.dumps(values).encode()
            path.write_bytes(payload)
        self.generate_calls.append(
            {"source": source, "expected": expected_parts, "exports": exports}
        )
        return generation


def _service() -> tuple[GenerationService, FakeBackend]:
    backend = FakeBackend()
    return GenerationService(backend), backend


def test_generate_end_to_end_produces_artifacts_manifest_and_measurements(
    tmp_path: Path,
) -> None:
    service, backend = _service()
    spec = DesignSpec.model_validate(_table_spec())
    result = service.generate(spec, tmp_path / "ws")
    assert result.status == "generated"
    assert result.design_id == "kitchen-table-01"
    assert result.recipe_id == "table-v0.1"
    assert {artifact.kind for artifact in result.artifacts} == {"step", "stl"}
    assert result.measurements["overall"]["length_mm"] == pytest.approx(
        1200.0, abs=DIMENSION_TOLERANCE_MM
    )
    assert result.measurements["top_thickness_mm"] == pytest.approx(
        30.0, abs=DIMENSION_TOLERANCE_MM
    )
    assert result.measurements["leg_count"] == 4
    manifest_path = (tmp_path / "ws") / (result.manifest_relative_path or "")
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["manifest_schema"] == "cadforge.generation-manifest/0.1"
    assert manifest["generation_backend"]["upstream_pin"].startswith("af2abe9")
    assert manifest["generation_backend"]["build123d_version"] == "0.11.1"
    assert manifest["validation"]["gate_depth"]
    for artifact in manifest["artifacts"]:
        absolute = tmp_path / "ws" / artifact["relative_path"]
        assert absolute.is_file()
        assert absolute.stat().st_size == artifact["size_bytes"]
        assert hashlib.sha256(absolute.read_bytes()).hexdigest() == artifact["sha256"]
    source_absolute = tmp_path / "ws" / manifest["source"]["relative_path"]
    assert hashlib.sha256(source_absolute.read_bytes()).hexdigest() == manifest["source"]["sha256"]
    assert "\\" not in manifest["source"]["relative_path"]
    service.close()
    assert backend.closed


def test_dimension_mismatch_aborts_with_typed_error(tmp_path: Path) -> None:
    service, backend = _service()

    def shrink(generation: BackendGeneration) -> BackendGeneration:
        broken = dict(generation.measurements_by_part)
        broken["table"] = {"length": 1199.0, "width": 700.0, "height": 750.0}
        return BackendGeneration(
            part_names=generation.part_names,
            measurements_by_part=broken,
            volume_by_part=generation.volume_by_part,
            backend_valid=True,
            validation_summary=generation.validation_summary,
            gate_depth_note=generation.gate_depth_note,
        )

    backend.mutate_generation = shrink
    spec = DesignSpec.model_validate(_table_spec())
    with pytest.raises(Exception) as excinfo:
        service.generate(spec, tmp_path / "ws")
    assert getattr(excinfo.value, "code", None) is GenerationErrorCode.DIMENSION_MISMATCH


def test_second_parameter_set_is_verified_against_its_own_values(tmp_path: Path) -> None:
    service, backend = _service()
    spec = DesignSpec.model_validate(_table_spec())

    original_generate = backend.generate_parts

    def parameterized(source: str, expected: tuple[str, ...], exports, validation_target=None):  # noqa: ANN001
        generation = original_generate(source, expected, exports)
        if "TABLE_LENGTH = 1400.0" in source:
            measured = dict(generation.measurements_by_part)
            measured["table"] = {"length": 1400.0, "width": 800.0, "height": 760.0}
            measured["tabletop"] = {"height": 25.0}
            return BackendGeneration(
                part_names=generation.part_names,
                measurements_by_part=measured,
                volume_by_part={"table": 1400 * 800 * 25 + 4 * 60 * 60 * 735},
                backend_valid=True,
                validation_summary=generation.validation_summary,
                gate_depth_note=generation.gate_depth_note,
            )
        return generation

    backend.generate_parts = parameterized  # type: ignore[method-assign]
    second = spec.validate_values(
        spec.default_values()
        | {"length": 1400.0, "width": 800.0, "height": 760.0, "top_thickness": 25.0}
    )
    result = service.generate(spec, tmp_path / "ws2", values=second)
    assert result.measurements["overall"]["length_mm"] == pytest.approx(1400.0)
    assert result.parameters["top_thickness"] == 25.0


def test_repeated_generations_do_not_contaminate_results(tmp_path: Path) -> None:
    service, _ = _service()
    spec = DesignSpec.model_validate(_table_spec())
    workspace = tmp_path / "ws"
    manifests: set[str] = set()
    for _ in range(3):
        result = service.generate(spec, workspace)
        assert result.status == "generated"
        assert result.measurements["leg_count"] == 4
        assert result.parameters["length"] == 1200.0
        manifests.add(result.manifest_relative_path or "")
    assert len(manifests) == 3
