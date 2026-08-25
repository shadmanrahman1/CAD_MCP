"""TABLE-ASSEMBLY v0.1: true multi-component table (top + four placed legs).

Control assembly for the G-06 framework. External dimensions are pinned
identical to table/0.1 by regression; the difference is structural: the top
and each leg are separately placed component instances related by
fixed_offset relationships rather than a fused single part.
"""

from __future__ import annotations

from typing import Any

from opencad_designspec.spec import DesignSpec

from opencad_generation.assembly import Instance, Transform
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "table-assembly/0.1"

_PARAMETER_NAMES = (
    "length",
    "width",
    "height",
    "top_thickness",
    "leg_width",
    "leg_depth",
    "leg_inset_x",
    "leg_inset_y",
)

_LEGS = (
    ("leg_front_left", -1.0, 1.0),
    ("leg_front_right", 1.0, 1.0),
    ("leg_rear_left", -1.0, -1.0),
    ("leg_rear_right", 1.0, -1.0),
)


def default_parameters() -> dict[str, float]:
    return {
        "length": 1200.0,
        "width": 700.0,
        "height": 750.0,
        "top_thickness": 30.0,
        "leg_width": 60.0,
        "leg_depth": 60.0,
        "leg_inset_x": 50.0,
        "leg_inset_y": 50.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"parameters incomplete: {', '.join(missing)}")
    if values["top_thickness"] >= values["height"]:
        raise _infeasible("top thickness must be smaller than overall height")
    if 2.0 * (values["leg_inset_x"] + values["leg_width"]) >= values["length"]:
        raise _infeasible("front and rear legs overlap along the length")
    if 2.0 * (values["leg_inset_y"] + values["leg_depth"]) >= values["width"]:
        raise _infeasible("left and right legs overlap along the width")


def leg_center(
    value_key_sign: tuple[float, float], values: dict[str, float]
) -> tuple[float, float]:
    sx, sy = value_key_sign
    cx = sx * (values["length"] / 2 - values["leg_inset_x"] - values["leg_width"] / 2)
    cy = sy * (values["width"] / 2 - values["leg_inset_y"] - values["leg_depth"] / 2)
    return round(cx, 9), round(cy, 9)


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines: list[str] = [
        "from build123d import *",
        "",
        f"TABLE_LENGTH = {values['length']!r}",
        f"TABLE_WIDTH = {values['width']!r}",
        f"TABLE_HEIGHT = {values['height']!r}",
        f"TOP_THICKNESS = {values['top_thickness']!r}",
        f"LEG_WIDTH = {values['leg_width']!r}",
        f"LEG_DEPTH = {values['leg_depth']!r}",
        f"LEG_INSET_X = {values['leg_inset_x']!r}",
        f"LEG_INSET_Y = {values['leg_inset_y']!r}",
        "LEG_LENGTH = TABLE_HEIGHT - TOP_THICKNESS",
        "",
        "def _build_tabletop():",
        "    return Box(TABLE_LENGTH, TABLE_WIDTH, TOP_THICKNESS)",
        "",
        "def _build_leg():",
        "    return Box(LEG_WIDTH, LEG_DEPTH, LEG_LENGTH)",
        "",
        "_definitions = {}",
        "_definitions['tabletop'] = _build_tabletop",
        "_definitions['leg'] = _build_leg",
        "",
    ]
    top_z = values["height"] / 2 - values["top_thickness"] / 2
    leg_z = -values["height"] / 2 + (values["height"] - values["top_thickness"]) / 2
    instances: list[Instance] = [Instance("tabletop", "tabletop", Transform(z_mm=top_z))]
    for name, sx, sy in _LEGS:
        cx, cy = leg_center((sx, sy), values)
        instances.append(Instance(name, "leg", Transform(x_mm=cx, y_mm=cy, z_mm=round(leg_z, 9))))
    for inst in instances:
        t = inst.transform
        lines.append(
            f"{inst.instance_id} = Pos({t.x_mm!r}, {t.y_mm!r}, {t.z_mm!r}) * "
            f"_definitions['{inst.definition_key}']()"
        )
        lines.append(f"show({inst.instance_id}, name='{inst.instance_id}')")
    children = ", ".join(inst.instance_id for inst in instances)
    lines.append(f"table = Compound(children=[{children}])")
    lines.append("show(table, name='table')")
    lines.append(
        "_cadforge_parts = {"
        + ", ".join(f"'{i.instance_id}': {i.instance_id}" for i in instances)
        + ", 'table': table}"
    )
    lines.append("result = 'cadforge-table-assembly-built'")
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    top = values["length"] * values["width"] * values["top_thickness"]
    legs = (
        4.0
        * values["leg_width"]
        * values["leg_depth"]
        * (values["height"] - values["top_thickness"])
    )
    return top + legs


def expected_parts() -> tuple[str, ...]:
    return ("tabletop", *(name for name, _, _ in _LEGS), "table")


def observable_parts(values: dict[str, float]) -> tuple[str, ...]:
    return expected_parts()


def assembly_metadata(values: dict[str, float]) -> dict[str, Any]:
    instances: list[dict[str, Any]] = [
        {
            "instance_id": "tabletop",
            "definition_key": "tabletop",
            "placement": Transform(
                z_mm=values["height"] / 2 - values["top_thickness"] / 2
            ).model_dump(),
        }
    ]
    for name, sx, sy in _LEGS:
        cx, cy = leg_center((sx, sy), values)
        instances.append(
            {
                "instance_id": name,
                "definition_key": "leg",
                "placement": Transform(
                    x_mm=cx,
                    y_mm=cy,
                    z_mm=round(
                        -values["height"] / 2 + (values["height"] - values["top_thickness"]) / 2, 9
                    ),
                ).model_dump(),
            }
        )
    relationships = []
    for name, _sx, _sy in _LEGS:
        relationships.append(
            {
                "kind": "fixed_offset",
                "child": name,
                "reference": "world",
                "note": "under tabletop corner",
            }
        )
    return {
        "root": "table",
        "instances": instances,
        "relationships": relationships,
        "relationship_kinds": sorted({r["kind"] for r in relationships}),
    }


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"table_assembly"}),
        build_source=build_source,
        assembly_target="table",
        parts=expected_parts(),
        version="0.1",
        description="True component assembly: tabletop plus four placed legs.",
        license="MIT",
        kind="assembly",
        assembly_metadata_of=assembly_metadata,
    )
)
