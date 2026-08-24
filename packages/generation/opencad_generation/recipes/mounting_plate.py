"""MOUNTING-PLATE v0.1 recipe: plate with four corner through-holes.

Adapted from the Cadless sample catalog (MIT, InnoLingua Inc.):
catalog/fixture-catalog/panel-mount-plate (steps/01.py base-on-Z alignment;
steps/05.py four-corner-hole rectangular pattern). Rewritten as
parameter-first constants with named hole cutters for verification.
"""

from __future__ import annotations

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "mounting-plate/0.1"

ORIGIN = {
    "origin_project": "Cadless",
    "origin_repository": "https://github.com/cadlesslab/Cadless",
    "origin_commit": "5f1b7751e1df463b2783887dd77f3a0c027ce756",
    "origin_path": "catalog/fixture-catalog/panel-mount-plate/steps/01.py, steps/05.py",
    "origin_license": "MIT",
    "origin_author": "InnoLingua Inc.",
    "adaptation_note": (
        "parameter-first constants; named hole cutters; CADForge assertions; "
        "four-corner-hole pattern is an adapted upstream technique"
    ),
}

_PARAMETER_NAMES = (
    "length",
    "width",
    "thickness",
    "hole_diameter",
    "hole_inset_x",
    "hole_inset_y",
)


def default_parameters() -> dict[str, float]:
    return {
        "length": 120.0,
        "width": 80.0,
        "thickness": 5.0,
        "hole_diameter": 6.0,
        "hole_inset_x": 12.0,
        "hole_inset_y": 10.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"plate parameters are incomplete: {', '.join(missing)}")
    if values["thickness"] <= 0.0 or values["hole_diameter"] <= 0.0:
        raise _infeasible("thickness and hole diameter must be positive")
    if 2.0 * values["hole_inset_x"] >= values["length"]:
        raise _infeasible("hole columns overlap along the length")
    if 2.0 * values["hole_inset_y"] >= values["width"]:
        raise _infeasible("hole rows overlap along the width")
    if values["hole_diameter"] / 2.0 >= min(
        values["hole_inset_x"],
        values["hole_inset_y"],
        values["length"] - 2.0 * values["hole_inset_x"],
        values["width"] - 2.0 * values["hole_inset_y"],
    ):
        raise _infeasible("holes escape or merge inside the plate")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"PLATE_LENGTH = {values['length']!r}",
        f"PLATE_WIDTH = {values['width']!r}",
        f"PLATE_THICKNESS = {values['thickness']!r}",
        f"HOLE_DIAMETER = {values['hole_diameter']!r}",
        f"HOLE_INSET_X = {values['hole_inset_x']!r}",
        f"HOLE_INSET_Y = {values['hole_inset_y']!r}",
        "",
        "plate = Pos(0, 0, PLATE_THICKNESS / 2) * Box(",
        "    PLATE_LENGTH, PLATE_WIDTH, PLATE_THICKNESS",
        ")",
        "",
        "HOLE_RADIUS = HOLE_DIAMETER / 2",
        "cutters = []",
        "for sign_x in (-1.0, 1.0):",
        "    for sign_y in (-1.0, 1.0):",
        "        cx = sign_x * (PLATE_LENGTH / 2 - HOLE_INSET_X)",
        "        cy = sign_y * (PLATE_WIDTH / 2 - HOLE_INSET_Y)",
        "        cutters.append(Pos(cx, cy, PLATE_THICKNESS / 2) * Cylinder(",
        "            radius=HOLE_RADIUS, height=PLATE_THICKNESS + 2.0",
        "        ))",
        "plate = plate - cutters[0] - cutters[1] - cutters[2] - cutters[3]",
        "show(plate, name='plate')",
        "_cadforge_parts = {'plate': plate}",
        "result = 'cadforge-plate-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    import math

    plate = values["length"] * values["width"] * values["thickness"]
    holes = 4.0 * math.pi * (values["hole_diameter"] / 2.0) ** 2 * values["thickness"]
    return plate - holes


def expected_parts() -> tuple[str, ...]:
    return ("plate",)


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"mounting_plate"}),
        build_source=build_source,
        assembly_target="plate",
        parts=("plate",),
        volume_of=expected_volume,
        version="0.1",
        description="Rectangular mounting plate with four corner holes.",
        license="MIT",
        origin=ORIGIN,
    )
)
