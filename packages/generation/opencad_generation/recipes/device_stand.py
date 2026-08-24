"""DEVICE-STAND v0.1 recipe: base plate with slotted vertical back support.

Axis-aligned v0.1: the device rests on the base against the back panel,
seated in a front-facing groove. The inclined-panel variant is deliberately
deferred so every claimed dimension is kernel-verifiable without rotation
math. Slot presence/dimensions are proven by the analytic volume benchmark
and the registered slot cutter observation.
"""

from __future__ import annotations

from opencad_designspec.spec import DesignSpec

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "device-stand/0.1"

_PARAMETER_NAMES = (
    "base_length",
    "base_width",
    "base_thickness",
    "back_height",
    "back_thickness",
    "slot_width",
    "slot_depth",
    "slot_height",
)


def default_parameters() -> dict[str, float]:
    return {
        "base_length": 90.0,
        "base_width": 70.0,
        "base_thickness": 6.0,
        "back_height": 110.0,
        "back_thickness": 8.0,
        "slot_width": 60.0,
        "slot_depth": 5.0,
        "slot_height": 14.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"stand parameters are incomplete: {', '.join(missing)}")
    if values["base_thickness"] <= 0.0 or values["back_thickness"] <= 0.0:
        raise _infeasible("thicknesses must be positive")
    if values["back_thickness"] <= values["slot_depth"]:
        raise _infeasible("slot depth consumes the entire back panel")
    if 30.0 + values["slot_height"] >= values["back_height"] - 2.0:
        raise _infeasible("slot bottom offset plus slot height must stay inside the back panel")
    if values["slot_height"] >= values["back_height"] - 10.0:
        raise _infeasible("slot leaves too little back panel vertically")
    if values["slot_width"] > values["base_width"] - 4.0:
        raise _infeasible("slot leaves too little material sideways")
    if values["slot_depth"] + 2.0 >= values["back_thickness"]:
        raise _infeasible("slot leaves too little rear wall")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    lines = [
        "from build123d import *",
        "",
        f"BASE_LENGTH = {values['base_length']!r}",
        f"BASE_WIDTH = {values['base_width']!r}",
        f"BASE_T = {values['base_thickness']!r}",
        f"BACK_HEIGHT = {values['back_height']!r}",
        f"BACK_T = {values['back_thickness']!r}",
        f"SLOT_W = {values['slot_width']!r}",
        f"SLOT_DEPTH = {values['slot_depth']!r}",
        f"SLOT_H = {values['slot_height']!r}",
        "SLOT_BOTTOM_Z = 30.0",
        "",
        "base = Pos(0, 0, BASE_T / 2) * Box(BASE_LENGTH, BASE_WIDTH, BASE_T)",
        "",
        "back_x = BASE_LENGTH / 2 - BACK_T / 2",
        "back_z = BASE_T + BACK_HEIGHT / 2",
        "back_panel = Pos(back_x, 0, back_z) * Box(BACK_T, BASE_WIDTH, BACK_HEIGHT)",
        "",
        "slot_cx = back_x + BACK_T / 2 - SLOT_DEPTH / 2",
        "slot_cz = BASE_T + SLOT_BOTTOM_Z + SLOT_H / 2",
        "device_slot = Pos(slot_cx, 0, slot_cz) * Box(SLOT_DEPTH, SLOT_W, SLOT_H)",
        "back_panel = back_panel - device_slot",
        "stand = base + back_panel",
        "",
        "show(base, name='stand_base')",
        "_cadforge_parts = {'stand_base': base}",
        "show(back_panel, name='back_panel')",
        "_cadforge_parts['back_panel'] = back_panel",
        "show(device_slot, name='device_slot')",
        "_cadforge_parts['device_slot'] = device_slot",
        "show(stand, name='stand')",
        "_cadforge_parts['stand'] = stand",
        "result = 'cadforge-stand-built'",
    ]
    return "\n".join(lines)


def expected_volume(values: dict[str, float]) -> float:
    base = values["base_length"] * values["base_width"] * values["base_thickness"]
    back = values["back_thickness"] * values["base_width"] * values["back_height"]
    slot = values["slot_depth"] * values["slot_width"] * values["slot_height"]
    return base + back - slot


def expected_parts() -> tuple[str, ...]:
    return ("stand_base", "back_panel", "device_slot", "stand")


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"device_stand"}),
        build_source=build_source,
        assembly_target="stand",
        parts=("stand_base", "back_panel", "device_slot", "stand"),
        volume_of=expected_volume,
        version="0.1",
        description="Phone/device stand: base with slotted vertical back support.",
        license="MIT",
    )
)
