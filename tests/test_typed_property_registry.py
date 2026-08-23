from __future__ import annotations

import math
from dataclasses import FrozenInstanceError
from types import MappingProxyType
from typing import Any

import pytest
from opencad_protocol.object_inspection import (
    BooleanPropertyValue,
    QuantityPropertyValue,
)
from OpenCADBridge.typed_property_registry import (
    PROPERTY_REGISTRY,
    ObjectTypeDescriptor,
    PropertyDescriptor,
    PropertyReadError,
    RegistryDefinitionError,
    build_typed_property_registry,
    get_object_type_descriptor,
)


class _Quantity:
    def __init__(self, value: Any) -> None:
        self.Value = value
        self.units: list[str] = []

    def getValueAs(self, unit: str) -> _Quantity:  # noqa: N802
        self.units.append(unit)
        return self


class _Object:
    def __init__(self, property_types: dict[str, str], values: dict[str, Any]) -> None:
        self._property_types = property_types
        self._values = values
        self.type_probes: list[str] = []
        self.value_reads: list[str] = []

    def getTypeIdOfProperty(self, name: str) -> str:  # noqa: N802
        self.type_probes.append(name)
        return self._property_types.get(name, "")

    def getPropertyByName(self, name: str) -> Any:  # noqa: N802
        self.value_reads.append(name)
        return self._values.get(name)


def test_registry_is_immutable_exact_and_bounded() -> None:
    assert isinstance(PROPERTY_REGISTRY, MappingProxyType)
    assert tuple(PROPERTY_REGISTRY) == (
        "App::DocumentObjectGroup",
        "Part::Box",
        "Part::Cylinder",
        "PartDesign::Body",
        "PartDesign::Pad",
        "Sketcher::SketchObject",
    )
    assert tuple(item.property_id for item in PROPERTY_REGISTRY["Part::Box"].properties) == (
        "height",
        "length",
        "width",
    )
    assert tuple(item.property_id for item in PROPERTY_REGISTRY["Part::Cylinder"].properties) == (
        "angle",
        "height",
        "radius",
    )
    assert tuple(item.property_id for item in PROPERTY_REGISTRY["PartDesign::Pad"].properties) == (
        "length",
        "midplane",
        "reversed",
    )
    assert all(len(item.properties) <= 16 for item in PROPERTY_REGISTRY.values())

    for type_id in (
        "PartDesign::Body",
        "Sketcher::SketchObject",
        "App::DocumentObjectGroup",
    ):
        descriptor = PROPERTY_REGISTRY[type_id]
        assert descriptor.classification == "metadata_only"
        assert descriptor.properties == ()

    assert get_object_type_descriptor("App::Feature") is None
    assert get_object_type_descriptor("App::FeaturePython") is None
    assert get_object_type_descriptor("Part::Feature") is None

    with pytest.raises(TypeError):
        PROPERTY_REGISTRY["Part::Feature"] = PROPERTY_REGISTRY["Part::Box"]  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        PROPERTY_REGISTRY["Part::Box"].type_id = "Part::Feature"  # type: ignore[misc]


def test_exact_descriptor_contracts() -> None:
    expected = {
        "Part::Box": {
            "height": ("Height", "App::PropertyLength", "quantity", "mm"),
            "length": ("Length", "App::PropertyLength", "quantity", "mm"),
            "width": ("Width", "App::PropertyLength", "quantity", "mm"),
        },
        "Part::Cylinder": {
            "angle": ("Angle", "App::PropertyAngle", "quantity", "deg"),
            "height": ("Height", "App::PropertyLength", "quantity", "mm"),
            "radius": ("Radius", "App::PropertyLength", "quantity", "mm"),
        },
        "PartDesign::Pad": {
            "length": ("Length", "App::PropertyLength", "quantity", "mm"),
            "midplane": ("Midplane", "App::PropertyBool", "boolean", None),
            "reversed": ("Reversed", "App::PropertyBool", "boolean", None),
        },
    }
    for type_id, properties in expected.items():
        descriptor = PROPERTY_REGISTRY[type_id]
        assert descriptor.classification == "curated_properties"
        assert {
            item.property_id: (
                item.source_name,
                item.accepted_type_id,
                item.value_kind,
                item.canonical_unit,
            )
            for item in descriptor.properties
        } == properties
        assert all(item.required for item in descriptor.properties)
        assert all(item.nullability == "never" for item in descriptor.properties)
        assert all(item.ordering_key == item.property_id for item in descriptor.properties)
        assert all(
            item.future_write_classification == "inspectable_only" for item in descriptor.properties
        )


