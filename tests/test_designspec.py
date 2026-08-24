"""DesignSpec v0.1 accept/reject, unknown-field, bounds, and round-trip tests."""

from __future__ import annotations

import pytest
from opencad_designspec import (
    DESIGN_SPEC_SCHEMA_VERSION,
    BoundingBoxAssertion,
    ComponentSpec,
    DesignSpec,
    HoleCountAssertion,
    HoleDiameterAssertion,
    HoleSpacingAssertion,
    ParameterDefinition,
    WallThicknessAssertion,
)
from opencad_protocol.validation import ProtocolValidationError


def _table_spec() -> dict:
    return {
        "schema_version": DESIGN_SPEC_SCHEMA_VERSION,
        "design_id": "kitchen-table-01",
        "units": "mm",
        "family": "table",
        "description": "Rectangular table with four inset legs",
        "parameters": [
            {
                "name": "length",
                "description": "Overall table length",
                "minimum": 400.0,
                "maximum": 2400.0,
                "default": 1200.0,
            },
            {
                "name": "width",
                "description": "Overall table width",
                "minimum": 300.0,
                "maximum": 1200.0,
                "default": 700.0,
            },
            {
                "name": "height",
                "description": "Overall table height",
                "minimum": 500.0,
                "maximum": 900.0,
                "default": 750.0,
            },
        ],
        "components": [
            {
                "component_id": "top",
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": ["length", "width"],
            },
            {
                "component_id": "legs",
                "kind": "rectangular_post",
                "quantity": 4,
                "parameter_refs": ["height"],
            },
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "length_mm": 1200.0,
                "width_mm": 700.0,
                "height_mm": 780.0,
            },
            {"assertion": "hole_count", "count": 0},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def test_valid_table_spec_accepts_and_round_trips() -> None:
    spec = DesignSpec.model_validate(_table_spec())
    assert spec.family == "table"
    assert spec.parameters[0].default == 1200.0
    assert isinstance(spec.assertions[0], BoundingBoxAssertion)
    assert DesignSpec.model_validate(spec.model_dump()) == spec


def test_default_values_are_deterministic_and_in_bounds() -> None:
    spec = DesignSpec.model_validate(_table_spec())
    values = spec.default_values()
    assert values == {"length": 1200.0, "width": 700.0, "height": 750.0}
    assert spec.validate_values(values) == values


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (lambda s: s.update({"extra_field": 1}), "unknown field"),
        (lambda s: s.update({"schema_version": "cadforge.design-spec/0.2"}), "schema version"),
        (lambda s: s.update({"units": "inch"}), "millimetre"),
        (lambda s: s.update({"family": "spaceship"}), "family"),
        (lambda s: s.update({"design_id": "Bad_ID!"}), "design id"),
        (lambda s: s.update({"parameters": []}), "non-empty"),
        (lambda s: s["components"][0].update({"kind": "magic"}), "kind is unknown"),
        (lambda s: s["components"][0].update({"quantity": 0}), "quantity"),
        (lambda s: s["components"].append(dict(s["components"][0])), "unique"),
        (
            lambda s: s["components"][1].update({"parameter_refs": ["nonexistent"]}),
            "unknown parameter",
        ),
        (lambda s: s["assertions"].clear(), "non-empty"),
        (lambda s: s["assertions"].append({"assertion": "teleport"}), "unknown"),
        (lambda s: s.pop("outputs"), None),
    ],
)
def test_invalid_specs_reject(mutate, match: str | None) -> None:
    payload = _table_spec()
    mutate(payload)
    with pytest.raises(ProtocolValidationError, match=match or ""):
        DesignSpec.model_validate(payload)


def test_parameter_range_rules() -> None:
    with pytest.raises(ProtocolValidationError, match="inverted range"):
        ParameterDefinition.model_validate(
            {
                "name": "length",
                "description": "x",
                "minimum": 10.0,
                "maximum": 5.0,
                "default": 7.0,
            }
        )
    with pytest.raises(ProtocolValidationError, match="outside its range"):
        ParameterDefinition.model_validate(
            {
                "name": "length",
                "description": "x",
                "minimum": 10.0,
                "maximum": 20.0,
                "default": 25.0,
            }
        )
    with pytest.raises(ProtocolValidationError, match="minimum must be a finite float"):
        ParameterDefinition.model_validate(
            {
                "name": "length",
                "description": "x",
                "minimum": float("nan"),
                "maximum": 20.0,
                "default": 15.0,
            }
        )
    with pytest.raises(ProtocolValidationError, match="name is invalid"):
        ParameterDefinition.model_validate(
            {"name": "Length", "description": "x", "minimum": 1.0, "maximum": 2.0, "default": 1.5}
        )


def test_validate_values_enforces_completeness_types_and_bounds() -> None:
    spec = DesignSpec.model_validate(_table_spec())
    with pytest.raises(ProtocolValidationError, match="missing value"):
        spec.validate_values({"length": 1000.0})
    with pytest.raises(ProtocolValidationError, match="unknown parameter"):
        spec.validate_values({**spec.default_values(), "depth": 10.0})
    with pytest.raises(ProtocolValidationError, match="finite float"):
        spec.validate_values({**spec.default_values(), "length": 1000})
    with pytest.raises(ProtocolValidationError, match="outside its bounds"):
        spec.validate_values({**spec.default_values(), "height": 2000.0})


def test_assertion_variants_round_trip() -> None:
    for assertion in (
        HoleCountAssertion(count=4),
        HoleDiameterAssertion(diameter_mm=5.0),
        HoleSpacingAssertion(spacing_mm=70.0),
        WallThicknessAssertion(thickness_mm=2.0),
    ):
        restored = type(assertion).model_validate(assertion.model_dump())
        assert restored == assertion
    with pytest.raises(ProtocolValidationError):
        HoleDiameterAssertion.model_validate({"assertion": "hole_diameter", "diameter_mm": 0.0})
    with pytest.raises(ProtocolValidationError):
        HoleSpacingAssertion.model_validate({"assertion": "hole_count", "spacing_mm": 70.0})


def test_component_spec_direct_validation() -> None:
    component = ComponentSpec.model_validate(
        {
            "component_id": "camera-cutout",
            "kind": "cutout_hole",
            "quantity": 1,
            "parameter_refs": [],
        }
    )
    assert component.component_id == "camera-cutout"
    with pytest.raises(ProtocolValidationError, match="component_id is too short"):
        ComponentSpec.model_validate(
            {"component_id": "", "kind": "cutout_hole", "quantity": 1, "parameter_refs": []}
        )
