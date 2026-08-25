"""G-06 assembly parity regression: table-assembly dims match table/0.1."""

from __future__ import annotations

from opencad_designspec import DesignSpec
from opencad_generation.recipes.table import expected_volume as table_volume
from opencad_generation.recipes.table_assembly import (
    assembly_metadata,
    build_source,
    default_parameters,
    expected_volume,
)


def _table_spec() -> DesignSpec:
    params = [
        {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
        for n, lo, hi, d in (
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
    return DesignSpec.model_validate(
        {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": "assembly-table",
            "units": "mm",
            "family": "table_assembly",
            "description": "Table as component assembly",
            "parameters": params,
            "components": [
                {
                    "component_id": "tabletop",
                    "kind": "panel",
                    "quantity": 1,
                    "parameter_refs": ["length"],
                },
                {
                    "component_id": "legs",
                    "kind": "rectangular_post",
                    "quantity": 4,
                    "parameter_refs": [],
                },
            ],
            "assertions": [
                {
                    "assertion": "bounding_box",
                    "target_component": "tabletop",
                    "length_mm": 1200.0,
                    "width_mm": 700.0,
                    "height_mm": 30.0,
                },
                {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
                {"assertion": "component_present", "target_component": "tabletop"},
            ],
            "outputs": {"step": True, "stl": False, "preview_svg": False},
        }
    )


def test_table_assembly_volume_matches_table_recipe() -> None:
    values = default_parameters()
    assert expected_volume(values) == table_volume(values)


def test_assembly_metadata_placements_are_deterministic() -> None:
    _table_spec()
    values = default_parameters()
    meta_a = assembly_metadata(values)
    meta_b = assembly_metadata(values)
    assert meta_a == meta_b
    assert len(meta_a["instances"]) == 5


def test_definitions_centered_on_local_origin() -> None:
    source = build_source(_table_spec(), default_parameters())
    assert "_definitions['tabletop'] = _build_tabletop" in source
    assert "_definitions['leg'] = _build_leg" in source
    definition_bodies = source[source.index("def _build_tabletop") : source.index("_definitions =")]
    assert "Pos(" not in definition_bodies, (
        "definitions must be centered on local origin (no embedded Pos)"
    )


def test_fan_blade_definition_centered_on_local_origin() -> None:
    from opencad_designspec import DesignSpec as Spec
    from opencad_generation.recipes.fan_assembly import build_source as fan_build

    fan_params = [
        {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
        for n, lo, hi, d in (
            ("fan_diameter", 150.0, 400.0, 300.0),
            ("blade_count", 3.0, 8.0, 5.0),
            ("hub_diameter", 30.0, 150.0, 70.0),
            ("hub_depth", 8.0, 40.0, 18.0),
            ("shaft_diameter", 4.0, 30.0, 8.0),
            ("motor_housing_diameter", 40.0, 200.0, 90.0),
            ("motor_housing_thickness", 10.0, 60.0, 30.0),
            ("guard_diameter", 330.0, 500.0, 340.0),
            ("guard_ring_width", 2.0, 12.0, 6.0),
            ("guard_offset", 2.0, 30.0, 12.0),
            ("base_width", 60.0, 400.0, 160.0),
            ("base_depth", 60.0, 400.0, 160.0),
            ("base_thickness", 4.0, 30.0, 12.0),
            ("stand_height", 60.0, 600.0, 350.0),
            ("blade_thickness", 1.0, 8.0, 3.0),
        )
    ]
    fan_spec = Spec.model_validate(
        {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": "fan-parity",
            "units": "mm",
            "family": "fan",
            "description": "Fan parity probe",
            "parameters": fan_params,
            "components": [
                {"component_id": "hub", "kind": "hub", "quantity": 1, "parameter_refs": []}
            ],
            "assertions": [{"assertion": "hole_count", "count": 0}],
            "outputs": {"step": True, "stl": False, "preview_svg": False},
        }
    )
    source = fan_build(fan_spec, fan_spec.default_values())
    lines = source.splitlines()
    blade_z_lines = [line for line in lines if line.startswith("BLADE_Z = ")]
    assert len(blade_z_lines) == 1
    blade_pos_lines = [line for line in lines if line.startswith("blade_") and "Pos(" in line]
    for pos_line in blade_pos_lines:
        assert "BLADE_Z" in pos_line, f"instance must reference BLADE_Z constant: {pos_line}"
