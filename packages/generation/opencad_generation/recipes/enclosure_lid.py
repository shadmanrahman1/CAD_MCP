"""ENCLOSURE-LID v0.1: electronics enclosure upgraded to body + lid + bosses.

Body adapts the Cadless project-box hollow-from-top technique (MIT) and now
fuses four cylindrical corner bosses honestly (G-05 deferred them). The lid
is a separate placed component related by a fixed planar offset above the
body opening.
"""

from __future__ import annotations

import math
from typing import Any

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "enclosure-lid/0.1"

ORIGIN = {
    "origin_project": "Cadless",
    "origin_repository": "https://github.com/cadlesslab/Cadless",
    "origin_commit": "5f1b7751e1df463b2783887dd77f3a0c027ce756",
    "origin_path": "catalog/fixture-catalog/project-box/steps/03.py, steps/04.py",
    "origin_license": "MIT",
    "origin_author": "InnoLingua Inc.",
    "adaptation_note": (
        "hollow-from-top plus cylindrical corner bosses (adapted from the "
        "upstream boss step); lid added as a separate CADForge component"
    ),
}

_PARAMETER_NAMES = (
    "outer_length",
    "outer_width",
    "outer_height",
    "wall_thickness",
    "floor_thickness",
    "lid_thickness",
    "boss_radius",
)


def default_parameters() -> dict[str, float]:
    return {
        "outer_length": 120.0,
        "outer_width": 80.0,
        "outer_height": 35.0,
        "wall_thickness": 2.5,
        "floor_thickness": 2.0,
        "lid_thickness": 3.0,
        "boss_radius": 5.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"parameters incomplete: {', '.join(missing)}")
    if values["lid_thickness"] <= 0.0 or values["boss_radius"] <= 0.0:
        raise _infeasible("lid thickness and boss radius must be positive")
    if 2.0 * values["wall_thickness"] >= min(values["outer_length"], values["outer_width"]):
        raise _infeasible("walls close the enclosure")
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
        f"LID_T = {values['lid_thickness']!r}",
        f"BOSS_R = {values['boss_radius']!r}",
        "",
        "body = Box(OUTER_LENGTH, OUTER_WIDTH, OUTER_HEIGHT,",
        "           align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "cavity_cutter = Box(",
        "    OUTER_LENGTH - 2 * WALL_T,",
        "    OUTER_WIDTH - 2 * WALL_T,",
        "    OUTER_HEIGHT,",
        "    align=(Align.CENTER, Align.CENTER, Align.MIN),",
        ")",
        "body = body - Pos(0, 0, FLOOR_T) * cavity_cutter",
        "",
        "boss_h = OUTER_HEIGHT - FLOOR_T",
        "for sx in (-1.0, 1.0):",
        "    for sy in (-1.0, 1.0):",
        "        cx = sx * (OUTER_LENGTH / 2 - WALL_T - BOSS_R)",
        "        cy = sy * (OUTER_WIDTH / 2 - WALL_T - BOSS_R)",
        "        body = body + Pos(cx, cy, FLOOR_T) * Cylinder(",
        "            radius=BOSS_R, height=boss_h,",
        "            align=(Align.CENTER, Align.CENTER, Align.MIN),",
        "        )",
        "show(body, name='enclosure_body')",
        "_cadforge_parts = {'enclosure_body': body}",
        "",
        "lid = Pos(0, 0, OUTER_HEIGHT + LID_T / 2) * Box(",
        "    OUTER_LENGTH, OUTER_WIDTH, LID_T",
        ")",
        "show(lid, name='lid')",
        "_cadforge_parts['lid'] = lid",
        "assembly = Compound(children=[body, lid])",
        "show(assembly, name='enclosure_assembly')",
        "_cadforge_parts['enclosure_assembly'] = assembly",
        "result = 'cadforge-enclosure-lid-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    outer = values["outer_length"] * values["outer_width"] * values["outer_height"]
    cavity_l = values["outer_length"] - 2.0 * values["wall_thickness"]
    cavity_w = values["outer_width"] - 2.0 * values["wall_thickness"]
    cavity_h = values["outer_height"] - values["floor_thickness"]
    boss_h = values["outer_height"] - values["floor_thickness"]
    body = (
        outer - cavity_l * cavity_w * cavity_h + 4.0 * math.pi * values["boss_radius"] ** 2 * boss_h
    )
    lid = values["outer_length"] * values["outer_width"] * values["lid_thickness"]
    return body + lid


def expected_parts() -> tuple[str, ...]:
    return ("enclosure_body", "lid", "enclosure_assembly")


def observable_parts(values: dict[str, float]) -> tuple[str, ...]:
    return expected_parts()


def assembly_metadata(values: dict[str, float]) -> dict[str, Any]:
    lid_z = values["outer_height"] + values["lid_thickness"] / 2
    return {
        "root": "enclosure_assembly",
        "instances": [
            {
                "instance_id": "enclosure_body",
                "definition_key": "enclosure_body",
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
                "instance_id": "lid",
                "definition_key": "lid",
                "placement": {
                    "x_mm": 0.0,
                    "y_mm": 0.0,
                    "z_mm": round(lid_z, 9),
                    "rot_x_deg": 0.0,
                    "rot_y_deg": 0.0,
                    "rot_z_deg": 0.0,
                },
            },
        ],
        "relationships": [
            {
                "kind": "fixed_offset",
                "child": "lid",
                "reference": "enclosure_body",
                "note": "planar offset above the opening",
            }
        ],
        "relationship_kinds": ["fixed_offset"],
    }


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"enclosure_lid"}),
        build_source=build_source,
        assembly_target="enclosure_assembly",
        parts=expected_parts(),
        version="0.1",
        description="Enclosure with fused corner bosses plus separate lid.",
        license="MIT",
        origin=ORIGIN,
        kind="assembly",
        assembly_metadata_of=assembly_metadata,
    )
)
