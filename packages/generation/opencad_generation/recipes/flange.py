"""FLANGE v0.1 recipe: circular plate with bore and bolt-circle holes."""

from __future__ import annotations

import math

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "flange/0.1"

_PARAMETER_NAMES = (
    "outer_diameter",
    "bore_diameter",
    "thickness",
    "bolt_hole_diameter",
    "bolt_circle_diameter",
    "bolt_hole_count",
)


def default_parameters() -> dict[str, float]:
    return {
        "outer_diameter": 100.0,
        "bore_diameter": 40.0,
        "thickness": 10.0,
        "bolt_hole_diameter": 8.0,
        "bolt_circle_diameter": 75.0,
        "bolt_hole_count": 4.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"flange parameters are incomplete: {', '.join(missing)}")
    if values["thickness"] <= 0.0:
        raise _infeasible("thickness must be positive")
    if not 0.0 < values["bore_diameter"] < values["outer_diameter"]:
        raise _infeasible("bore must be positive and smaller than the outer diameter")
    bolt_count = int(values["bolt_hole_count"])
    if bolt_count < 2 or bolt_count > 24 or bolt_count != values["bolt_hole_count"]:
        raise _infeasible("bolt hole count must be an integer between 2 and 24")
    bolt_r = values["bolt_circle_diameter"] / 2.0
    hole_r = values["bolt_hole_diameter"] / 2.0
    bore_r = values["bore_diameter"] / 2.0
    outer_r = values["outer_diameter"] / 2.0
    if bolt_r - hole_r <= bore_r:
        raise _infeasible("bolt holes merge into the bore")
    if bolt_r + hole_r >= outer_r:
        raise _infeasible("bolt holes escape the outer rim")
    spacing_angle = 2.0 * math.pi / bolt_count
    chord = 2.0 * bolt_r * math.sin(spacing_angle / 2.0)
    if chord <= values["bolt_hole_diameter"] + 1.0:
        raise _infeasible("adjacent bolt holes merge")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    count = int(values["bolt_hole_count"])
    lines = [
        "from build123d import *",
        "",
        f"FLANGE_OD = {values['outer_diameter']!r}",
        f"FLANGE_BORE = {values['bore_diameter']!r}",
        f"FLANGE_THICKNESS = {values['thickness']!r}",
        f"BOLT_HOLE_DIA = {values['bolt_hole_diameter']!r}",
        f"BOLT_CIRCLE_DIA = {values['bolt_circle_diameter']!r}",
        f"BOLT_HOLE_COUNT = {count}",
        "",
        "import math as _math",
        "",
        "flange = Pos(0, 0, FLANGE_THICKNESS / 2) * Cylinder(",
        "    radius=FLANGE_OD / 2, height=FLANGE_THICKNESS",
        ")",
        "bore_cutter = Pos(0, 0, FLANGE_THICKNESS / 2) * Cylinder(",
        "    radius=FLANGE_BORE / 2, height=FLANGE_THICKNESS + 2.0",
        ")",
        "flange = flange - bore_cutter",
        "for index in range(BOLT_HOLE_COUNT):",
        "    angle = 2.0 * _math.pi * index / BOLT_HOLE_COUNT",
        "    cx = (BOLT_CIRCLE_DIA / 2) * _math.cos(angle)",
        "    cy = (BOLT_CIRCLE_DIA / 2) * _math.sin(angle)",
        "    cutter = Pos(cx, cy, FLANGE_THICKNESS / 2) * Cylinder(",
        "        radius=BOLT_HOLE_DIA / 2, height=FLANGE_THICKNESS + 2.0",
        "    )",
        "    flange = flange - cutter",
        "show(flange, name='flange')",
        "_cadforge_parts = {'flange': flange}",
        "result = 'cadforge-flange-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    outer_r = values["outer_diameter"] / 2.0
    bore_r = values["bore_diameter"] / 2.0
    bolt_r = values["bolt_hole_diameter"] / 2.0
    body = math.pi * (outer_r**2 - bore_r**2) * values["thickness"]
    bolts = int(values["bolt_hole_count"]) * math.pi * bolt_r**2 * values["thickness"]
    return body - bolts


def expected_parts() -> tuple[str, ...]:
    return ("flange",)


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"flange"}),
        build_source=build_source,
        assembly_target="flange",
        parts=("flange",),
        volume_of=expected_volume,
        version="0.1",
        description="Circular flange with center bore and bolt-circle holes.",
        license="MIT",
    )
)
