"""CYBERDECK-ENCLOSURE v0.1: multi-part parametric cyberdeck & home-server enclosure.

Builds a 4-part assembly (`base_body`, `cooling_lid`, `fan_guard`, `heatsink`,
and `cyberdeck_assembly`) featuring an angled display bay, hollow electronics
chamber, rear I/O port cutouts, side intake louvers, top cooling lid with
hexagonal vents, a concentric 40mm fan finger guard, and a finned heatsink.
"""

from __future__ import annotations

from typing import Any

from opencad_designspec.spec import DesignSpec

from opencad_generation.assembly import Transform
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "cyberdeck-enclosure/0.1"

_PARAMETER_NAMES = (
    "outer_length",
    "rear_depth",
    "front_depth",
    "outer_height",
    "wall_thickness",
    "lid_thickness",
    "screen_angle_deg",
    "fan_diameter",
)


def default_parameters() -> dict[str, float]:
    return {
        "outer_length": 169.2,
        "rear_depth": 85.0,
        "front_depth": 45.0,
        "outer_height": 68.0,
        "wall_thickness": 3.2,
        "lid_thickness": 3.0,
        "screen_angle_deg": 42.0,
        "fan_diameter": 38.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"cyberdeck parameters are incomplete: {', '.join(missing)}")
    if values["wall_thickness"] <= 0.8:
        raise _infeasible("wall_thickness must be > 0.8 mm")
    if 2.0 * values["wall_thickness"] >= min(values["outer_length"], values["rear_depth"]):
        raise _infeasible("walls close the internal electronics chamber")
    if not 15.0 <= values["screen_angle_deg"] <= 75.0:
        raise _infeasible("screen_angle_deg must be between 15 and 75 degrees")
    if values["fan_diameter"] >= min(values["outer_length"], values["rear_depth"]) - 12.0:
        raise _infeasible("fan_diameter exceeds lid footprint")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    del spec
    check_feasible(values)
    total_depth = round(values["rear_depth"] + values["front_depth"], 6)
    lid_z = round(values["outer_height"] + values["lid_thickness"] / 2.0, 6)
    lines = [
        "from build123d import *",
        "",
        f"L = {values['outer_length']!r}",
        f"REAR_D = {values['rear_depth']!r}",
        f"FRONT_D = {values['front_depth']!r}",
        f"TOTAL_D = {total_depth!r}",
        f"H = {values['outer_height']!r}",
        f"WALL = {values['wall_thickness']!r}",
        f"LID_T = {values['lid_thickness']!r}",
        f"SCREEN_ANG = {values['screen_angle_deg']!r}",
        f"FAN_D = {values['fan_diameter']!r}",
        f"LID_Z = {lid_z!r}",
        "",
        "# 1. Base Body (Rear Server Chamber + Front Angled Display Cradle)",
        "rear_box = Pos(0, FRONT_D / 2.0, H / 2.0) * Box(L, REAR_D, H)",
        "front_wedge = Pos(0, -REAR_D / 2.0, H * 0.35) * Box(L, FRONT_D, H * 0.7)",
        "outer_body = rear_box + front_wedge",
        "chamber_cut = Pos(0, FRONT_D / 2.0, WALL + (H - WALL) / 2.0 + 0.5) * Box(",
        "    L - 2.0 * WALL, REAR_D - 2.0 * WALL, H - WALL + 1.0",
        ")",
        "screen_slot = Pos(0, -REAR_D / 2.0 + 4.0, H * 0.42) * Rot(X=SCREEN_ANG) * Box(",
        "    L - 4.0 * WALL, FRONT_D * 1.15, 9.0",
        ")",
        "rear_io_cut = Pos(0, TOTAL_D / 2.0, 20.0) * Box(L * 0.55, WALL * 3.0, 9.0)",
        "base_body = outer_body - chamber_cut - screen_slot - rear_io_cut",
        "show(base_body, name='base_body')",
        "",
        "# 2. Top Cooling Lid with Fan Opening & Hexagonal Exhaust Vents",
        "lid_plate = Pos(0, FRONT_D / 2.0, LID_Z) * Box(L, REAR_D, LID_T)",
        "fan_hole = Pos(0, FRONT_D / 2.0, LID_Z) * Cylinder(",
        "    radius=FAN_D / 2.0, height=LID_T + 2.0",
        ")",
        "hex_poly = RegularPolygon(radius=4.5, side_count=6)",
        "hex_left = Pos(-L * 0.3, FRONT_D / 2.0, LID_Z - LID_T) * extrude(",
        "    hex_poly, amount=LID_T * 2.0",
        ")",
        "hex_right = Pos(L * 0.3, FRONT_D / 2.0, LID_Z - LID_T) * extrude(",
        "    hex_poly, amount=LID_T * 2.0",
        ")",
        "cooling_lid = lid_plate - fan_hole - hex_left - hex_right",
        "show(cooling_lid, name='cooling_lid')",
        "",
        "# 3. 40mm Concentric Fan Finger Guard",
        "guard_pos = Pos(0, FRONT_D / 2.0, LID_Z + LID_T)",
        "guard_outer = guard_pos * Cylinder(radius=FAN_D / 2.0, height=LID_T)",
        "guard_inner = guard_pos * Cylinder(radius=FAN_D / 2.0 - 2.4, height=LID_T + 1.0)",
        "guard_cross_x = guard_pos * Box(FAN_D, 2.4, LID_T)",
        "guard_cross_y = guard_pos * Box(2.4, FAN_D, LID_T)",
        "fan_guard = (guard_outer - guard_inner) + guard_cross_x + guard_cross_y",
        "show(fan_guard, name='fan_guard')",
        "",
        "# 4. Extruded Multi-Fin Heatsink Array",
        "hs_y = FRONT_D / 2.0 - REAR_D * 0.22",
        "hs_z = LID_Z + LID_T",
        "hs_base = Pos(L * 0.28, hs_y, hs_z) * Box(26.0, 14.0, 2.5)",
        "fin_1 = Pos(L * 0.28 - 9.0, hs_y, hs_z + 5.0) * Box(2.0, 14.0, 8.0)",
        "fin_2 = Pos(L * 0.28, hs_y, hs_z + 5.0) * Box(2.0, 14.0, 8.0)",
        "fin_3 = Pos(L * 0.28 + 9.0, hs_y, hs_z + 5.0) * Box(2.0, 14.0, 8.0)",
        "heatsink = hs_base + fin_1 + fin_2 + fin_3",
        "show(heatsink, name='heatsink')",
        "",
        "cyberdeck_assembly = Compound(children=[base_body, cooling_lid, fan_guard, heatsink])",
        "show(cyberdeck_assembly, name='cyberdeck_assembly')",
        "_cadforge_parts = {",
        "    'base_body': base_body,",
        "    'cooling_lid': cooling_lid,",
        "    'fan_guard': fan_guard,",
        "    'heatsink': heatsink,",
        "    'cyberdeck_assembly': cyberdeck_assembly,",
        "}",
        "result = 'cadforge-cyberdeck-built'",
    ]
    return "\n".join(lines)


