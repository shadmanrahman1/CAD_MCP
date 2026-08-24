"""TABLE v0.1 recipe: the first real CADForge generation product.

Parameters come from the G-01 DesignSpec verbatim. The tabletop spans the full
footprint; leg length is derived as height minus top thickness so overall
height always holds. Source output is parameter-first: every controlling
dimension appears once as a named constant before any geometry expression.
"""

from __future__ import annotations

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "table/0.1"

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
    length = values["length"]
    width = values["width"]
    height = values["height"]
    top = values["top_thickness"]
    leg_w = values["leg_width"]
    leg_d = values["leg_depth"]
    inset_x = values["leg_inset_x"]
    inset_y = values["leg_inset_y"]
    if top >= height:
        raise _infeasible("top thickness must be smaller than overall height")
    if 2.0 * (inset_x + leg_w) >= length:
        raise _infeasible("front and rear legs overlap or touch along the length")
    if 2.0 * (inset_y + leg_d) >= width:
        raise _infeasible("left and right legs overlap or touch along the width")
    if min(leg_w, leg_d) <= 0.0:
        raise _infeasible("leg section must be positive")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise GenerationError(
            GenerationErrorCode.RECIPE_INFEASIBLE,
            f"table recipe parameters are incomplete: {', '.join(missing)}",
        )
    check_feasible(values)
    lines = [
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
        "tabletop_z = TABLE_HEIGHT / 2 - TOP_THICKNESS / 2",
        "tabletop = Pos(0, 0, tabletop_z) * Box(TABLE_LENGTH, TABLE_WIDTH, TOP_THICKNESS)",
        "show(tabletop, name='tabletop')",
        "",
    ]
    for name, sign_x, sign_y in _LEGS:
        lines.extend(
            [
                f"{name}_x = {sign_x!r} * (TABLE_LENGTH / 2 - LEG_INSET_X - LEG_WIDTH / 2)",
                f"{name}_y = {sign_y!r} * (TABLE_WIDTH / 2 - LEG_INSET_Y - LEG_DEPTH / 2)",
                f"{name}_z = -TABLE_HEIGHT / 2 + LEG_LENGTH / 2",
                f"{name} = Pos({name}_x, {name}_y, {name}_z) * Box("
                "LEG_WIDTH, LEG_DEPTH, LEG_LENGTH)",
                f"show({name}, name='{name}')",
                "",
            ]
        )
    lines.extend(
        [
            "table = Compound(children=[tabletop, "
            + ", ".join(name for name, _, _ in _LEGS)
            + "])",
            "show(table, name='table')",
            "_cadforge_parts = {'tabletop': tabletop, "
            + ", ".join(f"'{name}': {name}" for name, _, _ in _LEGS)
            + ", 'table': table}",
            "result = 'cadforge-table-built'",
        ]
    )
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


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"table"}),
        build_source=build_source,
        assembly_target="table",
        parts=(
            "tabletop",
            "leg_front_left",
            "leg_front_right",
            "leg_rear_left",
            "leg_rear_right",
            "table",
        ),
        volume_of=expected_volume,
        version="0.1",
        description="Rectangular table with top and four inset legs.",
        license="MIT",
    )
)
