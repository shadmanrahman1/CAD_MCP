"""PULLEY v0.1 recipe: simple flat-belt pulley with bore and groove."""

from __future__ import annotations

import math

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "pulley/0.1"

_PARAMETER_NAMES = (
    "outer_diameter",
    "width",
    "bore_diameter",
    "groove_depth",
    "groove_width",
)


def default_parameters() -> dict[str, float]:
    return {
        "outer_diameter": 60.0,
        "width": 20.0,
        "bore_diameter": 12.0,
        "groove_depth": 4.0,
        "groove_width": 8.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"pulley parameters are incomplete: {', '.join(missing)}")
    if values["width"] <= 0.0:
        raise _infeasible("pulley width must be positive")
    if not 0.0 < values["bore_diameter"] < values["outer_diameter"]:
        raise _infeasible("bore must be positive and smaller than the outer diameter")
    if values["groove_width"] <= 0.0 or values["groove_width"] >= values["width"]:
        raise _infeasible("groove width must fit within the pulley width")
    usable_radius = (values["outer_diameter"] - values["bore_diameter"]) / 2.0
    if not 0.0 < values["groove_depth"] < usable_radius:
        raise _infeasible("groove depth must fit between the bore and the rim")
    if values["outer_diameter"] - 2.0 * values["groove_depth"] <= values["bore_diameter"]:
        raise _infeasible("groove would cut into the bore")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"PULLEY_OD = {values['outer_diameter']!r}",
        f"PULLEY_WIDTH = {values['width']!r}",
        f"PULLEY_BORE = {values['bore_diameter']!r}",
        f"GROOVE_DEPTH = {values['groove_depth']!r}",
        f"GROOVE_WIDTH = {values['groove_width']!r}",
        "",
        "body = Pos(0, 0, PULLEY_WIDTH / 2) * Cylinder(",
        "    radius=PULLEY_OD / 2, height=PULLEY_WIDTH",
        ")",
        "GROOVE_RING_OUTER = PULLEY_OD / 2",
        "GROOVE_RING_INNER = PULLEY_OD / 2 - GROOVE_DEPTH",
        "ring_outer = Pos(0, 0, PULLEY_WIDTH / 2) * Cylinder(",
        "    radius=GROOVE_RING_OUTER, height=GROOVE_WIDTH",
        ")",
        "ring_inner = Pos(0, 0, PULLEY_WIDTH / 2) * Cylinder(",
        "    radius=GROOVE_RING_INNER, height=GROOVE_WIDTH",
        ")",
        "groove = ring_outer - ring_inner",
        "pulley = body - groove",
        "bore_cutter = Pos(0, 0, PULLEY_WIDTH / 2) * Cylinder(",
        "    radius=PULLEY_BORE / 2, height=PULLEY_WIDTH + 2.0",
        ")",
        "pulley = pulley - bore_cutter",
        "show(pulley, name='pulley')",
        "_cadforge_parts = {'pulley': pulley}",
        "result = 'cadforge-pulley-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    outer_r = values["outer_diameter"] / 2.0
    bore_r = values["bore_diameter"] / 2.0
    body = math.pi * (outer_r**2 - bore_r**2) * values["width"]
    groove_inner_r = outer_r - values["groove_depth"]
    groove = math.pi * (outer_r**2 - groove_inner_r**2) * values["groove_width"]
    return body - groove


def expected_parts() -> tuple[str, ...]:
    return ("pulley",)


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"pulley"}),
        build_source=build_source,
        assembly_target="pulley",
        parts=("pulley",),
        volume_of=expected_volume,
        version="0.1",
        description="Flat-belt pulley with center bore and rectangular groove.",
        license="MIT",
    )
)
