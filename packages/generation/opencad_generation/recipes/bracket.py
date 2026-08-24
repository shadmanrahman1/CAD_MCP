"""BRACKET v0.1 recipe: mounting plate with two verified through-holes."""

from __future__ import annotations

import math

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "bracket/0.1"

_PARAMETER_NAMES = (
    "length",
    "width",
    "thickness",
    "hole_diameter",
    "hole_center_spacing",
)


def default_parameters() -> dict[str, float]:
    return {
        "length": 100.0,
        "width": 60.0,
        "thickness": 10.0,
        "hole_diameter": 5.0,
        "hole_center_spacing": 70.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise GenerationError(
            GenerationErrorCode.RECIPE_INFEASIBLE,
            f"bracket recipe parameters are incomplete: {', '.join(missing)}",
        )
    if values["thickness"] <= 0.0:
        raise _infeasible("thickness must be positive")
    if values["hole_diameter"] <= 0.0:
        raise _infeasible("hole diameter must be positive")
    if values["hole_diameter"] >= values["width"]:
        raise _infeasible("hole diameter must be smaller than the bracket width")
    if values["hole_center_spacing"] <= 0.0:
        raise _infeasible("hole center spacing must be positive")
    if values["hole_center_spacing"] + values["hole_diameter"] >= values["length"]:
        raise _infeasible("holes do not fit inside the bracket length")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"BRACKET_LENGTH = {values['length']!r}",
        f"BRACKET_WIDTH = {values['width']!r}",
        f"THICKNESS = {values['thickness']!r}",
        f"HOLE_DIAMETER = {values['hole_diameter']!r}",
        f"HOLE_CENTER_SPACING = {values['hole_center_spacing']!r}",
        "HOLE_RADIUS = HOLE_DIAMETER / 2",
        "",
        "bracket = Box(BRACKET_LENGTH, BRACKET_WIDTH, THICKNESS)",
        "hole_left = Pos(-HOLE_CENTER_SPACING / 2, 0, 0) * Cylinder(HOLE_RADIUS, THICKNESS)",
        "hole_right = Pos(HOLE_CENTER_SPACING / 2, 0, 0) * Cylinder(HOLE_RADIUS, THICKNESS)",
        "bracket = bracket - hole_left - hole_right",
        "show(bracket, name='bracket')",
        "_cadforge_parts = {'bracket': bracket}",
        "result = 'cadforge-bracket-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    plate = values["length"] * values["width"] * values["thickness"]
    holes = 2.0 * math.pi * (values["hole_diameter"] / 2.0) ** 2 * values["thickness"]
    return plate - holes


def expected_parts() -> tuple[str, ...]:
    return ("bracket",)


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"bracket"}),
        build_source=build_source,
        assembly_target="bracket",
        parts=("bracket",),
        volume_of=expected_volume,
        version="0.1",
        description="Two-hole mounting bracket benchmark plate.",
        license="MIT",
    )
)
