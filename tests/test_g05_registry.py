"""G-05 registry/catalog/provenance and per-recipe feasibility tests."""

from __future__ import annotations

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.recipes import catalog, registered_ids
from opencad_generation.recipes.bracket import default_parameters as bracket_defaults
from opencad_generation.recipes.device_stand import (
    check_feasible as stand_feasible,
)
from opencad_generation.recipes.device_stand import (
    default_parameters as stand_defaults,
)
from opencad_generation.recipes.electronics_enclosure import (
    check_feasible as enclosure_feasible,
)
from opencad_generation.recipes.electronics_enclosure import (
    default_parameters as enclosure_defaults,
)
from opencad_generation.recipes.flange import (
    check_feasible as flange_feasible,
)
from opencad_generation.recipes.flange import (
    default_parameters as flange_defaults,
)
from opencad_generation.recipes.phone_case import (
    build_source as phone_build_source,
)
from opencad_generation.recipes.phone_case import (
    check_feasible as phone_feasible,
)
from opencad_generation.recipes.phone_case import (
    default_parameters as phone_defaults,
)
from opencad_generation.recipes.pulley import (
    check_feasible as pulley_feasible,
)
from opencad_generation.recipes.pulley import (
    default_parameters as pulley_defaults,
)


def test_registry_has_nine_unique_recipes_with_provenance() -> None:
    ids = registered_ids()
    assert len(ids) == 14
    entries = catalog()
    assert len({entry["recipe_id"] for entry in entries}) == 14

    for entry in entries:
        assert entry["version"] == "0.1"
        assert entry["license"] == "MIT"
        origin = entry["origin"]
        if origin != "native":
            parsed = __import__("json").loads(origin)
            assert parsed["origin_commit"] == ("5f1b7751e1df463b2783887dd77f3a0c027ce756")
            assert parsed["origin_license"] == "MIT"


def test_bracket_owns_bracket_and_plate_owns_mounting_plate() -> None:
    from opencad_designspec import DesignSpec

    def spec_for(family: str) -> DesignSpec:
        payload = {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": "probe",
            "units": "mm",
            "family": family,
            "description": "probe",
            "parameters": [
                {
                    "name": "length",
                    "description": "x",
                    "minimum": 10.0,
                    "maximum": 1000.0,
                    "default": 100.0,
                }
            ],
            "components": [],
            "assertions": [{"assertion": "hole_count", "count": 0}],
            "outputs": {"step": True, "stl": False, "preview_svg": False},
        }
        return DesignSpec.model_validate(payload)

    from opencad_generation.recipes import select

    assert select(spec_for("bracket")).recipe_id == "bracket/0.1"
    assert select(spec_for("mounting_plate")).recipe_id == "mounting-plate/0.1"


@pytest.mark.parametrize(
    ("feasible", "defaults", "override", "match"),
    [
        (phone_feasible, phone_defaults(), {"phone_depth": 70.0}, "proportions"),
        (phone_feasible, phone_defaults(), {"camera_width": 200.0}, "interior"),
        (flange_feasible, flange_defaults(), {"bore_diameter": 120.0}, "smaller than the outer"),
        (flange_feasible, flange_defaults(), {"bolt_hole_diameter": 30.0}, "escape the outer rim"),
        (
            pulley_feasible,
            pulley_defaults(),
            {"groove_depth": 25.0},
            "fit between the bore and the rim",
        ),
        (
            enclosure_feasible,
            enclosure_defaults(),
            {"wall_thickness": 45.0},
            "close the enclosure",
        ),
        (stand_feasible, stand_defaults(), {"slot_depth": 8.0}, "entire back panel"),
    ],
)
def test_recipe_feasibility_rejects_invalid_inputs(
    feasible, defaults: dict, override: dict | None, match: str
) -> None:
    values = dict(defaults)
    if override:
        values.update(override)
    with pytest.raises(Exception, match=match):
        feasible(values)


def _bracket_values() -> dict:
    return dict(bracket_defaults())


def test_flange_bolt_count_must_be_integer_like() -> None:
    bad = flange_defaults() | {"bolt_hole_count": 4.5}
    with pytest.raises(Exception, match="integer between 2 and 24"):
        flange_feasible(bad)


def test_pulley_groove_width_fits_within_width() -> None:
    bad = pulley_defaults() | {"groove_width": 30.0}
    with pytest.raises(Exception, match="fit within"):
        pulley_feasible(bad)


def test_stand_slot_leaves_material() -> None:
    bad = stand_defaults() | {"slot_width": 67.0}
    with pytest.raises(Exception, match="sideways"):
        stand_feasible(bad)


def test_phone_case_source_is_parameter_first() -> None:
    source = phone_build_source(_phone_spec(), phone_defaults())
    lines = source.splitlines()
    constant_lines = [
        index
        for index, line in enumerate(lines)
        if line.startswith(("PHONE_", "CAM_", "INNER_", "OUTER_", "POCKET_", "CASE_"))
    ]
    geometry_lines = [index for index, line in enumerate(lines) if line.startswith("case_body")]
    assert constant_lines and geometry_lines
    assert max(constant_lines) < min(geometry_lines)


def _phone_spec():
    parameters = [
        {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
        for n, lo, hi, d in (
            ("phone_width", 50.0, 100.0, 76.0),
            ("phone_height", 120.0, 200.0, 160.0),
            ("phone_depth", 5.0, 15.0, 8.0),
            ("clearance", 0.01, 2.0, 0.4),
            ("wall_thickness", 1.0, 6.0, 2.0),
            ("back_thickness", 1.0, 6.0, 2.0),
            ("lip_height", 0.4, 4.0, 1.2),
            ("camera_width", 10.0, 60.0, 26.0),
            ("camera_height", 10.0, 60.0, 26.0),
            ("camera_offset_y", 20.0, 70.0, 55.0),
        )
    ]
    return DesignSpec.model_validate(
        {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": "phone-case-demo",
            "units": "mm",
            "family": "phone_case",
            "description": "Generic phone case",
            "parameters": parameters,
            "components": [
                {
                    "component_id": "case_body",
                    "kind": "panel",
                    "quantity": 1,
                    "parameter_refs": ["phone_width"],
                }
            ],
            "assertions": [
                {
                    "assertion": "bounding_box",
                    "length_mm": 84.8,
                    "width_mm": 168.8,
                    "height_mm": 12.0,
                }
            ],
            "outputs": {"step": True, "stl": False, "preview_svg": True},
        }
    )


def test_enclosure_defaults_are_feasible() -> None:
    enclosure_feasible(enclosure_defaults())


def test_bracket_defaults_still_feasible() -> None:
    from opencad_generation.recipes.bracket import check_feasible

    check_feasible(_bracket_values())


def test_minimum_radius_must_be_positive() -> None:
    payload = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "flange-bench",
        "units": "mm",
        "family": "flange",
        "description": "probe",
        "parameters": [
            {"name": "p", "description": "p", "minimum": 1.0, "maximum": 100.0, "default": 10.0}
        ],
        "components": [],
        "assertions": [
            {
                "assertion": "hole_center_radius",
                "target_component": "flange",
                "radius_mm": 37.5,
                "minimum_radius_mm": -1.0,
            }
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }
    with pytest.raises(Exception, match="bounded millimetre range|positive"):
        DesignSpec.model_validate(payload)
