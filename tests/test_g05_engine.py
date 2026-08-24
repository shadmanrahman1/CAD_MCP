"""G-05 engine addition tests: cylinder census + hole_center_radius + targets."""

from __future__ import annotations

import math

from opencad_designspec import DesignSpec
from opencad_generation.evaluator import evaluate_plan
from opencad_generation.observations import (
    BoundingBoxObservation,
    CylinderCensusEntry,
    GeometryObservations,
    HoleObservation,
    VolumeObservation,
)
from opencad_generation.plan import compile_plan


def _flange_spec(extra_assertions: list[dict] | None = None) -> DesignSpec:
    assertions = [
        {"assertion": "bounding_box", "length_mm": 100.0, "width_mm": 100.0, "height_mm": 10.0},
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "flange",
            "diameter_mm": 40.0,
            "minimum_count": 1,
        },
        {"assertion": "hole_count", "count": 4},
        {"assertion": "hole_diameter", "diameter_mm": 8.0},
        {
            "assertion": "hole_center_radius",
            "target_component": "flange",
            "radius_mm": 37.5,
        },
    ]
    return DesignSpec.model_validate(
        {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": "flange-bench",
            "units": "mm",
            "family": "flange",
            "description": "Flange verification probe",
            "parameters": [
                {
                    "name": "length",
                    "description": "x",
                    "minimum": 10.0,
                    "maximum": 500.0,
                    "default": 100.0,
                }
            ],
            "components": [
                {
                    "component_id": "flange",
                    "kind": "ring_flange",
                    "quantity": 1,
                    "parameter_refs": ["length"],
                }
            ],
            "assertions": assertions + (extra_assertions or []),
            "outputs": {"step": True, "stl": False, "preview_svg": False},
        }
    )


def _flange_observations() -> GeometryObservations:
    bore_r = 20.0
    bolt_r = 4.0
    bc_r = 37.5
    holes = []
    for index in range(4):
        angle = 2.0 * math.pi * index / 4.0
        holes.append(
            HoleObservation(
                part="flange",
                diameter_mm=8.0,
                center_x_mm=bc_r * math.cos(angle),
                center_y_mm=bc_r * math.sin(angle),
                center_z_mm=5.0,
            )
        )
    return GeometryObservations(
        bounding_boxes={
            "flange": BoundingBoxObservation("flange", 100.0, 100.0, 10.0),
            "bore_cutter": BoundingBoxObservation("bore_cutter", 40.0, 40.0, 12.0),
        },
        volumes={
            "flange": VolumeObservation(
                "flange",
                math.pi * (50.0**2 - bore_r**2) * 10.0 - 4 * math.pi * bolt_r**2 * 10.0,
            ),
            "bore_cutter": VolumeObservation("bore_cutter", math.pi * bore_r**2 * 12.0),
        },
        holes=tuple(holes),
        part_names=("flange", "bore_cutter"),
        backend_valid=True,
        validity_note="gate_passes_gate=true; mesh_check=exact",
        cylinders={
            "flange": (
                CylinderCensusEntry(radius_mm=bore_r, face_count=1),
                CylinderCensusEntry(radius_mm=bolt_r, face_count=4),
                CylinderCensusEntry(radius_mm=50.0, face_count=1),
            ),
            "bore_cutter": (CylinderCensusEntry(radius_mm=bore_r, face_count=1),),
        },
    )


def test_flange_plan_passes_with_new_kinds() -> None:
    spec = _flange_spec()
    plan = compile_plan(spec, "flange/0.1", volume_target="flange")
    results = evaluate_plan(
        plan,
        _flange_observations(),
        volume_benchmark=(
            "flange",
            math.pi * (50.0**2 - 20.0**2) * 10.0 - 4.0 * math.pi * 4.0**2 * 10.0,
        ),
    )
    by_kind = {r.kind: r.status for r in results}
    assert by_kind["cylinder_diameter_present"] == "pass"
    assert by_kind["hole_center_radius"] == "pass"
    assert all(status == "pass" for status in by_kind.values())


