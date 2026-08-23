"""Immutable allowlist for bounded native FreeCAD property inspection.

Only constants declared in this module can reach FreeCAD's property APIs. The
registry contains no FreeCAD proxies and has no caller-selected access path.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal, TypeAlias

from opencad_protocol.object_inspection import (
    BooleanPropertyValue,
    PropertyValue,
    QuantityPropertyValue,
    canonical_quantity_display,
)

MAX_PROPERTIES_PER_TYPE = 16
MAX_QUANTITY_DISPLAY_BYTES = 32
MAX_LENGTH_MM = 1_000_000_000.0
MAX_ANGLE_DEG = 360.0

PropertyGroup: TypeAlias = Literal["dimensions", "state", "metadata"]
PropertyValueKind: TypeAlias = Literal["boolean", "quantity"]
InspectionClassification: TypeAlias = Literal["curated_properties", "metadata_only"]
CanonicalUnit: TypeAlias = Literal["mm", "deg"]

_PROPERTY_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_SUPPORTED_OBJECT_TYPE_IDS = frozenset(
    {
        "App::DocumentObjectGroup",
        "Part::Box",
        "Part::Cylinder",
        "PartDesign::Body",
        "PartDesign::Pad",
        "Sketcher::SketchObject",
    }
)


class RegistryDefinitionError(ValueError):
    """A static registry declaration violates the reviewed 006G contract."""


class PropertyReadError(RuntimeError):
    """A fixed property read failed closed with a stable, sanitized reason."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class PropertyDescriptor:
    """One immutable, fully specified native FreeCAD property read."""

    property_id: str
    label: str
    group: PropertyGroup
    source_name: str
    accepted_type_id: str
    value_kind: PropertyValueKind
    required: bool = True
    canonical_unit: CanonicalUnit | None = None
    minimum: float | None = None
    maximum: float | None = None
    max_canonical_encoded_bytes: int | None = None
    nullability: Literal["never"] = "never"
    type_probe: Literal["getTypeIdOfProperty"] = "getTypeIdOfProperty"
    value_reader: Literal["getPropertyByName"] = "getPropertyByName"
    quantity_converter: Literal["getValueAs"] | None = None
    quantity_scalar_attribute: Literal["Value"] | None = None
    canonicalization: Literal["unchanged", "float_negative_zero_to_zero"] = "unchanged"
    sanitizer: Literal["exact_boolean", "bounded_quantity"] = "exact_boolean"
    ordering_key: str | None = None
    future_write_classification: Literal["inspectable_only"] = "inspectable_only"

    def __post_init__(self) -> None:
        if type(self.property_id) is not str or _PROPERTY_ID.fullmatch(self.property_id) is None:
            raise RegistryDefinitionError("property_id must be stable lower-snake-case")
        if type(self.label) is not str or not self.label or len(self.label) > 64:
            raise RegistryDefinitionError("property label is invalid")
        if self.group not in {"dimensions", "state", "metadata"}:
            raise RegistryDefinitionError("property group is invalid")
        if type(self.source_name) is not str or not self.source_name:
            raise RegistryDefinitionError("property source name is invalid")
        if type(self.accepted_type_id) is not str or not self.accepted_type_id:
            raise RegistryDefinitionError("accepted property TypeId is invalid")
        if type(self.required) is not bool:
            raise RegistryDefinitionError("required must be an exact Boolean")
        if self.nullability != "never":
            raise RegistryDefinitionError("property nullability must be never")
        if self.type_probe != "getTypeIdOfProperty" or self.value_reader != "getPropertyByName":
            raise RegistryDefinitionError("property API declaration is invalid")
        if self.future_write_classification != "inspectable_only":
            raise RegistryDefinitionError("future-write classification is invalid")

        ordering_key = self.property_id if self.ordering_key is None else self.ordering_key
        if ordering_key != self.property_id:
            raise RegistryDefinitionError("ordering key must equal property_id")
        object.__setattr__(self, "ordering_key", ordering_key)

        if self.value_kind == "boolean":
            self._validate_boolean_definition()
        elif self.value_kind == "quantity":
            self._validate_quantity_definition()
        else:
            raise RegistryDefinitionError("property value kind is invalid")

    def _validate_boolean_definition(self) -> None:
        if self.accepted_type_id != "App::PropertyBool" or self.group != "state":
            raise RegistryDefinitionError("Boolean descriptor type or group is invalid")
        if any(
            value is not None
            for value in (
                self.canonical_unit,
                self.minimum,
                self.maximum,
                self.quantity_converter,
                self.quantity_scalar_attribute,
            )
        ):
            raise RegistryDefinitionError("Boolean descriptor cannot carry quantity fields")
        if self.canonicalization != "unchanged" or self.sanitizer != "exact_boolean":
            raise RegistryDefinitionError("Boolean canonicalization is invalid")
        maximum = (
            5 if self.max_canonical_encoded_bytes is None else self.max_canonical_encoded_bytes
        )
        if maximum != 5:
            raise RegistryDefinitionError("Boolean canonical encoded bound must be 5")
        object.__setattr__(self, "max_canonical_encoded_bytes", maximum)

    def _validate_quantity_definition(self) -> None:
        expected = {
            "App::PropertyLength": ("mm", 0.0, MAX_LENGTH_MM),
            "App::PropertyAngle": ("deg", 0.0, MAX_ANGLE_DEG),
        }.get(self.accepted_type_id)
        if expected is None or self.group != "dimensions":
            raise RegistryDefinitionError("quantity descriptor type or group is invalid")
        if (self.canonical_unit, self.minimum, self.maximum) != expected:
            raise RegistryDefinitionError("quantity descriptor unit or closed range is invalid")

        converter = "getValueAs" if self.quantity_converter is None else self.quantity_converter
        scalar = (
            "Value" if self.quantity_scalar_attribute is None else self.quantity_scalar_attribute
        )
        if converter != "getValueAs" or scalar != "Value":
            raise RegistryDefinitionError("quantity conversion API is invalid")
        object.__setattr__(self, "quantity_converter", converter)
        object.__setattr__(self, "quantity_scalar_attribute", scalar)
        if (
            self.canonicalization != "float_negative_zero_to_zero"
            or self.sanitizer != "bounded_quantity"
        ):
            raise RegistryDefinitionError("quantity canonicalization is invalid")
        maximum = (
            MAX_QUANTITY_DISPLAY_BYTES
            if self.max_canonical_encoded_bytes is None
            else self.max_canonical_encoded_bytes
        )
        if maximum != MAX_QUANTITY_DISPLAY_BYTES:
            raise RegistryDefinitionError("quantity canonical encoded bound must be 32")
        object.__setattr__(self, "max_canonical_encoded_bytes", maximum)

    def read_value(self, object_proxy: Any) -> PropertyValue:
        """Read and sanitize this exact constant property from a live proxy."""

        try:
            actual_type_id = object_proxy.getTypeIdOfProperty(self.source_name)
        except Exception as exc:
            raise PropertyReadError("property_type_probe_failed") from exc
        if actual_type_id is None:
            raise PropertyReadError("property_absent")
        if type(actual_type_id) is not str:
            raise PropertyReadError("property_type_mismatch")
        if actual_type_id == "":
            raise PropertyReadError("property_absent")
        if actual_type_id != self.accepted_type_id:
            raise PropertyReadError("property_type_mismatch")

        try:
            raw_value = object_proxy.getPropertyByName(self.source_name)
        except Exception as exc:
            raise PropertyReadError("property_value_read_failed") from exc
        if self.value_kind == "boolean":
            if type(raw_value) is not bool:
                raise PropertyReadError("property_value_invalid")
            return BooleanPropertyValue(value=raw_value)
        return self._read_quantity(raw_value)

    def _read_quantity(self, raw_value: Any) -> QuantityPropertyValue:
        unit = self.canonical_unit
        if unit not in {"mm", "deg"}:
            raise PropertyReadError("property_definition_invalid")
        try:
            converted = raw_value.getValueAs(unit)
            raw_number = converted.Value
        except Exception as exc:
            raise PropertyReadError("property_conversion_failed") from exc
        if type(raw_number) not in {int, float}:
            raise PropertyReadError("property_value_invalid")
        if isinstance(raw_number, float) and not math.isfinite(raw_number):
            raise PropertyReadError("property_value_invalid")
        minimum = self.minimum
        maximum = self.maximum
        if minimum is None or maximum is None or not minimum <= raw_number <= maximum:
            raise PropertyReadError("property_value_invalid")
        number = float(raw_number)
        if not math.isfinite(number):
            raise PropertyReadError("property_value_invalid")
        if number == 0.0:
            number = 0.0
        try:
            display = canonical_quantity_display(number, unit)
        except Exception as exc:
            raise PropertyReadError("property_value_invalid") from exc
        if len(display.encode("ascii")) > MAX_QUANTITY_DISPLAY_BYTES:
            raise PropertyReadError("property_value_invalid")
        return QuantityPropertyValue(number=number, unit=unit, display=display)


