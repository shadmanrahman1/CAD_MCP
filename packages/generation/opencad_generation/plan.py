"""Compilation of DesignSpec assertions into a deduplicated verification plan."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from opencad_designspec.spec import (
    AngularSpacingAssertion,
    BoundingBoxAssertion,
    ComponentCountAssertion,
    ComponentPresentAssertion,
    CylindricalDiameterPresentAssertion,
    DesignSpec,
    HoleCenterRadiusAssertion,
    HoleCountAssertion,
    HoleDiameterAssertion,
    HoleSpacingAssertion,
    PartCenterRadiusAssertion,
    WallThicknessAssertion,
)
from opencad_protocol.validation import ProtocolValidationError


@dataclass(frozen=True)
class PlannedAssertion:
    assertion_id: str
    kind: str
    target: str
    expected: dict[str, Any]
    tolerance_profile: str


@dataclass(frozen=True)
class ObservationRequest:
    """One deduplicated kernel observation shared by many assertions."""

    kind: str
    target: str


@dataclass(frozen=True)
class VerificationPlan:
    design_id: str
    recipe_id: str
    planned: tuple[PlannedAssertion, ...]
    required_observations: tuple[ObservationRequest, ...]


def compile_plan(spec: DesignSpec, recipe_id: str, *, volume_target: str) -> VerificationPlan:
    planned: list[PlannedAssertion] = []
    requests: list[ObservationRequest] = []
    assembly_target = volume_target

    def require(kind: str, target: str) -> None:
        request = ObservationRequest(kind=kind, target=target)
        if request not in requests:
            requests.append(request)

    for index, assertion in enumerate(spec.assertions):
        assertion_id = f"{assertion.assertion}_{index:02d}"
        if isinstance(assertion, BoundingBoxAssertion):
            bbox_target = assertion.target_component or assembly_target
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="bounding_length",
                    target=bbox_target,
                    expected={"axis": "x", "value_mm": float(assertion.length_mm)},
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            planned.append(
                PlannedAssertion(
                    assertion_id=f"{assertion_id}_w",
                    kind="bounding_width",
                    target=bbox_target,
                    expected={"axis": "y", "value_mm": float(assertion.width_mm)},
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            planned.append(
                PlannedAssertion(
                    assertion_id=f"{assertion_id}_h",
                    kind="bounding_height",
                    target=bbox_target,
                    expected={"axis": "z", "value_mm": float(assertion.height_mm)},
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("bounding_box", bbox_target)
        elif isinstance(assertion, WallThicknessAssertion):
            target = _resolve_thickness_target(spec)
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="dimension_from_bbox_axis",
                    target=target,
                    expected={"axis": "z", "value_mm": float(assertion.thickness_mm)},
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("bounding_box", target)
        elif isinstance(assertion, HoleCountAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="hole_count",
                    target=assembly_target,
                    expected={"count": int(assertion.count)},
                    tolerance_profile="discrete_exact",
                )
            )
            require("holes", assembly_target)
        elif isinstance(assertion, HoleDiameterAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="hole_diameter_all",
                    target=assembly_target,
                    expected={"value_mm": float(assertion.diameter_mm)},
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("holes", assembly_target)
        elif isinstance(assertion, HoleSpacingAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="hole_center_spacing",
                    target=assembly_target,
                    expected={"value_mm": float(assertion.spacing_mm)},
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("holes", assembly_target)
        elif isinstance(assertion, CylindricalDiameterPresentAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="cylinder_diameter_present",
                    target=assertion.target_component,
                    expected={
                        "diameter_mm": float(assertion.diameter_mm),
                        "minimum_count": int(assertion.minimum_count),
                    },
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("bounding_box", assertion.target_component)
        elif isinstance(assertion, HoleCenterRadiusAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="hole_center_radius",
                    target=assertion.target_component,
                    expected={
                        "radius_mm": float(assertion.radius_mm),
                        "minimum_radius_mm": (
                            float(assertion.minimum_radius_mm)
                            if assertion.minimum_radius_mm is not None
                            else None
                        ),
                    },
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("holes", assertion.target_component)
        elif isinstance(assertion, ComponentCountAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="component_count_prefix",
                    target=assertion.name_prefix,
                    expected={"count": int(assertion.count), "prefix": assertion.name_prefix},
                    tolerance_profile="discrete_exact",
                )
            )
        elif isinstance(assertion, ComponentPresentAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="component_present_named",
                    target=assertion.target_component,
                    expected={"name": assertion.target_component},
                    tolerance_profile="discrete_exact",
                )
            )
        elif isinstance(assertion, PartCenterRadiusAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="part_center_radius",
                    target=assertion.target_component,
                    expected={"radius_mm": float(assertion.radius_mm)},
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("bounding_box", assertion.target_component)
        elif isinstance(assertion, AngularSpacingAssertion):
            planned.append(
                PlannedAssertion(
                    assertion_id=assertion_id,
                    kind="angular_spacing_prefix",
                    target=assertion.target_prefix,
                    expected={
                        "degrees": float(assertion.degrees),
                        "prefix": assertion.target_prefix,
                    },
                    tolerance_profile="kernel_constructed_dimension",
                )
            )
            require("part_names", "*")
        else:  # pragma: no cover - closed set enforced by DesignSpec
            raise ValueError(f"unsupported assertion kind: {assertion.assertion}")

    return VerificationPlan(
        design_id=spec.design_id,
        recipe_id=recipe_id,
        planned=tuple(planned),
        required_observations=tuple(requests),
    )


def _resolve_thickness_target(spec: DesignSpec) -> str:
    if not spec.components:
        raise ProtocolValidationError(
            "wall_thickness assertion requires at least one declared component"
        )
    panel = next(
        (
            component
            for component in spec.components
            if component.kind == "panel" and component.quantity >= 1
        ),
        None,
    )
    if panel is not None:
        return panel.component_id
    return spec.components[0].component_id
