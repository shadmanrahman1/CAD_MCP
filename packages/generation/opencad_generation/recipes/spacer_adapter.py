"""SPACER-ADAPTER v0.1 recipe: cylindrical tube (OD/bore/length)."""

from __future__ import annotations

import math

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "spacer-adapter/0.1"

_PARAMETER_NAMES = ("outer_diameter", "inner_diameter", "length")


def default_parameters() -> dict[str, float]:
    return {"outer_diameter": 20.0, "inner_diameter": 10.0, "length": 25.0}


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"spacer parameters are incomplete: {', '.join(missing)}")
    if values["inner_diameter"] <= 0.0:
        raise _infeasible("inner diameter must be positive")
    if values["inner_diameter"] >= values["outer_diameter"]:
        raise _infeasible("bore must be smaller than the outer diameter")
    if values["length"] <= 0.0:
        raise _infeasible("length must be positive")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"SPACER_OUTER_DIAMETER = {values['outer_diameter']!r}",
        f"SPACER_INNER_DIAMETER = {values['inner_diameter']!r}",
        f"SPACER_LENGTH = {values['length']!r}",
        "SPACER_BORE_RADIUS = SPACER_INNER_DIAMETER / 2",
        "",
        "outer = Pos(0, 0, SPACER_LENGTH / 2) * Cylinder(",
        "    radius=SPACER_OUTER_DIAMETER / 2, height=SPACER_LENGTH",
        ")",
        "bore = Pos(0, 0, SPACER_LENGTH / 2) * Cylinder(",
        "    radius=SPACER_BORE_RADIUS, height=SPACER_LENGTH + 2.0",
        ")",
        "spacer = outer - bore",
        "show(spacer, name='spacer')",
        "_cadforge_parts = {'spacer': spacer}",
        "result = 'cadforge-spacer-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    outer_r = values["outer_diameter"] / 2.0
    inner_r = values["inner_diameter"] / 2.0
    return math.pi * (outer_r**2 - inner_r**2) * values["length"]


def expected_parts() -> tuple[str, ...]:
    return ("spacer",)


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"spacer_adapter"}),
        build_source=build_source,
        assembly_target="spacer",
        parts=("spacer",),
        volume_of=expected_volume,
        version="0.1",
        description="Cylindrical tube spacer with through-bore.",
        license="MIT",
    )
)