@dataclass(frozen=True)
class ObjectTypeDescriptor:
    """Immutable descriptor for one exact reviewed FreeCAD TypeId."""

    type_id: str
    classification: InspectionClassification
    properties: tuple[PropertyDescriptor, ...] = ()

    def __post_init__(self) -> None:
        if type(self.type_id) is not str or not self.type_id:
            raise RegistryDefinitionError("object TypeId is invalid")
        properties = tuple(self.properties)
        if len(properties) > MAX_PROPERTIES_PER_TYPE:
            raise RegistryDefinitionError("object type supports at most 16 properties")
        if any(not isinstance(item, PropertyDescriptor) for item in properties):
            raise RegistryDefinitionError("object properties must be descriptors")
        properties = tuple(sorted(properties, key=lambda item: item.property_id))
        ids = tuple(item.property_id for item in properties)
        if len(ids) != len(set(ids)):
            raise RegistryDefinitionError("duplicate property_id")
        sources = tuple(item.source_name for item in properties)
        if len(sources) != len(set(sources)):
            raise RegistryDefinitionError("duplicate property source name")
        if self.classification == "metadata_only":
            if properties:
                raise RegistryDefinitionError("metadata-only type cannot declare properties")
        elif self.classification == "curated_properties":
            if not properties:
                raise RegistryDefinitionError("curated type must declare properties")
        else:
            raise RegistryDefinitionError("object inspection classification is invalid")
        object.__setattr__(self, "properties", properties)


