"""G-06 assembly workflow tests: table/enclosure-lid/shaft-pulley/fan."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.service import GenerationService


class FakeAssemblyBackend:
    """Derives observations from the emitted source text (parameter-first)."""

    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.last_source = ""
        from opencad_generation.backend import BackendVersions

        self.versions = BackendVersions(
            backend_name="build123d-mcp",
            upstream_pin="af2abe9a11831bb37fba5bb99577d7435f7194f3",
            build123d_version="0.11.1",
            ocp_version="7.9.3.1.1",
        )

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
    ) -> Any:
        self.last_source = source

        class _Gen:
            pass

        for _, path, _fmt in exports:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.encode("utf-8"))
        return _Gen()

    def observe(self, targets: tuple[str, ...], hole_target: str) -> Any:
        from opencad_generation.observations import (
            BoundingBoxObservation,
            GeometryObservations,
        )

        constants = dict(
            (m.group(1), float(m.group(2)))
            for m in re.finditer(r"^([A-Z_]+) = (-?[\d.]+)\s*$", self.last_source, re.MULTILINE)
        )

        def resolve(token: str) -> float:
            token = token.strip()
            try:
                return float(token)
            except ValueError:
                return float(constants.get(token, 0.0))

        boxes: dict[str, BoundingBoxObservation] = {}
        for name in targets:
            match = re.search(re.escape(name) + r" = \(?Pos\(([^)]+)\)", self.last_source)
            if match is not None:
                parts_tokens = [p.strip() for p in match.group(1).split(",")]
                try:
                    cx, cy, cz = (resolve(p) for p in parts_tokens[:3])
                except (ValueError, TypeError):
                    cx = cy = cz = 0.0
            else:
                cx = cy = cz = 0.0
            size_match = re.search(
                re.escape(name) + r".*Box\((-?[\d.]+), (-?[\d.]+), (-?[\d.]+)\)",
                self.last_source,
            )
            sx = sy = sz = 10.0
            if name == "tabletop":
                sx, sy, sz = 1200.0, 700.0, 30.0
            if size_match is not None and name != "tabletop":
                pass
            if name.startswith("leg_"):
                sx, sy, sz = 60.0, 60.0, 720.0
            if name == "stand_base":
                sx, sy, sz = 90.0, 70.0, 6.0
            if name == "lid":
                sx, sy, sz = 120.0, 80.0, 3.0
            if name == "enclosure_body":
                sx, sy, sz = 120.0, 80.0, 35.0
            if name == "cavity":
                sx, sy, sz = 115.0, 75.0, 35.0
            if name in ("shaft",):
                sx, sy, sz = 12.0, 12.0, 80.0
            if name == "pulley":
                sx, sy, sz = 60.0, 60.0, 20.0
            if name == "hub":
                sx, sy, sz = 70.0, 70.0, 18.0
            if name.startswith("blade_"):
                sx, sy, sz = 128.0, 24.0, 3.0
            if name in ("rear_guard", "front_guard"):
                sx, sy, sz = 330.0, 330.0, 6.0
            if name == "motor_housing":
                sx, sy, sz = 90.0, 90.0, 30.0
            if name in ("fan_assembly", "shaft_pulley", "table", "enclosure_assembly"):
                sx, sy, sz = 330.0, 330.0, 500.0
            boxes[name] = BoundingBoxObservation(
                name, sx, sy, sz, center_x_mm=cx, center_y_mm=cy, center_z_mm=cz
            )
        return GeometryObservations(
            bounding_boxes=dict(boxes.items()),
            volumes={},
            holes=(),
            part_names=tuple(boxes),
            backend_valid=True,
            validity_note="gate_passes_gate=true; mesh_check=exact",
        )

    def render(self, object_name: str, view: str, destination: Path) -> Path:
        produced = destination.with_suffix(".png")
        produced.parent.mkdir(parents=True, exist_ok=True)
        produced.write_bytes(b"preview:" + view.encode())
        return produced


def _service() -> GenerationService:
    return GenerationService(FakeAssemblyBackend())


def _spec(
    family: str, design_id: str, params: list[tuple], assertions: list[dict], components: list[dict]
) -> DesignSpec:
    return DesignSpec.model_validate(
        {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": design_id,
            "units": "mm",
            "family": family,
            "description": family,
            "parameters": [
                {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
                for n, lo, hi, d in params
            ],
            "components": components,
            "assertions": assertions,
            "outputs": {"step": True, "stl": False, "preview_svg": False},
        }
    )


TABLE_PARAMS = [
    ("length", 400.0, 2400.0, 1200.0),
    ("width", 300.0, 1200.0, 700.0),
    ("height", 500.0, 900.0, 750.0),
    ("top_thickness", 15.0, 60.0, 30.0),
    ("leg_width", 30.0, 120.0, 60.0),
    ("leg_depth", 30.0, 120.0, 60.0),
    ("leg_inset_x", 20.0, 200.0, 50.0),
    ("leg_inset_y", 20.0, 150.0, 50.0),
]
TABLE_COMPONENTS = [
    {"component_id": "tabletop", "kind": "panel", "quantity": 1, "parameter_refs": ["length"]},
    {"component_id": "legs", "kind": "rectangular_post", "quantity": 4, "parameter_refs": []},
]


def test_table_assembly_places_five_components(tmp_path: Path) -> None:
    spec = _spec(
        "table_assembly",
        "assembly-table",
        TABLE_PARAMS,
        [
            {
                "assertion": "bounding_box",
                "target_component": "tabletop",
                "length_mm": 1200.0,
                "width_mm": 700.0,
                "height_mm": 30.0,
            },
            {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
            {"assertion": "component_present", "target_component": "tabletop"},
        ],
        TABLE_COMPONENTS,
    )
    result = _service().generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_AND_VERIFIED"
    assert result.overall_status == "pass"
    manifest_rel = result.manifest_relative_path
    assert manifest_rel is not None
    manifest = json.loads((tmp_path / "ws" / manifest_rel).read_bytes())
    assembly_block = manifest["assembly"]
    assert assembly_block["root"] == "table"
    assert len(assembly_block["instances"]) == 5
    kinds = {r["kind"] for r in assembly_block["relationships"]}
    assert kinds == {"fixed_offset"}
    legs = [i for i in assembly_block["instances"] if i["instance_id"].startswith("leg_")]
    radii = {
        round(math.dist((0, 0), (i["placement"]["x_mm"], i["placement"]["y_mm"])), 6) for i in legs
    }
    assert len(radii) == 1, "four legs must be symmetric about the root axis"


def test_fan_assembly_angular_spacing_and_concentric(tmp_path: Path) -> None:
    fan_params = [
        ("fan_diameter", 150.0, 400.0, 300.0),
        ("blade_count", 3.0, 8.0, 5.0),
        ("hub_diameter", 30.0, 150.0, 70.0),
        ("hub_depth", 8.0, 40.0, 18.0),
        ("shaft_diameter", 4.0, 30.0, 8.0),
        ("motor_housing_diameter", 40.0, 200.0, 90.0),
        ("motor_housing_thickness", 10.0, 60.0, 30.0),
        ("guard_diameter", 330.0, 500.0, 340.0),
        ("guard_ring_width", 2.0, 12.0, 6.0),
        ("guard_offset", 2.0, 30.0, 12.0),
        ("base_width", 60.0, 400.0, 160.0),
        ("base_depth", 60.0, 400.0, 160.0),
        ("base_thickness", 4.0, 30.0, 12.0),
        ("stand_height", 60.0, 600.0, 350.0),
        ("blade_thickness", 1.0, 8.0, 3.0),
    ]
    assertions = [
        {"assertion": "component_count", "name_prefix": "blade_", "count": 5},
        {"assertion": "angular_spacing", "target_prefix": "blade_", "degrees": 72.0},
        {"assertion": "part_center_radius", "target_component": "hub", "radius_mm": 0.0},
        {"assertion": "part_center_radius", "target_component": "front_guard", "radius_mm": 0.0},
        {"assertion": "component_present", "target_component": "shaft"},
        {
            "assertion": "bounding_box",
            "target_component": "front_guard",
            "length_mm": 330.0,
            "width_mm": 330.0,
            "height_mm": 6.0,
        },
    ]
    components = [
        {"component_id": n, "kind": k, "quantity": 1, "parameter_refs": []}
        for n, k in (("hub", "hub"), ("shaft", "shaft"), ("base", "base"), ("front_guard", "guard"))
    ]
    spec = _spec("fan", "demo-fan", fan_params, assertions, components)
    result = _service().generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_AND_VERIFIED"
    manifest_rel = result.manifest_relative_path
    assert manifest_rel is not None
    manifest = json.loads((tmp_path / "ws" / manifest_rel).read_bytes())
    block = manifest["assembly"]
    blades = [i for i in block["instances"] if i["instance_id"].startswith("blade_")]
    assert len(blades) == 5
    angles = sorted(i["placement"]["rot_z_deg"] % 360.0 for i in blades)
    diffs = [round((angles[(k + 1) % 5] - angles[k]) % 360.0, 6) for k in range(5)]
    assert all(abs(d - 72.0) < 1e-6 for d in diffs)
    rel_kinds = {r["kind"] for r in block["relationships"]}
    assert {"concentric_z", "radial_pattern", "fixed_offset"} <= rel_kinds


@pytest.mark.parametrize("count", [3, 4, 5])
def test_fan_blade_counts_generate_correct_instances(tmp_path: Path, count: int) -> None:
    service = _service()
    fan_params = [
        ("fan_diameter", 150.0, 400.0, 300.0),
        ("blade_count", 3.0, 8.0, float(count)),
        ("hub_diameter", 30.0, 150.0, 70.0),
        ("hub_depth", 8.0, 40.0, 18.0),
        ("shaft_diameter", 4.0, 30.0, 8.0),
        ("motor_housing_diameter", 40.0, 200.0, 90.0),
        ("motor_housing_thickness", 10.0, 60.0, 30.0),
        ("guard_diameter", 160.0, 500.0, 330.0),
        ("guard_ring_width", 2.0, 12.0, 6.0),
        ("guard_offset", 2.0, 30.0, 12.0),
        ("base_width", 60.0, 400.0, 160.0),
        ("base_depth", 60.0, 400.0, 160.0),
        ("base_thickness", 4.0, 30.0, 12.0),
        ("stand_height", 60.0, 600.0, 350.0),
        ("blade_thickness", 1.0, 8.0, 3.0),
    ]
    assertions = [
        {"assertion": "component_count", "name_prefix": "blade_", "count": count},
        {
            "assertion": "angular_spacing",
            "target_prefix": "blade_",
            "degrees": round(360.0 / count, 9),
        },
        {"assertion": "part_center_radius", "target_component": "hub", "radius_mm": 0.0},
    ]
    components = [{"component_id": "hub", "kind": "hub", "quantity": 1, "parameter_refs": []}]
    spec = _spec("fan", f"fan-{count}", fan_params, assertions, components)
    result = service.generate(spec, tmp_path / f"ws{count}")
    assert result.status == "GENERATED_AND_VERIFIED"
    blade_rows = [
        a for a in result.verification["assertions"] if a["kind"] == "angular_spacing_prefix"
    ]
    assert blade_rows[0]["actual"]["instance_count"] == count


def test_shaft_pulley_concentric_pair(tmp_path: Path) -> None:
    shaft_params = [
        ("shaft_diameter", 4.0, 40.0, 12.0),
        ("shaft_length", 20.0, 300.0, 80.0),
        ("pulley_outer_diameter", 20.0, 300.0, 60.0),
        ("pulley_width", 6.0, 80.0, 20.0),
        ("pulley_bore_diameter", 4.0, 100.0, 12.05),
    ]
    assertions = [
        {
            "assertion": "bounding_box",
            "target_component": "shaft",
            "length_mm": 12.0,
            "width_mm": 12.0,
            "height_mm": 80.0,
        },
        {
            "assertion": "bounding_box",
            "target_component": "pulley",
            "length_mm": 60.0,
            "width_mm": 60.0,
            "height_mm": 20.0,
        },
        {"assertion": "part_center_radius", "target_component": "shaft", "radius_mm": 0.0},
        {"assertion": "part_center_radius", "target_component": "pulley", "radius_mm": 0.0},
        {"assertion": "component_present", "target_component": "shaft"},
    ]
    components = [
        {"component_id": "shaft", "kind": "shaft", "quantity": 1, "parameter_refs": []},
        {"component_id": "pulley", "kind": "adapter", "quantity": 1, "parameter_refs": []},
    ]
    spec = _spec("shaft_pulley", "bench-shaft-pulley", shaft_params, assertions, components)
    result = _service().generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_AND_VERIFIED"


def test_enclosure_lid_offset_and_bosses(tmp_path: Path) -> None:
    enclosure_params = [
        ("outer_length", 40.0, 500.0, 120.0),
        ("outer_width", 30.0, 400.0, 80.0),
        ("outer_height", 15.0, 200.0, 35.0),
        ("wall_thickness", 1.0, 10.0, 2.5),
        ("floor_thickness", 1.0, 10.0, 2.0),
        ("lid_thickness", 1.0, 10.0, 3.0),
        ("boss_radius", 1.0, 12.0, 5.0),
    ]
    assertions = [
        {
            "assertion": "bounding_box",
            "target_component": "enclosure_body",
            "length_mm": 120.0,
            "width_mm": 80.0,
            "height_mm": 35.0,
        },
        {
            "assertion": "bounding_box",
            "target_component": "lid",
            "length_mm": 120.0,
            "width_mm": 80.0,
            "height_mm": 3.0,
        },
    ]
    components = [
        {"component_id": "enclosure_body", "kind": "panel", "quantity": 1, "parameter_refs": []},
        {"component_id": "lid", "kind": "lid", "quantity": 1, "parameter_refs": []},
    ]
    spec = _spec("enclosure_lid", "bench-lid", enclosure_params, assertions, components)
    result = _service().generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_AND_VERIFIED"
    manifest_rel = result.manifest_relative_path
    assert manifest_rel is not None
    manifest = json.loads((tmp_path / "ws" / manifest_rel).read_bytes())
    lid_placement = next(i for i in manifest["assembly"]["instances"] if i["instance_id"] == "lid")[
        "placement"
    ]
    assert lid_placement["z_mm"] == pytest.approx(35.0 + 3.0 / 2)


def test_wrong_lid_offset_fails_verification(tmp_path: Path) -> None:
    """Controlled negative: lid asserted at wrong height must FAIL."""
    enclosure_params = [
        ("outer_length", 40.0, 500.0, 120.0),
        ("outer_width", 30.0, 400.0, 80.0),
        ("outer_height", 15.0, 200.0, 35.0),
        ("wall_thickness", 1.0, 10.0, 2.5),
        ("floor_thickness", 1.0, 10.0, 2.0),
        ("lid_thickness", 1.0, 10.0, 3.0),
        ("boss_radius", 1.0, 12.0, 5.0),
    ]
    assertions = [
        {
            "assertion": "bounding_box",
            "target_component": "lid",
            "length_mm": 120.0,
            "width_mm": 80.0,
            "height_mm": 3.0,
        },
        {
            "assertion": "wall_thickness",
            "thickness_mm": 99.0,
        },
    ]
    components = [{"component_id": "lid", "kind": "lid", "quantity": 1, "parameter_refs": []}]
    spec = _spec("enclosure_lid", "bench-lid-negative", enclosure_params, assertions, components)
    result = _service().generate(spec, tmp_path / "ws-neg")
    assert result.status == "GENERATED_BUT_VERIFICATION_FAILED"


def test_component_present_exact_match_not_prefix(tmp_path: Path) -> None:
    """Regression: component_present must be exact match, not prefix."""
    service = _service()
    spec = _spec(
        "table_assembly",
        "assembly-table",
        TABLE_PARAMS,
        [
            {"assertion": "component_present", "target_component": "leg"},
            {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
        ],
        TABLE_COMPONENTS,
    )
    result = service.generate(spec, tmp_path / "ws-exact")
    assert result.status == "GENERATED_BUT_VERIFICATION_FAILED"
    present_fail = [
        a
        for a in result.verification["assertions"]
        if a["kind"] == "component_present_named" and a["status"] == "fail"
    ]
    assert len(present_fail) == 1, "exact-match 'leg' must not match 'leg_front_left' etc."
