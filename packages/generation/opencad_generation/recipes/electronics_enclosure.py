"""ELECTRONICS-ENCLOSURE v0.1 recipe: hollow open-top box.

Adapted from the Cadless sample catalog (MIT, InnoLingua Inc.):
catalog/fixture-catalog/project-box steps/03.py (hollow-from-top leaving
floor/walls). The upstream corner-boss step (04.py) is deliberately deferred:
boss fusion requires assembly-aware volume accounting planned for G-06.
The cavity cutter is registered as a named part so the produced void region
is measured as built (including its floor offset).
"""

from __future__ import annotations

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "electronics-enclosure/0.1"

ORIGIN = {
    "origin_project": "Cadless",
    "origin_repository": "https://github.com/cadlesslab/Cadless",
    "origin_commit": "5f1b7751e1df463b2783887dd77f3a0c027ce756",
    "origin_path": "catalog/fixture-catalog/project-box/steps/03.py",
    "origin_license": "MIT",
    "origin_author": "InnoLingua Inc.",
    "adaptation_note": (
        "hollow-from-top technique adapted; parameters renamed to CADForge "
        "conventions; cavity cutter registered as a named semantic part; "
        "corner bosses and pilot holes deferred to G-06"
    ),
}

_PARAMETER_NAMES = (
    "outer_length",
    "outer_width",
    "outer_height",
    "wall_thickness",
    "floor_thickness",
)


def default_parameters() -> dict[str, float]:
    return {
        "outer_length": 120.0,
        "outer_width": 80.0,
        "outer_height": 35.0,
        "wall_thickness": 2.5,
        "floor_thickness": 2.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"enclosure parameters are incomplete: {', '.join(missing)}")
    if values["wall_thickness"] <= 0.0 or values["floor_thickness"] <= 0.0:
        raise _infeasible("wall and floor thickness must be positive")
    if 2.0 * values["wall_thickness"] >= values["outer_length"]:
        raise _infeasible("walls close the enclosure along the length")
    if 2.0 * values["wall_thickness"] >= values["outer_width"]:
        raise _infeasible("walls close the enclosure along the width")
    if values["floor_thickness"] >= values["outer_height"]:
        raise _infeasible("floor fills the enclosure")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"OUTER_LENGTH = {values['outer_length']!r}",
        f"OUTER_WIDTH = {values['outer_width']!r}",
        f"OUTER_HEIGHT = {values['outer_height']!r}",
        f"WALL_T = {values['wall_thickness']!r}",
        f"FLOOR_T = {values['floor_thickness']!r}",
        "",
        "body = Box(OUTER_LENGTH, OUTER_WIDTH, OUTER_HEIGHT,",
        "           align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "cavity_cutter = Box(",
        "    OUTER_LENGTH - 2 * WALL_T,",
        "    OUTER_WIDTH - 2 * WALL_T,",
        "    OUTER_HEIGHT,",
        "    align=(Align.CENTER, Align.CENTER, Align.MIN),",
        ")",
        "cavity_cutter = Pos(0, 0, FLOOR_T) * cavity_cutter",
        "body = body - cavity_cutter",
        "show(body, name='enclosure_body')",
        "show(cavity_cutter, name='cavity')",
        "_cadforge_parts = {'enclosure_body': body, 'cavity': cavity_cutter}",
        "result = 'cadforge-enclosure-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    outer = values["outer_length"] * values["outer_width"] * values["outer_height"]
    cavity_l = values["outer_length"] - 2.0 * values["wall_thickness"]
    cavity_w = values["outer_width"] - 2.0 * values["wall_thickness"]
    cavity_h = values["outer_height"] - values["floor_thickness"]
    cavity = cavity_l * cavity_w * cavity_h
    return outer - cavity


def expected_parts() -> tuple[str, ...]:
    return ("enclosure_body", "cavity")


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"electronics_enclosure", "enclosure"}),
        build_source=build_source,
        assembly_target="enclosure_body",
        parts=("enclosure_body", "cavity"),
        volume_of=expected_volume,
        version="0.1",
        description="Open-top electronics enclosure with floor and side walls.",
        license="MIT",
        origin=ORIGIN,
    )
)