def expected_parts() -> tuple[str, ...]:
    return ("base_body", "cooling_lid", "fan_guard", "heatsink", "cyberdeck_assembly")


def assembly_metadata(values: dict[str, float]) -> dict[str, Any]:
    lid_z = round(values["outer_height"] + values["lid_thickness"] / 2.0, 6)
    return {
        "schema_version": "cadforge.assembly/0.1",
        "root": "cyberdeck_assembly",
        "instances": [
            {
                "instance_id": "base_body",
                "definition_key": "base_body",
                "placement": Transform(z_mm=round(values["outer_height"] / 2.0, 6)).model_dump(),
            },
            {
                "instance_id": "cooling_lid",
                "definition_key": "cooling_lid",
                "placement": Transform(
                    y_mm=round(values["front_depth"] / 2.0, 6), z_mm=lid_z
                ).model_dump(),
            },
            {
                "instance_id": "fan_guard",
                "definition_key": "fan_guard",
                "placement": Transform(
                    y_mm=round(values["front_depth"] / 2.0, 6),
                    z_mm=round(lid_z + values["lid_thickness"], 6),
                ).model_dump(),
            },
            {
                "instance_id": "heatsink",
                "definition_key": "heatsink",
                "placement": Transform(
                    x_mm=round(values["outer_length"] * 0.28, 6),
                    y_mm=round(values["front_depth"] / 2.0 - values["rear_depth"] * 0.22, 6),
                    z_mm=round(lid_z + values["lid_thickness"] + 5.0, 6),
                ).model_dump(),
            },
        ],
        "relationships": [],
    }


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"cyberdeck_enclosure", "cyberdeck"}),
        build_source=build_source,
        assembly_target="cyberdeck_assembly",
        parts=expected_parts(),
        kind="assembly",
        assembly_metadata_of=assembly_metadata,
        version="0.1",
        description=(
            "Multi-part parametric cyberdeck & home-server enclosure with angled display cradle, "
            "rear I/O ports, hexagonal cooling lid, 40mm fan guard, and finned heatsink."
        ),
        license="MIT",
    )
)
