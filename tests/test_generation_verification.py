"""Focused unit tests: tolerance boundaries, plan compilation, evaluation, report."""

from __future__ import annotations

import math

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.evaluator import aggregate, evaluate_plan
from opencad_generation.observations import (
    BoundingBoxObservation,
    GeometryObservations,
    HoleObservation,
    VolumeObservation,
)
from opencad_generation.plan import compile_plan
from opencad_generation.report import build_report, serialize_report
from opencad_generation.tolerance import (
    KERNEL_CONSTRUCTED_DIMENSION,
    AbsoluteTolerance,
)
from opencad_protocol.validation import ProtocolValidationError


def _spec(assertions: list[dict]) -> DesignSpec:
    return DesignSpec.model_validate(
        {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": "bracket-bench",
            "units": "mm",
            "family": "bracket",
            "description": "Two-hole mounting bracket",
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
                    "default": 70.0,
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
            "assertions": assertions,
            "outputs": {"step": True, "stl": False, "preview_svg": False},
        }
    )


def _observations(
    *,
    bbox=(100.0, 60.0, 10.0),
    holes=((5.0, -35.0, 0.0, 0.0), (5.0, 35.0, 0.0, 0.0)),
    volume=100 * 60 * 10 - 2 * math.pi * 2.5**2 * 10,
    part_names=("bracket",),
) -> GeometryObservations:
    return GeometryObservations(
        bounding_boxes={"bracket": BoundingBoxObservation("bracket", *bbox)},
        volumes={"bracket": VolumeObservation("bracket", volume)},
        holes=tuple(HoleObservation("bracket", d, x, y, z) for d, x, y, z in holes),
        part_names=part_names,
        backend_valid=True,
        validity_note="gate_passes_gate=true; mesh_check=exact",
    )


def test_tolerance_boundary_semantics_are_inclusive() -> None:
    tolerance = AbsoluteTolerance(0.001)
    assert tolerance.satisfies(10.0, 10.001)
    assert tolerance.satisfies(10.001, 10.0)
    assert not tolerance.satisfies(10.0011, 10.0)
    with pytest.raises(ProtocolValidationError):
        AbsoluteTolerance(-1.0)
    with pytest.raises(ProtocolValidationError):
        AbsoluteTolerance(float("nan"))
    with pytest.raises(ProtocolValidationError):
        AbsoluteTolerance(float("inf"))


def test_kernel_profile_value() -> None:
    assert KERNEL_CONSTRUCTED_DIMENSION.value_mm == 1e-6
    assert KERNEL_CONSTRUCTED_DIMENSION.satisfies(70.0, 70.0)


def test_full_bracket_plan_passes_on_correct_geometry() -> None:
    spec = _spec(
        [
            {"assertion": "bounding_box", "length_mm": 100.0, "width_mm": 60.0, "height_mm": 10.0},
            {"assertion": "wall_thickness", "thickness_mm": 10.0},
            {"assertion": "hole_count", "count": 2},
            {"assertion": "hole_diameter", "diameter_mm": 5.0},
            {"assertion": "hole_spacing", "spacing_mm": 70.0},
        ]
    )
    plan = compile_plan(spec, "bracket-v0.1", volume_target="bracket")
    results = evaluate_plan(
        plan,
        _observations(),
        volume_benchmark=(
            "bracket",
            spec.default_values()["length"] * 60.0 * 10.0 - 2 * math.pi * 2.5**2 * 10.0,
        ),
    )
    report = build_report(plan=plan, results=results, versions=None, validity_note="")
    assert report["overall_status"] == "pass"
    assert report["summary"]["failed"] == 0
    serialized = serialize_report(report)
    assert serialized == serialize_report(json_roundtrip(report))


def json_roundtrip(value):
    import json

    return json.loads(json.dumps(value))


@pytest.mark.parametrize(
    ("actual_spacing", "expected_status"),
    [(69.999999, "pass"), (70.000002, "fail"), (68.0, "fail")],
)
def test_hole_spacing_tolerance_boundaries(actual_spacing: float, expected_status: str) -> None:
    spec = _spec([{"assertion": "hole_spacing", "spacing_mm": 70.0}])
    plan = compile_plan(spec, "bracket-v0.1", volume_target="bracket")
    offset = (70.0 - actual_spacing) / 2
    observations = _observations(holes=((5.0, -35.0 + offset, 0, 0), (5.0, 35.0 - offset, 0, 0)))
    results = evaluate_plan(plan, observations)
    assert results[0].status == expected_status


