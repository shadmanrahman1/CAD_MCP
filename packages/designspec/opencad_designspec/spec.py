"""Strict, model-neutral DesignSpec v0.1 contract.

The DesignSpec is the structured design contract between natural-language
interpretation and deterministic geometry execution. It carries named
parameters with bounds and defaults, a closed component vocabulary with
feature intent, typed dimensional assertions consumed by the verifier, and
output requirements. Unknown fields are rejected; every dimension is an
explicit finite float in millimetres within bounded ranges.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_bool,
    require_string,
)

from opencad_designspec.limits import (
    COMPONENT_ID,
    COMPONENT_KINDS,
    DESIGN_ID,
    DESIGN_SPEC_SCHEMA_VERSION,
    DESIGN_SPEC_UNIT,
    FAMILIES,
    MAX_ASSERTIONS,
    MAX_COMPONENT_QUANTITY,
    MAX_COMPONENTS,
    MAX_DESCRIPTION_CHARS,
    MAX_DESIGN_ID_LENGTH,
    MAX_LINEAR_MM,
    MAX_PARAMETER_NAME_LENGTH,
    MAX_PARAMETERS,
    PARAMETER_NAME,
)


def _require_positive_mm(value: Any, key: str) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise ProtocolValidationError(f"{key} must be a finite float")
    if not 0.0 < value <= MAX_LINEAR_MM:
        raise ProtocolValidationError(f"{key} is outside the bounded millimetre range")
    return value


def _require_positive_mm_allow_zero(value: Any, key: str) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise ProtocolValidationError(f"{key} must be a finite float")
    if not 0.0 <= value <= MAX_LINEAR_MM:
        raise ProtocolValidationError(f"{key} is outside the bounded millimetre range")
    return value


def _require_parameter_name(value: str) -> str:
    if len(value) > MAX_PARAMETER_NAME_LENGTH or PARAMETER_NAME.fullmatch(value) is None:
        raise ProtocolValidationError(f"parameter name is invalid: {value!r}")
    return value


@dataclass(frozen=True)
class ParameterDefinition:
    name: str
    description: str
    minimum: float
    maximum: float
    default: float

    @classmethod
    def model_validate(cls, payload: Any) -> ParameterDefinition:
        mapping = ensure_mapping(payload, "ParameterDefinition")
        reject_unknown_fields(
            mapping, {"name", "description", "minimum", "maximum", "default"}, "ParameterDefinition"
        )
        name = _require_parameter_name(require_string(mapping, "name"))
        minimum = _require_positive_mm(mapping.get("minimum"), "minimum")
        maximum = _require_positive_mm(mapping.get("maximum"), "maximum")
        default = _require_positive_mm(mapping.get("default"), "default")
        if minimum > maximum:
            raise ProtocolValidationError(f"parameter {name} has an inverted range")
        if not minimum <= default <= maximum:
            raise ProtocolValidationError(f"parameter {name} default is outside its range")
        return cls(
            name=name,
            description=require_string(
                mapping, "description", min_length=1, max_length=MAX_DESCRIPTION_CHARS
            ),
            minimum=minimum,
            maximum=maximum,
            default=default,
        )

    def model_dump(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "default": self.default,
        }


@dataclass(frozen=True)
class ComponentSpec:
    component_id: str
    kind: str
    quantity: int
    parameter_refs: tuple[str, ...]

    @classmethod
    def model_validate(cls, payload: Any) -> ComponentSpec:
        mapping = ensure_mapping(payload, "ComponentSpec")
        reject_unknown_fields(
            mapping,
            {"component_id", "kind", "quantity", "parameter_refs"},
            "ComponentSpec",
        )
        component_id = require_string(mapping, "component_id", max_length=MAX_PARAMETER_NAME_LENGTH)
        if COMPONENT_ID.fullmatch(component_id) is None:
            raise ProtocolValidationError(f"component id is invalid: {component_id!r}")
        kind = require_string(mapping, "kind")
        if kind not in COMPONENT_KINDS:
            raise ProtocolValidationError(f"component kind is unknown: {kind!r}")
        quantity = mapping.get("quantity")
        if (
            type(quantity) is not int
            or isinstance(quantity, bool)
            or not 1 <= quantity <= MAX_COMPONENT_QUANTITY
        ):
            raise ProtocolValidationError(f"component {component_id} quantity is invalid")
        refs = mapping.get("parameter_refs")
        if not isinstance(refs, list) or any(not isinstance(item, str) for item in refs):
            raise ProtocolValidationError(f"component {component_id} parameter_refs are invalid")
        return cls(
            component_id=component_id,
            kind=kind,
            quantity=quantity,
            parameter_refs=tuple(_require_parameter_name(item) for item in refs),
        )

    def model_dump(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "kind": self.kind,
            "quantity": self.quantity,
            "parameter_refs": list(self.parameter_refs),
        }


@dataclass(frozen=True)
class BoundingBoxAssertion:
    length_mm: float
    width_mm: float
    height_mm: float
    target_component: str | None = None
    assertion: str = "bounding_box"

    @classmethod
    def model_validate(cls, payload: Any) -> BoundingBoxAssertion:
        mapping = ensure_mapping(payload, "BoundingBoxAssertion")
        reject_unknown_fields(
            mapping,
            {
                "assertion",
                "length_mm",
                "width_mm",
                "height_mm",
                "target_component",
            },
            "BoundingBoxAssertion",
        )
        if require_string(mapping, "assertion") != "bounding_box":
            raise ProtocolValidationError("assertion discriminator is invalid")
        target_component: str | None = None
        if "target_component" in mapping and mapping.get("target_component") is not None:
            candidate = require_string(
                mapping, "target_component", max_length=MAX_PARAMETER_NAME_LENGTH
            )
            if COMPONENT_ID.fullmatch(candidate) is None:
                raise ProtocolValidationError(
                    f"bounding_box target component is invalid: {candidate!r}"
                )
            target_component = candidate
        return cls(
            length_mm=_require_positive_mm(mapping.get("length_mm"), "length_mm"),
            width_mm=_require_positive_mm(mapping.get("width_mm"), "width_mm"),
            height_mm=_require_positive_mm(mapping.get("height_mm"), "height_mm"),
            target_component=target_component,
        )

    def model_dump(self) -> dict[str, Any]:
        payload = {
            "assertion": self.assertion,
            "length_mm": self.length_mm,
            "width_mm": self.width_mm,
            "height_mm": self.height_mm,
        }
        if self.target_component is not None:
            payload["target_component"] = self.target_component
        return payload


@dataclass(frozen=True)
class CylindricalDiameterPresentAssertion:
    target_component: str
    diameter_mm: float
    minimum_count: int
    assertion: str = "cylindrical_diameter_present"

    @classmethod
    def model_validate(cls, payload: Any) -> CylindricalDiameterPresentAssertion:
        mapping = ensure_mapping(payload, "CylindricalDiameterPresentAssertion")
        reject_unknown_fields(
            mapping,
            {"assertion", "target_component", "diameter_mm", "minimum_count"},
            "CylindricalDiameterPresentAssertion",
        )
        if require_string(mapping, "assertion") != "cylindrical_diameter_present":
            raise ProtocolValidationError("assertion discriminator is invalid")
        target = require_string(mapping, "target_component", max_length=MAX_PARAMETER_NAME_LENGTH)
        if COMPONENT_ID.fullmatch(target) is None:
            raise ProtocolValidationError(f"cylinder target component is invalid: {target!r}")
        count = mapping.get("minimum_count")
        if type(count) is not int or isinstance(count, bool) or not 1 <= count <= 64:
            raise ProtocolValidationError("cylindrical minimum_count is invalid")
        return cls(
            target_component=target,
            diameter_mm=_require_positive_mm(mapping.get("diameter_mm"), "diameter_mm"),
            minimum_count=count,
        )

    def model_dump(self) -> dict[str, Any]:
        return {
            "assertion": self.assertion,
            "target_component": self.target_component,
            "diameter_mm": self.diameter_mm,
            "minimum_count": self.minimum_count,
        }


@dataclass(frozen=True)
class HoleCenterRadiusAssertion:
    target_component: str
    radius_mm: float
    minimum_radius_mm: float | None = None
    assertion: str = "hole_center_radius"

    @classmethod
    def model_validate(cls, payload: Any) -> HoleCenterRadiusAssertion:
        mapping = ensure_mapping(payload, "HoleCenterRadiusAssertion")
        reject_unknown_fields(
            mapping,
            {"assertion", "target_component", "radius_mm", "minimum_radius_mm"},
            "HoleCenterRadiusAssertion",
        )
        if require_string(mapping, "assertion") != "hole_center_radius":
            raise ProtocolValidationError("assertion discriminator is invalid")
        target = require_string(mapping, "target_component", max_length=MAX_PARAMETER_NAME_LENGTH)
        if COMPONENT_ID.fullmatch(target) is None:
            raise ProtocolValidationError(f"radius target component is invalid: {target!r}")
        minimum_radius: float | None = None
        if mapping.get("minimum_radius_mm") is not None:
            minimum_radius = _require_positive_mm(
                mapping.get("minimum_radius_mm"), "minimum_radius_mm"
            )
        return cls(
            target_component=target,
            radius_mm=_require_positive_mm(mapping.get("radius_mm"), "radius_mm"),
            minimum_radius_mm=minimum_radius,
        )

    def model_dump(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "assertion": self.assertion,
            "target_component": self.target_component,
            "radius_mm": self.radius_mm,
        }
        if self.minimum_radius_mm is not None:
            payload["minimum_radius_mm"] = self.minimum_radius_mm
        return payload


@dataclass(frozen=True)
class HoleCountAssertion:
    count: int
    assertion: str = "hole_count"

    @classmethod
    def model_validate(cls, payload: Any) -> HoleCountAssertion:
        mapping = ensure_mapping(payload, "HoleCountAssertion")
        reject_unknown_fields(mapping, {"assertion", "count"}, "HoleCountAssertion")
        if require_string(mapping, "assertion") != "hole_count":
            raise ProtocolValidationError("assertion discriminator is invalid")
        count = mapping.get("count")
        if type(count) is not int or isinstance(count, bool) or not 0 <= count <= 256:
            raise ProtocolValidationError("hole count assertion is invalid")
        return cls(count=count)

    def model_dump(self) -> dict[str, Any]:
        return {"assertion": self.assertion, "count": self.count}


@dataclass(frozen=True)
class HoleDiameterAssertion:
    diameter_mm: float
    assertion: str = "hole_diameter"

    @classmethod
    def model_validate(cls, payload: Any) -> HoleDiameterAssertion:
        mapping = ensure_mapping(payload, "HoleDiameterAssertion")
        reject_unknown_fields(mapping, {"assertion", "diameter_mm"}, "HoleDiameterAssertion")
        if require_string(mapping, "assertion") != "hole_diameter":
            raise ProtocolValidationError("assertion discriminator is invalid")
        return cls(diameter_mm=_require_positive_mm(mapping.get("diameter_mm"), "diameter_mm"))

    def model_dump(self) -> dict[str, Any]:
        return {"assertion": self.assertion, "diameter_mm": self.diameter_mm}


@dataclass(frozen=True)
class HoleSpacingAssertion:
    spacing_mm: float
    assertion: str = "hole_spacing"

    @classmethod
    def model_validate(cls, payload: Any) -> HoleSpacingAssertion:
        mapping = ensure_mapping(payload, "HoleSpacingAssertion")
        reject_unknown_fields(mapping, {"assertion", "spacing_mm"}, "HoleSpacingAssertion")
        if require_string(mapping, "assertion") != "hole_spacing":
            raise ProtocolValidationError("assertion discriminator is invalid")
        return cls(spacing_mm=_require_positive_mm(mapping.get("spacing_mm"), "spacing_mm"))

    def model_dump(self) -> dict[str, Any]:
        return {"assertion": self.assertion, "spacing_mm": self.spacing_mm}


@dataclass(frozen=True)
class WallThicknessAssertion:
    thickness_mm: float
    assertion: str = "wall_thickness"

    @classmethod
    def model_validate(cls, payload: Any) -> WallThicknessAssertion:
        mapping = ensure_mapping(payload, "WallThicknessAssertion")
        reject_unknown_fields(mapping, {"assertion", "thickness_mm"}, "WallThicknessAssertion")
        if require_string(mapping, "assertion") != "wall_thickness":
            raise ProtocolValidationError("assertion discriminator is invalid")
        return cls(thickness_mm=_require_positive_mm(mapping.get("thickness_mm"), "thickness_mm"))

    def model_dump(self) -> dict[str, Any]:
        return {"assertion": self.assertion, "thickness_mm": self.thickness_mm}


@dataclass(frozen=True)
class ComponentCountAssertion:
    name_prefix: str
    count: int
    assertion: str = "component_count"

    @classmethod
    def model_validate(cls, payload: Any) -> ComponentCountAssertion:
        mapping = ensure_mapping(payload, "ComponentCountAssertion")
        reject_unknown_fields(
            mapping, {"assertion", "name_prefix", "count"}, "ComponentCountAssertion"
        )
        if require_string(mapping, "assertion") != "component_count":
            raise ProtocolValidationError("assertion discriminator is invalid")
        prefix = require_string(mapping, "name_prefix", max_length=MAX_PARAMETER_NAME_LENGTH)
        if COMPONENT_ID.fullmatch(prefix) is None:
            raise ProtocolValidationError(f"component name prefix is invalid: {prefix!r}")
        count = mapping.get("count")
        if type(count) is not int or isinstance(count, bool) or not 0 <= count <= 256:
            raise ProtocolValidationError("component count assertion is invalid")
        return cls(name_prefix=prefix, count=count)

    def model_dump(self) -> dict[str, Any]:
        return {
            "assertion": self.assertion,
            "name_prefix": self.name_prefix,
            "count": self.count,
        }


@dataclass(frozen=True)
class ComponentPresentAssertion:
    target_component: str
    assertion: str = "component_present"

    @classmethod
    def model_validate(cls, payload: Any) -> ComponentPresentAssertion:
        mapping = ensure_mapping(payload, "ComponentPresentAssertion")
        reject_unknown_fields(
            mapping, {"assertion", "target_component"}, "ComponentPresentAssertion"
        )
        if require_string(mapping, "assertion") != "component_present":
            raise ProtocolValidationError("assertion discriminator is invalid")
        target = require_string(mapping, "target_component", max_length=MAX_PARAMETER_NAME_LENGTH)
        if COMPONENT_ID.fullmatch(target) is None:
            raise ProtocolValidationError(f"component target is invalid: {target!r}")
        return cls(target_component=target)

    def model_dump(self) -> dict[str, Any]:
        return {"assertion": self.assertion, "target_component": self.target_component}


@dataclass(frozen=True)
class PartCenterRadiusAssertion:
    target_component: str
    radius_mm: float
    assertion: str = "part_center_radius"

    @classmethod
    def model_validate(cls, payload: Any) -> PartCenterRadiusAssertion:
        mapping = ensure_mapping(payload, "PartCenterRadiusAssertion")
        reject_unknown_fields(
            mapping,
            {"assertion", "target_component", "radius_mm"},
            "PartCenterRadiusAssertion",
        )
        if require_string(mapping, "assertion") != "part_center_radius":
            raise ProtocolValidationError("assertion discriminator is invalid")
        target = require_string(mapping, "target_component", max_length=MAX_PARAMETER_NAME_LENGTH)
        if COMPONENT_ID.fullmatch(target) is None:
            raise ProtocolValidationError(f"center target component is invalid: {target!r}")
        return cls(
            target_component=target,
            radius_mm=_require_positive_mm_allow_zero(mapping.get("radius_mm"), "radius_mm"),
        )

    def model_dump(self) -> dict[str, Any]:
        return {
            "assertion": self.assertion,
            "target_component": self.target_component,
            "radius_mm": self.radius_mm,
        }


@dataclass(frozen=True)
class AngularSpacingAssertion:
    target_prefix: str
    degrees: float
    assertion: str = "angular_spacing"

    @classmethod
    def model_validate(cls, payload: Any) -> AngularSpacingAssertion:
        mapping = ensure_mapping(payload, "AngularSpacingAssertion")
        reject_unknown_fields(
            mapping,
            {"assertion", "target_prefix", "degrees"},
            "AngularSpacingAssertion",
        )
        if require_string(mapping, "assertion") != "angular_spacing":
            raise ProtocolValidationError("assertion discriminator is invalid")
        prefix = require_string(mapping, "target_prefix", max_length=MAX_PARAMETER_NAME_LENGTH)
        if COMPONENT_ID.fullmatch(prefix) is None:
            raise ProtocolValidationError(f"angular prefix is invalid: {prefix!r}")
        degrees = mapping.get("degrees")
        if type(degrees) is not float or not math.isfinite(degrees) or not 0.0 < degrees < 360.0:
            raise ProtocolValidationError("angular spacing must be finite degrees in (0,360)")
        return cls(target_prefix=prefix, degrees=degrees)

    def model_dump(self) -> dict[str, Any]:
        return {
            "assertion": self.assertion,
            "target_prefix": self.target_prefix,
            "degrees": self.degrees,
        }


Assertion = (
    BoundingBoxAssertion
    | HoleCountAssertion
    | HoleDiameterAssertion
    | HoleSpacingAssertion
    | WallThicknessAssertion
    | ComponentCountAssertion
    | CylindricalDiameterPresentAssertion
    | HoleCenterRadiusAssertion
    | ComponentPresentAssertion
    | PartCenterRadiusAssertion
    | AngularSpacingAssertion
)

_ASSERTION_TYPES: Mapping[str, type] = {
    "bounding_box": BoundingBoxAssertion,
    "hole_count": HoleCountAssertion,
    "hole_diameter": HoleDiameterAssertion,
    "hole_spacing": HoleSpacingAssertion,
    "wall_thickness": WallThicknessAssertion,
    "component_count": ComponentCountAssertion,
    "cylindrical_diameter_present": CylindricalDiameterPresentAssertion,
    "hole_center_radius": HoleCenterRadiusAssertion,
    "component_present": ComponentPresentAssertion,
    "part_center_radius": PartCenterRadiusAssertion,
    "angular_spacing": AngularSpacingAssertion,
}


def _validate_assertion(payload: Any) -> Assertion:
    mapping = ensure_mapping(payload, "Assertion")
    discriminator = mapping.get("assertion")
    assertion_type = _ASSERTION_TYPES.get(discriminator) if isinstance(discriminator, str) else None
    if assertion_type is None:
        raise ProtocolValidationError(f"assertion kind is unknown: {discriminator!r}")
    return assertion_type.model_validate(mapping)


@dataclass(frozen=True)
class OutputRequirements:
    step: bool
    stl: bool
    preview_svg: bool

    @classmethod
    def model_validate(cls, payload: Any) -> OutputRequirements:
        mapping = ensure_mapping(payload, "OutputRequirements")
        reject_unknown_fields(mapping, {"step", "stl", "preview_svg"}, "OutputRequirements")
        return cls(
            step=require_bool(mapping, "step"),
            stl=require_bool(mapping, "stl"),
            preview_svg=require_bool(mapping, "preview_svg"),
        )

    def model_dump(self) -> dict[str, Any]:
        return {"step": self.step, "stl": self.stl, "preview_svg": self.preview_svg}


@dataclass(frozen=True)
class DesignSpec:
    schema_version: str
    design_id: str
    family: str
    description: str
    parameters: tuple[ParameterDefinition, ...]
    components: tuple[ComponentSpec, ...]
    assertions: tuple[Assertion, ...]
    outputs: OutputRequirements

    @classmethod
    def model_validate(cls, payload: Any) -> DesignSpec:
        mapping = ensure_mapping(payload, "DesignSpec")
        reject_unknown_fields(
            mapping,
            {
                "schema_version",
                "design_id",
                "units",
                "family",
                "description",
                "parameters",
                "components",
                "assertions",
                "outputs",
            },
            "DesignSpec",
        )
        if require_string(mapping, "schema_version") != DESIGN_SPEC_SCHEMA_VERSION:
            raise ProtocolValidationError("design spec schema version is unsupported")
        design_id = require_string(mapping, "design_id", max_length=MAX_DESIGN_ID_LENGTH)
        if DESIGN_ID.fullmatch(design_id) is None:
            raise ProtocolValidationError(f"design id is invalid: {design_id!r}")
        family = require_string(mapping, "family")
        if family not in FAMILIES:
            raise ProtocolValidationError(f"design family is unknown: {family!r}")
        if require_string(mapping, "units") != DESIGN_SPEC_UNIT:
            raise ProtocolValidationError("only the millimetre unit is supported in v0.1")

        raw_parameters = mapping.get("parameters")
        if not isinstance(raw_parameters, list) or not 1 <= len(raw_parameters) <= MAX_PARAMETERS:
            raise ProtocolValidationError("parameters must be a non-empty bounded list")
        parameters = tuple(ParameterDefinition.model_validate(item) for item in raw_parameters)
        names = [item.name for item in parameters]
        if len(set(names)) != len(names):
            raise ProtocolValidationError("parameter names must be unique")

        raw_components = mapping.get("components")
        if not isinstance(raw_components, list) or len(raw_components) > MAX_COMPONENTS:
            raise ProtocolValidationError("components must be a bounded list")
        components = tuple(ComponentSpec.model_validate(item) for item in raw_components)
        component_ids = [item.component_id for item in components]
        if len(set(component_ids)) != len(component_ids):
            raise ProtocolValidationError("component ids must be unique")

        known_names = set(names)
        for component in components:
            for ref in component.parameter_refs:
                if ref not in known_names:
                    raise ProtocolValidationError(
                        f"component {component.component_id} references unknown parameter {ref}"
                    )

        raw_assertions = mapping.get("assertions")
        if not isinstance(raw_assertions, list) or not 1 <= len(raw_assertions) <= MAX_ASSERTIONS:
            raise ProtocolValidationError("assertions must be a non-empty bounded list")
        assertions = tuple(_validate_assertion(item) for item in raw_assertions)

        return cls(
            schema_version=DESIGN_SPEC_SCHEMA_VERSION,
            design_id=design_id,
            family=family,
            description=require_string(
                mapping, "description", min_length=1, max_length=MAX_DESCRIPTION_CHARS
            ),
            parameters=parameters,
            components=components,
            assertions=assertions,
            outputs=OutputRequirements.model_validate(require_dict_field(mapping, "outputs")),
        )

    def model_dump(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "design_id": self.design_id,
            "units": DESIGN_SPEC_UNIT,
            "family": self.family,
            "description": self.description,
            "parameters": [item.model_dump() for item in self.parameters],
            "components": [item.model_dump() for item in self.components],
            "assertions": [item.model_dump() for item in self.assertions],
            "outputs": self.outputs.model_dump(),
        }

    def validate_values(self, values: Mapping[str, Any]) -> dict[str, float]:
        """Validate a complete parameter value set against this spec's definitions."""
        resolved: dict[str, float] = {}
        for definition in self.parameters:
            if definition.name not in values:
                raise ProtocolValidationError(f"missing value for parameter {definition.name}")
        for name, raw in values.items():
            if name not in {item.name for item in self.parameters}:
                raise ProtocolValidationError(f"unknown parameter value: {name!r}")
            if type(raw) is not float or not math.isfinite(raw):
                raise ProtocolValidationError(f"parameter {name} must be a finite float")
            definition = next(item for item in self.parameters if item.name == name)
            if not definition.minimum <= raw <= definition.maximum:
                raise ProtocolValidationError(f"parameter {name} is outside its bounds")
            resolved[name] = raw
        return resolved

    def default_values(self) -> dict[str, float]:
        """The deterministic default parameter set for this spec."""
        return {item.name: item.default for item in self.parameters}


def require_dict_field(payload: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = payload.get(key)
    if not isinstance(value, Mapping):
        raise ProtocolValidationError(f"{key} must be an object")
    return value