def build_typed_property_registry(
    descriptors: tuple[ObjectTypeDescriptor, ...],
) -> Mapping[str, ObjectTypeDescriptor]:
    """Validate declarations and return an immutable exact-TypeId mapping."""

    ordered = tuple(sorted(tuple(descriptors), key=lambda item: item.type_id))
    type_ids = tuple(item.type_id for item in ordered)
    if len(type_ids) != len(set(type_ids)):
        raise RegistryDefinitionError("duplicate object TypeId")
    for descriptor in ordered:
        if descriptor.type_id not in _SUPPORTED_OBJECT_TYPE_IDS:
            raise RegistryDefinitionError("unsupported object TypeId")
        for property_descriptor in descriptor.properties:
            if property_descriptor.source_name.startswith("CadForge"):
                raise RegistryDefinitionError("CadForge property sources are prohibited")
    return MappingProxyType({item.type_id: item for item in ordered})


def _length(property_id: str, source_name: str) -> PropertyDescriptor:
    return PropertyDescriptor(
        property_id=property_id,
        label=source_name,
        group="dimensions",
        source_name=source_name,
        accepted_type_id="App::PropertyLength",
        value_kind="quantity",
        canonical_unit="mm",
        minimum=0.0,
        maximum=MAX_LENGTH_MM,
        max_canonical_encoded_bytes=MAX_QUANTITY_DISPLAY_BYTES,
        quantity_converter="getValueAs",
        quantity_scalar_attribute="Value",
        canonicalization="float_negative_zero_to_zero",
        sanitizer="bounded_quantity",
    )


def _angle(property_id: str, source_name: str) -> PropertyDescriptor:
    return PropertyDescriptor(
        property_id=property_id,
        label=source_name,
        group="dimensions",
        source_name=source_name,
        accepted_type_id="App::PropertyAngle",
        value_kind="quantity",
        canonical_unit="deg",
        minimum=0.0,
        maximum=MAX_ANGLE_DEG,
        max_canonical_encoded_bytes=MAX_QUANTITY_DISPLAY_BYTES,
        quantity_converter="getValueAs",
        quantity_scalar_attribute="Value",
        canonicalization="float_negative_zero_to_zero",
        sanitizer="bounded_quantity",
    )


def _boolean(property_id: str, source_name: str) -> PropertyDescriptor:
    return PropertyDescriptor(
        property_id=property_id,
        label=source_name,
        group="state",
        source_name=source_name,
        accepted_type_id="App::PropertyBool",
        value_kind="boolean",
        max_canonical_encoded_bytes=5,
    )


PROPERTY_REGISTRY = build_typed_property_registry(
    (
        ObjectTypeDescriptor(
            type_id="Part::Box",
            classification="curated_properties",
            properties=(
                _length("length", "Length"),
                _length("width", "Width"),
                _length("height", "Height"),
            ),
        ),
        ObjectTypeDescriptor(
            type_id="Part::Cylinder",
            classification="curated_properties",
            properties=(
                _length("radius", "Radius"),
                _length("height", "Height"),
                _angle("angle", "Angle"),
            ),
        ),
        ObjectTypeDescriptor(
            type_id="PartDesign::Pad",
            classification="curated_properties",
            properties=(
                _length("length", "Length"),
                _boolean("midplane", "Midplane"),
                _boolean("reversed", "Reversed"),
            ),
        ),
        ObjectTypeDescriptor(
            type_id="PartDesign::Body",
            classification="metadata_only",
        ),
        ObjectTypeDescriptor(
            type_id="Sketcher::SketchObject",
            classification="metadata_only",
        ),
        ObjectTypeDescriptor(
            type_id="App::DocumentObjectGroup",
            classification="metadata_only",
        ),
    )
)

# Descriptive alias for integration code and audits.
TYPED_PROPERTY_REGISTRY = PROPERTY_REGISTRY


def get_object_type_descriptor(type_id: str) -> ObjectTypeDescriptor | None:
    """Return an exact reviewed descriptor, with no aliases or family fallback."""

    if type(type_id) is not str:
        return None
    return PROPERTY_REGISTRY.get(type_id)


__all__ = [
    "MAX_ANGLE_DEG",
    "MAX_LENGTH_MM",
    "MAX_PROPERTIES_PER_TYPE",
    "MAX_QUANTITY_DISPLAY_BYTES",
    "PROPERTY_REGISTRY",
    "TYPED_PROPERTY_REGISTRY",
    "ObjectTypeDescriptor",
    "PropertyDescriptor",
    "PropertyReadError",
    "RegistryDefinitionError",
    "build_typed_property_registry",
    "get_object_type_descriptor",
]