def test_wrong_hole_diameter_fails_with_deviation() -> None:
    spec = _spec([{"assertion": "hole_diameter", "diameter_mm": 5.0}])
    plan = compile_plan(spec, "bracket-v0.1", volume_target="bracket")
    results = evaluate_plan(plan, _observations(holes=((6.0, -35.0, 0, 0), (6.0, 35.0, 0, 0))))
    assert results[0].status == "fail"
    assert results[0].absolute_error == pytest.approx(1.0)
    assert results[0].expected["value_mm"] == 5.0
    actual = results[0].actual
    assert actual is not None and actual["diameters_mm"] == [6.0, 6.0]


def test_non_four_decimal_diameter_keeps_full_precision() -> None:
    spec = _spec([{"assertion": "hole_diameter", "diameter_mm": 5.00003}])
    plan = compile_plan(spec, "bracket-v0.1", volume_target="bracket")
    results = evaluate_plan(
        plan, _observations(holes=((5.00003, -35.0, 0, 0), (5.00003, 35.0, 0, 0)))
    )
    assert results[0].status == "pass"
    actual = results[0].actual
    assert actual is not None and actual["diameters_mm"][0] == 5.00003


def test_hole_count_mismatch_fails_and_wrong_count_not_evaluable_for_spacing() -> None:
    spec = _spec(
        [
            {"assertion": "hole_count", "count": 2},
            {"assertion": "hole_spacing", "spacing_mm": 70.0},
        ]
    )
    plan = compile_plan(spec, "bracket-v0.1", volume_target="bracket")
    one_hole = _observations(holes=((5.0, -35.0, 0, 0),))
    results = evaluate_plan(plan, one_hole)
    statuses = {r.kind: r.status for r in results}
    assert statuses["hole_count"] == "fail"
    assert statuses["hole_center_spacing"] == "not_evaluable"
    assert aggregate(results) == "fail"


def test_component_count_prefix_counts_named_parts() -> None:
    spec = _table_spec_with_legs()
    plan = compile_plan(spec, "table-v0.1", volume_target="table")
    names = ("tabletop", "leg_a", "leg_b", "leg_c", "leg_d", "table")
    observations = GeometryObservations(
        bounding_boxes={},
        volumes={},
        holes=(),
        part_names=names,
        backend_valid=True,
        validity_note="",
    )
    results = evaluate_plan(plan, observations)
    component_results = [r for r in results if r.kind == "component_count_prefix"]
    assert len(component_results) == 1 and component_results[0].status == "pass"


def test_holes_error_maps_to_not_evaluable_not_fail() -> None:
    spec = _spec(
        [
            {"assertion": "hole_count", "count": 2},
            {"assertion": "hole_diameter", "diameter_mm": 5.0},
            {"assertion": "hole_spacing", "spacing_mm": 70.0},
        ]
    )
    plan = compile_plan(spec, "bracket-v0.1", volume_target="bracket")
    broken = GeometryObservations(
        bounding_boxes={"bracket": BoundingBoxObservation("bracket", 100.0, 60.0, 10.0)},
        volumes={},
        holes=(),
        part_names=("bracket",),
        backend_valid=True,
        validity_note="",
        holes_error=True,
    )
    results = evaluate_plan(plan, broken)
    assert all(r.status == "not_evaluable" for r in results)
    assert aggregate(results) == "not_verified"


def test_aggregation_prefers_fail_over_not_evaluable() -> None:
    from opencad_generation.evaluator import AssertionResult

    def result(status: str) -> AssertionResult:
        return AssertionResult(
            assertion_id=status,
            kind="k",
            target="t",
            status=status,
            expected={},
            actual=None,
            tolerance={},
            absolute_error=None,
            evidence_source="",
        )

    assert aggregate((result("pass"), result("pass"))) == "pass"
    assert aggregate((result("pass"), result("fail"))) == "fail"
    assert aggregate((result("not_evaluable"),)) == "not_verified"


def _table_spec_with_legs() -> DesignSpec:
    payload = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "kitchen-table-01",
        "units": "mm",
        "family": "table",
        "description": "Table",
        "parameters": [
            {
                "name": "height",
                "description": "h",
                "minimum": 500.0,
                "maximum": 900.0,
                "default": 750.0,
            }
        ],
        "components": [
            {
                "component_id": "legs",
                "kind": "rectangular_post",
                "quantity": 4,
                "parameter_refs": [],
            }
        ],
        "assertions": [{"assertion": "component_count", "name_prefix": "leg_", "count": 4}],
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }
    return DesignSpec.model_validate(payload)
