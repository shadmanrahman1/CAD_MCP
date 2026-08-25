"""SHAFT-PULLEY v0.1: concentric shaft and pulley precision-mechanical pair."""

from __future__ import annotations

import math
from typing import Any

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "shaft-pulley/0.1"

_PARAMETER_NAMES = (
    "shaft_diameter",
    "shaft_length",
    "pulley_outer_diameter",
    "pulley_width",
    "pulley_bore_diameter",
)


def default_parameters() -> dict[str, float]:
    return {
        "shaft_diameter": 12.0,
        "shaft_length": 80.0,
        "pulley_outer_diameter": 60.0,
        "pulley_width": 20.0,
        "pulley_bore_diameter": 12.05,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"parameters incomplete: {', '.join(missing)}")
    if values["shaft_length"] <= values["pulley_width"]:
        raise _infeasible("shaft must be longer than the pulley is wide")
    if not 0.0 < values["pulley_bore_diameter"] < values["pulley_outer_diameter"]:
        raise _infeasible("pulley bore must be positive and inside the rim")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"SHAFT_DIA = {values['shaft_diameter']!r}",
        f"SHAFT_LEN = {values['shaft_length']!r}",
        f"PULLEY_OD = {values['pulley_outer_diameter']!r}",
        f"PULLEY_W = {values['pulley_width']!r}",
        f"PULLEY_BORE = {values['pulley_bore_diameter']!r}",
        "",
        "shaft = Pos(0, 0, SHAFT_LEN / 2) * Cylinder(",
        "    radius=SHAFT_DIA / 2, height=SHAFT_LEN",
        ")",
        "show(shaft, name='shaft')",
        "",
        "pulley_body = Pos(0, 0, SHAFT_LEN - PULLEY_W / 2) * Cylinder(",
        "    radius=PULLEY_OD / 2, height=PULLEY_W",
        ")",
        "bore = Pos(0, 0, SHAFT_LEN - PULLEY_W / 2) * Cylinder(",
        "    radius=PULLEY_BORE / 2, height=PULLEY_W + 2.0",
        ")",
        "pulley = pulley_body - bore",
        "show(pulley, name='pulley')",
        "_cadforge_parts = {'shaft': shaft, 'pulley': pulley}",
        "assembly = Compound(children=[shaft, pulley])",
        "show(assembly, name='shaft_pulley')",
        "_cadforge_parts['shaft_pulley'] = assembly",
        "result = 'cadforge-shaft-pulley-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    shaft = math.pi * (values["shaft_diameter"] / 2.0) ** 2 * values["shaft_length"]
    pulley = (
        math.pi
        * (
            (values["pulley_outer_diameter"] / 2.0) ** 2
            - (values["pulley_bore_diameter"] / 2.0) ** 2
        )
        * values["pulley_width"]
    )
    return shaft + pulley


def expected_parts() -> tuple[str, ...]:
    return ("shaft", "pulley", "shaft_pulley")


def observable_parts(values: dict[str, float]) -> tuple[str, ...]:
    return ("shaft", "pulley", "shaft_pulley")


def assembly_metadata(values: dict[str, float]) -> dict[str, Any]:
    return {
        "root": "shaft_pulley",
        "instances": [
            {
                "instance_id": "shaft",
                "definition_key": "shaft",
                "placement": {
                    "x_mm": 0.0,
                    "y_mm": 0.0,
                    "z_mm": 0.0,
                    "rot_x_deg": 0.0,
                    "rot_y_deg": 0.0,
                    "rot_z_deg": 0.0,
                },
            },
            {
                "instance_id": "pulley",
                "definition_key": "pulley",
                "placement": {
                    "x_mm": 0.0,
                    "y_mm": 0.0,
                    "z_mm": round(values["shaft_length"] - values["pulley_width"] / 2, 9),
                    "rot_x_deg": 0.0,
                    "rot_y_deg": 0.0,
                    "rot_z_deg": 0.0,
                },
            },
        ],
        "relationships": [{"kind": "concentric_z", "child": "pulley", "reference": "shaft"}],
        "relationship_kinds": ["concentric_z"],
    }


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"shaft_pulley"}),
        build_source=build_source,
        assembly_target="shaft_pulley",
        parts=expected_parts(),
        version="0.1",
        description="Concentric shaft-and-pulley mechanical pair.",
        license="MIT",
        kind="assembly",
        assembly_metadata_of=assembly_metadata,
    )
)