def test_wrong_bore_diameter_fails_via_cylinder_census() -> None:
    spec = _flange_spec()
    plan = compile_plan(spec, "flange/0.1", volume_target="flange")
    observations = _flange_observations()
    broken = dict(observations.cylinders)
    broken["flange"] = (
        CylinderCensusEntry(radius_mm=25.0, face_count=1),
        CylinderCensusEntry(radius_mm=4.0, face_count=4),
        CylinderCensusEntry(radius_mm=50.0, face_count=1),
    )
    fixed = GeometryObservations(
        bounding_boxes=observations.bounding_boxes,
        volumes=observations.volumes,
        holes=observations.holes,
        part_names=observations.part_names,
        backend_valid=True,
        validity_note="",
        cylinders=broken,
    )
    results = evaluate_plan(plan, fixed)
    bore = next(r for r in results if r.kind == "cylinder_diameter_present")
    assert bore.status == "fail"


def test_bolt_circle_radius_deviation_fails() -> None:
    spec = _flange_spec()
    plan = compile_plan(spec, "flange/0.1", volume_target="flange")
    observations = _flange_observations()
    shifted = GeometryObservations(
        bounding_boxes=observations.bounding_boxes,
        volumes=observations.volumes,
        holes=(
            HoleObservation("flange", 8.0, 35.0, 0.0, 5.0),
            observations.holes[1],
            observations.holes[2],
            observations.holes[3],
        ),
        part_names=observations.part_names,
        backend_valid=True,
        validity_note="",
    )
    results = evaluate_plan(plan, shifted)
    radius_result = next(r for r in results if r.kind == "hole_center_radius")
    assert radius_result.status == "fail"


def test_bounding_box_on_named_cutter(tmp_path) -> None:
    payload = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "cutter-probe",
        "units": "mm",
        "family": "phone_case",
        "description": "probe",
        "parameters": [
            {"name": "p", "description": "p", "minimum": 1.0, "maximum": 500.0, "default": 10.0}
        ],
        "components": [
            {
                "component_id": "camera_cutout",
                "kind": "cutout_hole",
                "quantity": 1,
                "parameter_refs": [],
            }
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "target_component": "camera_cutout",
                "length_mm": 26.0,
                "width_mm": 26.0,
                "height_mm": 4.0,
            }
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }
    spec = DesignSpec.model_validate(payload)
    plan = compile_plan(spec, "phone-case/0.1", volume_target="case_body")
    assert all(a.target == "camera_cutout" for a in plan.planned)
    observations = GeometryObservations(
        bounding_boxes={"camera_cutout": BoundingBoxObservation("camera_cutout", 26.0, 26.0, 4.0)},
        volumes={},
        holes=(),
        part_names=("camera_cutout",),
        backend_valid=True,
        validity_note="",
    )
    results = evaluate_plan(plan, observations)
    assert all(r.status == "pass" for r in results)


def test_missing_target_component_is_not_evaluable() -> None:
    payload = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "cutter-probe",
        "units": "mm",
        "family": "phone_case",
        "description": "probe",
        "parameters": [
            {"name": "p", "description": "p", "minimum": 1.0, "maximum": 500.0, "default": 10.0}
        ],
        "components": [],
        "assertions": [
            {
                "assertion": "bounding_box",
                "target_component": "ghost_part",
                "length_mm": 1.0,
                "width_mm": 1.0,
                "height_mm": 1.0,
            }
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }
    spec = DesignSpec.model_validate(payload)
    plan = compile_plan(spec, "phone-case/0.1", volume_target="case_body")
    empty = GeometryObservations({}, {}, (), (), True, "")
    results = evaluate_plan(plan, empty)
    assert all(r.status == "not_evaluable" for r in results)
