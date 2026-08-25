"""Deterministic evaluation of a verification plan against observations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from opencad_generation.observations import GeometryObservations
from opencad_generation.plan import VerificationPlan
from opencad_generation.tolerance import (
    DISCRETE_EXACT,
    KERNEL_CONSTRUCTED_DIMENSION,
    VOLUME_ABSOLUTE_FLOOR_MM3,
    VOLUME_RELATIVE_TOLERANCE,
)

AXIS_INDEX = {"x": 0, "y": 1, "z": 2}


@dataclass(frozen=True)
class AssertionResult:
    assertion_id: str
    kind: str
    target: str
    status: str
    expected: dict[str, Any]
    actual: dict[str, Any] | None
    tolerance: dict[str, Any]
    absolute_error: float | None
    evidence_source: str

    def model_dump(self) -> dict[str, Any]:
        return {
            "assertion_id": self.assertion_id,
            "kind": self.kind,
            "target": self.target,
            "status": self.status,
            "expected": self.expected,
            "actual": self.actual,
            "tolerance": self.tolerance,
            "absolute_error": self.absolute_error,
            "evidence_source": self.evidence_source,
        }


def evaluate_plan(
    plan: VerificationPlan,
    observations: GeometryObservations,
    *,
    volume_benchmark: tuple[str, float] | None = None,
    relative_volume_tolerance: float = VOLUME_RELATIVE_TOLERANCE,
) -> tuple[AssertionResult, ...]:
    results: list[AssertionResult] = []
    for planned in plan.planned:
        results.append(_evaluate(planned, observations))
    if volume_benchmark is not None:
        target, expected = volume_benchmark
        results.append(
            _evaluate_volume_benchmark(observations, target, expected, relative_volume_tolerance)
        )
    return tuple(results)


def aggregate(results: tuple[AssertionResult, ...]) -> str:
    statuses = {result.status for result in results}
    if "fail" in statuses:
        return "fail"
    if "not_evaluable" in statuses:
        return "not_verified"
    return "pass"


def _evaluate(planned: Any, observations: GeometryObservations) -> AssertionResult:
    kind = planned.kind
    if kind == "bounding_length":
        return _evaluate_bbox_axis(planned, observations, 0, "bounding_box.size_x")
    if kind == "bounding_width":
        return _evaluate_bbox_axis(planned, observations, 1, "bounding_box.size_y")
    if kind == "bounding_height":
        return _evaluate_bbox_axis(planned, observations, 2, "bounding_box.size_z")
    if kind == "dimension_from_bbox_axis":
        return _evaluate_bbox_axis(planned, observations, 2, "bounding_box.size_z")
    if kind == "hole_count":
        return _evaluate_hole_count(planned, observations)
    if kind == "hole_diameter_all":
        return _evaluate_hole_diameter(planned, observations)
    if kind == "hole_center_spacing":
        return _evaluate_hole_spacing(planned, observations)
    if kind == "component_count_prefix":
        return _evaluate_component_count(planned, observations)
    if kind == "cylinder_diameter_present":
        return _evaluate_cylinder_diameter(planned, observations)
    if kind == "hole_center_radius":
        return _evaluate_hole_center_radius(planned, observations)
    if kind == "component_present_named":
        return _evaluate_component_present(planned, observations)
    if kind == "part_center_radius":
        return _evaluate_part_center_radius(planned, observations)
    if kind == "angular_spacing_prefix":
        return _evaluate_angular_spacing(planned, observations)
    return _not_evaluable(planned, f"unsupported assertion kind: {kind}")


def _evaluate_bbox_axis(
    planned: Any,
    observations: GeometryObservations,
    axis_index: int,
    evidence_source: str,
) -> AssertionResult:
    bbox = observations.bounding_boxes.get(planned.target)
    if bbox is None:
        return _missing_target(planned, planned.target)
    sizes = (bbox.length_mm, bbox.width_mm, bbox.height_mm)
    actual = sizes[axis_index]
    return _numeric_result(planned, actual, evidence_source)


def _evaluate_hole_count(planned: Any, observations: GeometryObservations) -> AssertionResult:
    if observations.holes_error:
        return _not_evaluable(planned, "hole recognition failed inside the kernel session")
    holes = [hole for hole in observations.holes if hole.part == planned.target]
    actual = len(holes)
    passed = DISCRETE_EXACT.satisfies(actual, planned.expected["count"])
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={"count": actual},
        tolerance=DISCRETE_EXACT.model_dump(),
        absolute_error=None if passed else float(abs(actual - planned.expected["count"])),
        evidence_source="find_holes_kernel_records",
    )


def _evaluate_hole_diameter(planned: Any, observations: GeometryObservations) -> AssertionResult:
    if observations.holes_error:
        return _not_evaluable(planned, "hole recognition failed inside the kernel session")
    holes = [hole for hole in observations.holes if hole.part == planned.target]
    if not holes:
        return _not_evaluable(planned, "no holes were detected in the asserted target")
    worst = max(
        KERNEL_CONSTRUCTED_DIMENSION.deviation(hole.diameter_mm, planned.expected["value_mm"])
        for hole in holes
    )
    passed = worst <= KERNEL_CONSTRUCTED_DIMENSION.value_mm
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={"diameters_mm": [hole.diameter_mm for hole in holes]},
        tolerance=KERNEL_CONSTRUCTED_DIMENSION.model_dump(),
        absolute_error=worst,
        evidence_source="find_holes_kernel_records",
    )


def _evaluate_hole_spacing(planned: Any, observations: GeometryObservations) -> AssertionResult:
    if observations.holes_error:
        return _not_evaluable(planned, "hole recognition failed inside the kernel session")
    holes = [hole for hole in observations.holes if hole.part == planned.target]
    if len(holes) != 2:
        return _not_evaluable(
            planned,
            f"hole spacing is defined for exactly two detected holes; found {len(holes)}",
        )
    first, second = holes
    distance = math.sqrt(
        (first.center_x_mm - second.center_x_mm) ** 2
        + (first.center_y_mm - second.center_y_mm) ** 2
        + (first.center_z_mm - second.center_z_mm) ** 2
    )
    return _numeric_result(planned, distance, "find_holes_center_distance")


def _evaluate_component_count(planned: Any, observations: GeometryObservations) -> AssertionResult:
    prefix = planned.expected["prefix"]
    count = sum(1 for name in observations.part_names if name.startswith(prefix))
    passed = DISCRETE_EXACT.satisfies(count, planned.expected["count"])
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={"count": count},
        tolerance=DISCRETE_EXACT.model_dump(),
        absolute_error=None if passed else float(abs(count - planned.expected["count"])),
        evidence_source="registry_targets_census",
    )


def _evaluate_cylinder_diameter(
    planned: Any, observations: GeometryObservations
) -> AssertionResult:
    census = observations.cylinders.get(planned.target)
    if census is None:
        return _not_evaluable(planned, f"no cylinder census exists for target {planned.target!r}")
    expected_diameter = planned.expected["diameter_mm"]
    minimum_count = planned.expected["minimum_count"]
    matching = [
        entry
        for entry in census
        if KERNEL_CONSTRUCTED_DIMENSION.deviation(entry.radius_mm * 2.0, expected_diameter)
        <= KERNEL_CONSTRUCTED_DIMENSION.value_mm
    ]
    total_faces = sum(entry.face_count for entry in matching)
    passed = total_faces >= minimum_count
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={
            "matching_face_count": total_faces,
            "cylinders": [{"radius_mm": e.radius_mm, "face_count": e.face_count} for e in census],
        },
        tolerance=KERNEL_CONSTRUCTED_DIMENSION.model_dump(),
        absolute_error=(0.0 if passed else float(max(0.0, minimum_count - total_faces))),
        evidence_source="kernel_cylinder_face_census",
    )


def _evaluate_hole_center_radius(
    planned: Any, observations: GeometryObservations
) -> AssertionResult:
    holes = [hole for hole in observations.holes if hole.part == planned.target]
    minimum_radius = planned.expected.get("minimum_radius_mm")
    if minimum_radius is not None:
        holes = [
            hole
            for hole in holes
            if math.sqrt(hole.center_x_mm**2 + hole.center_y_mm**2) >= minimum_radius
        ]
    if not holes:
        return _not_evaluable(planned, "no holes were detected in the asserted target")
    deviations = [
        KERNEL_CONSTRUCTED_DIMENSION.deviation(
            math.sqrt(hole.center_x_mm**2 + hole.center_y_mm**2),
            planned.expected["radius_mm"],
        )
        for hole in holes
    ]
    worst = max(deviations)
    passed = worst <= KERNEL_CONSTRUCTED_DIMENSION.value_mm
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={
            "center_radii_mm": [round(d + 0.0, 9) for d in deviations],
            "hole_count": len(holes),
        },
        tolerance=KERNEL_CONSTRUCTED_DIMENSION.model_dump(),
        absolute_error=worst,
        evidence_source="find_holes_center_radial_distance",
    )


def _evaluate_component_present(
    planned: Any, observations: GeometryObservations
) -> AssertionResult:
    present = planned.target in observations.part_names
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if present else "fail",
        expected=dict(planned.expected),
        actual={"present": present},
        tolerance=DISCRETE_EXACT.model_dump(),
        absolute_error=None if present else 1.0,
        evidence_source="named_part_census",
    )


def _evaluate_part_center_radius(
    planned: Any, observations: GeometryObservations
) -> AssertionResult:
    bbox = observations.bounding_boxes.get(planned.target)
    if bbox is None:
        return _missing_target(planned, planned.target)
    radius = math.sqrt(bbox.center_x_mm**2 + bbox.center_y_mm**2)
    deviation = KERNEL_CONSTRUCTED_DIMENSION.deviation(radius, planned.expected["radius_mm"])
    passed = deviation <= KERNEL_CONSTRUCTED_DIMENSION.value_mm
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={"center_radius_mm": radius},
        tolerance=KERNEL_CONSTRUCTED_DIMENSION.model_dump(),
        absolute_error=deviation,
        evidence_source="world_bbox_center_radial_distance",
    )


def _evaluate_angular_spacing(planned: Any, observations: GeometryObservations) -> AssertionResult:
    prefix = planned.expected["prefix"]
    expected_deg = planned.expected["degrees"]
    members = [
        bbox
        for name, bbox in sorted(observations.bounding_boxes.items())
        if name.startswith(prefix)
    ]
    if len(members) < 2:
        return _not_evaluable(
            planned, f"angular spacing needs >=2 matching instances; found {len(members)}"
        )
    angles = sorted(
        math.degrees(math.atan2(bb.center_y_mm, bb.center_x_mm)) % 360.0 for bb in members
    )
    worst = 0.0
    for index in range(len(angles)):
        next_angle = angles[(index + 1) % len(angles)]
        step = next_angle - angles[index]
        if step <= 0.0:
            step += 360.0
        deviation = abs(step - expected_deg)
        if deviation > 180.0:
            deviation = 360.0 - deviation
        worst = max(worst, deviation)
    from opencad_generation.tolerance import ANGULAR_TOLERANCE_DEG

    passed = worst <= ANGULAR_TOLERANCE_DEG
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={"instance_count": len(angles), "worst_deviation_deg": round(worst + 0.0, 9)},
        tolerance={"mode": "absolute", "value": ANGULAR_TOLERANCE_DEG, "unit": "deg"},
        absolute_error=worst,
        evidence_source="world_bbox_center_angles_sorted_wraparound",
    )


def _evaluate_volume_benchmark(
    observations: GeometryObservations,
    volume_target: str,
    expected_value: float,
    relative_tolerance: float,
) -> AssertionResult:
    class _Planned:
        assertion_id = "analytic_volume_benchmark"
        kind = "volume_benchmark"
        target = volume_target
        expected = {"value_mm3": expected_value}

    volume_observation = observations.volumes.get(volume_target)
    if volume_observation is None:
        return _not_evaluable(_Planned(), "target volume was not observed")
    volume = volume_observation.volume_mm3
    allowed = max(relative_tolerance * abs(expected_value), VOLUME_ABSOLUTE_FLOOR_MM3)
    deviation = abs(volume - expected_value)
    passed = deviation <= allowed
    return AssertionResult(
        assertion_id=_Planned.assertion_id,
        kind=_Planned.kind,
        target=volume_target,
        status="pass" if passed else "fail",
        expected=dict(_Planned.expected),
        actual={"volume_mm3": volume},
        tolerance={
            "mode": "relative",
            "value": relative_tolerance,
            "floor_mm3": VOLUME_ABSOLUTE_FLOOR_MM3,
        },
        absolute_error=deviation,
        evidence_source="kernel_volume_vs_analytic",
    )


def _numeric_result(planned: Any, actual: float, evidence_source: str) -> AssertionResult:
    deviation = KERNEL_CONSTRUCTED_DIMENSION.deviation(actual, planned.expected["value_mm"])
    passed = deviation <= KERNEL_CONSTRUCTED_DIMENSION.value_mm
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="pass" if passed else "fail",
        expected=dict(planned.expected),
        actual={"value_mm": actual, **_axis_field(planned)},
        tolerance=KERNEL_CONSTRUCTED_DIMENSION.model_dump(),
        absolute_error=deviation,
        evidence_source=evidence_source,
    )


def _axis_field(planned: Any) -> dict[str, Any]:
    axis = planned.expected.get("axis")
    if axis is None:
        return {}
    return {"axis": axis}


def _missing_target(planned: Any, target: str) -> AssertionResult:
    return _not_evaluable(planned, f"no observation exists for target {target!r}")


def _not_evaluable(planned: Any, reason: str) -> AssertionResult:
    return AssertionResult(
        assertion_id=planned.assertion_id,
        kind=planned.kind,
        target=planned.target,
        status="not_evaluable",
        expected=dict(planned.expected),
        actual=None,
        tolerance={},
        absolute_error=None,
        evidence_source=f"not_evaluable: {reason}",
    )
