"""Table recipe tests: parameter-first source, feasibility, defaults, math."""

from __future__ import annotations

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.errors import GenerationErrorCode
from opencad_generation.recipes.table import (
    RECIPE_ID,
    build_source,
    check_feasible,
    default_parameters,
    expected_parts,
    expected_volume,
)


def _table_spec() -> dict:
    parameters = [
        {
            "name": name,
            "description": name,
            "minimum": minimum,
            "maximum": maximum,
            "default": default,
        }
        for name, minimum, maximum, default in (
            ("length", 400.0, 2400.0, 1200.0),
            ("width", 300.0, 1200.0, 700.0),
            ("height", 500.0, 900.0, 750.0),
            ("top_thickness", 15.0, 60.0, 30.0),
            ("leg_width", 30.0, 120.0, 60.0),
            ("leg_depth", 30.0, 120.0, 60.0),
            ("leg_inset_x", 20.0, 200.0, 50.0),
            ("leg_inset_y", 20.0, 150.0, 50.0),
        )
    ]
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "kitchen-table-01",
        "units": "mm",
        "family": "table",
        "description": "Rectangular table with four inset square legs",
        "parameters": parameters,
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
                "height_mm": 750.0,
            },
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def test_defaults_match_the_demo_brief() -> None:
    values = default_parameters()
    assert values["length"] == 1200.0
    assert values["width"] == 700.0
    assert values["height"] == 750.0
    assert values["top_thickness"] == 30.0
    spec = DesignSpec.model_validate(_table_spec())
    assert spec.validate_values(values) == values


def test_source_is_parameter_first_with_named_parts() -> None:
    source = build_source(DesignSpec.model_validate(_table_spec()), default_parameters())
    head = [line for line in source.splitlines() if line.startswith(("TABLE_", "TOP_", "LEG_"))]
    assert head[0].startswith("TABLE_LENGTH")
    geometry_index = source.index("tabletop = ")
    constants_index = max(source.index(line) for line in head)
    assert constants_index < geometry_index
    for part in expected_parts():
        assert f"name='{part}'" in source
    assert "LEG_LENGTH = TABLE_HEIGHT - TOP_THICKNESS" in source
    assert "Compound(children=[tabletop" in source


def test_second_parameter_set_changes_every_constant() -> None:
    values = default_parameters() | {
        "length": 1400.0,
        "width": 800.0,
        "height": 760.0,
        "top_thickness": 25.0,
    }
    first = build_source(DesignSpec.model_validate(_table_spec()), default_parameters())
    second = build_source(DesignSpec.model_validate(_table_spec()), values)
    assert "TABLE_LENGTH = 1200.0" in first and "TABLE_LENGTH = 1400.0" in second
    assert "TABLE_WIDTH = 800.0" in second and "TOP_THICKNESS = 25.0" in second


def test_expected_volume_matches_analytic_model() -> None:
    values = default_parameters()
    top = values["length"] * values["width"] * values["top_thickness"]
    legs = (
        4 * values["leg_width"] * values["leg_depth"] * (values["height"] - values["top_thickness"])
    )
    assert expected_volume(values) == pytest.approx(top + legs)


@pytest.mark.parametrize(
    "override",
    [
        {"top_thickness": 750.0},
        {"leg_inset_x": 590.0},
        {"leg_inset_y": 310.0},
    ],
)
def test_infeasible_parameter_sets_are_rejected_typed(override: dict) -> None:
    with pytest.raises(Exception) as excinfo:
        check_feasible(default_parameters() | override)
    assert (
        getattr(getattr(excinfo.value, "code", None), "value", "")
        == GenerationErrorCode.RECIPE_INFEASIBLE
    )


def test_recipe_id_and_registry_selection() -> None:
    from opencad_generation import recipes

    spec = DesignSpec.model_validate(_table_spec())
    recipe = recipes.select(spec)
    assert recipe.recipe_id == RECIPE_ID