def test_builder_rejects_cadforge_sources_duplicates_and_unsupported_types() -> None:
    forbidden = PropertyDescriptor(
        property_id="fixture",
        label="Fixture",
        group="state",
        source_name="CadForgeFixture",
        accepted_type_id="App::PropertyBool",
        value_kind="boolean",
    )
    with pytest.raises(RegistryDefinitionError, match="CadForge"):
        build_typed_property_registry(
            (
                ObjectTypeDescriptor(
                    type_id="Part::Box",
                    classification="curated_properties",
                    properties=(forbidden,),
                ),
            )
        )

    box = PROPERTY_REGISTRY["Part::Box"]
    with pytest.raises(RegistryDefinitionError, match="duplicate"):
        build_typed_property_registry((box, box))
    with pytest.raises(RegistryDefinitionError, match="unsupported"):
        build_typed_property_registry(
            (
                ObjectTypeDescriptor(
                    type_id="App::Feature",
                    classification="metadata_only",
                ),
            )
        )


def test_boolean_read_uses_only_fixed_descriptor_apis_and_exact_bool() -> None:
    descriptor = next(
        item
        for item in PROPERTY_REGISTRY["PartDesign::Pad"].properties
        if item.property_id == "midplane"
    )
    source = _Object({"Midplane": "App::PropertyBool"}, {"Midplane": True})

    value = descriptor.read_value(source)

    assert value == BooleanPropertyValue(value=True)
    assert source.type_probes == ["Midplane"]
    assert source.value_reads == ["Midplane"]

    for invalid in (None, 0, 1, "true"):
        with pytest.raises(PropertyReadError, match="property_value_invalid"):
            descriptor.read_value(_Object({"Midplane": "App::PropertyBool"}, {"Midplane": invalid}))


def test_quantity_read_has_fixed_unit_bounds_and_canonicalization() -> None:
    length = next(
        item for item in PROPERTY_REGISTRY["Part::Box"].properties if item.property_id == "length"
    )
    quantity = _Quantity(-0.0)
    source = _Object({"Length": "App::PropertyLength"}, {"Length": quantity})

    value = length.read_value(source)

    assert value == QuantityPropertyValue(number=0.0, unit="mm", display="0 mm")
    assert quantity.units == ["mm"]
    assert source.type_probes == ["Length"]
    assert source.value_reads == ["Length"]

    maximum = _Quantity(1_000_000_000)
    assert length.read_value(
        _Object({"Length": "App::PropertyLength"}, {"Length": maximum})
    ) == QuantityPropertyValue(number=1_000_000_000.0, unit="mm", display="1000000000 mm")

    angle = next(
        item
        for item in PROPERTY_REGISTRY["Part::Cylinder"].properties
        if item.property_id == "angle"
    )
    assert angle.read_value(
        _Object({"Angle": "App::PropertyAngle"}, {"Angle": _Quantity(360)})
    ) == QuantityPropertyValue(number=360.0, unit="deg", display="360 deg")

    for invalid in (-1, 1_000_000_001, math.nan, math.inf, True, "10"):
        with pytest.raises(PropertyReadError, match="property_value_invalid"):
            length.read_value(
                _Object({"Length": "App::PropertyLength"}, {"Length": _Quantity(invalid)})
            )


def test_property_absence_type_mismatch_and_conversion_failure_fail_closed() -> None:
    descriptor = PROPERTY_REGISTRY["Part::Cylinder"].properties[0]

    with pytest.raises(PropertyReadError, match="property_absent"):
        descriptor.read_value(_Object({}, {}))
    with pytest.raises(PropertyReadError, match="property_type_mismatch"):
        descriptor.read_value(_Object({"Angle": "App::PropertyLength"}, {"Angle": _Quantity(10)}))
    with pytest.raises(PropertyReadError, match="property_conversion_failed"):
        descriptor.read_value(_Object({"Angle": "App::PropertyAngle"}, {"Angle": object()}))


def test_definition_rejects_incoherent_descriptor_and_more_than_sixteen_properties() -> None:
    boolean = PropertyDescriptor(
        property_id="enabled",
        label="Enabled",
        group="state",
        source_name="Enabled",
        accepted_type_id="App::PropertyBool",
        value_kind="boolean",
    )
    with pytest.raises(RegistryDefinitionError, match="quantity"):
        PropertyDescriptor(
            property_id="bad",
            label="Bad",
            group="dimensions",
            source_name="Bad",
            accepted_type_id="App::PropertyLength",
            value_kind="quantity",
        )
    with pytest.raises(RegistryDefinitionError, match="at most 16"):
        ObjectTypeDescriptor(
            type_id="Part::Box",
            classification="curated_properties",
            properties=tuple(
                PropertyDescriptor(
                    property_id=f"p{index}",
                    label=f"P{index}",
                    group="state",
                    source_name=f"P{index}",
                    accepted_type_id="App::PropertyBool",
                    value_kind="boolean",
                )
                for index in range(17)
            ),
        )
    assert boolean.canonicalization == "unchanged"
