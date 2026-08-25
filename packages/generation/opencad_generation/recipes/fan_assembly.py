"""FAN-ASSEMBLY v0.1: parametric axial desk fan with N patterned blades.

Rotor axis is Z (axial-up); initial rotor phase 0 degrees. Components remain
semantically distinct: base, stand column, motor housing, shaft, hub,
blade_01..N (radial_pattern instances of one blade definition), rear_guard,
front_guard. Guards are bounded rings; no pathological spoke generation.
"""

from __future__ import annotations

import math
from typing import Any

from opencad_designspec.spec import DesignSpec

from opencad_generation.assembly import Transform
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.recipes import Recipe, register

RECIPE_ID = "fan-assembly/0.1"

_PARAMETER_NAMES = (
    "fan_diameter",
    "blade_count",
    "hub_diameter",
    "hub_depth",
    "shaft_diameter",
    "motor_housing_diameter",
    "motor_housing_thickness",
    "guard_diameter",
    "guard_ring_width",
    "guard_offset",
    "base_width",
    "base_depth",
    "base_thickness",
    "stand_height",
    "blade_thickness",
)


def default_parameters() -> dict[str, float]:
    return {
        "fan_diameter": 300.0,
        "blade_count": 5.0,
        "hub_diameter": 70.0,
        "hub_depth": 18.0,
        "shaft_diameter": 8.0,
        "motor_housing_diameter": 90.0,
        "motor_housing_thickness": 30.0,
        "guard_diameter": 330.0,
        "guard_ring_width": 6.0,
        "guard_offset": 12.0,
        "base_width": 160.0,
        "base_depth": 160.0,
        "base_thickness": 12.0,
        "stand_height": 350.0,
        "blade_thickness": 3.0,
    }


def check_feasible(values: dict[str, float]) -> None:
    missing = [name for name in _PARAMETER_NAMES if name not in values]
    if missing:
        raise _infeasible(f"fan parameters are incomplete: {', '.join(missing)}")
    count = int(values["blade_count"])
    if count < 3 or count > 8 or count != values["blade_count"]:
        raise _infeasible("blade count must be an integer between 3 and 8")
    if not 0.0 < values["hub_diameter"] < values["fan_diameter"]:
        raise _infeasible("hub must be positive and smaller than the fan diameter")
    if not 0.0 < values["shaft_diameter"] < values["hub_diameter"]:
        raise _infeasible("shaft must fit inside the hub")
    clearance = (values["guard_diameter"] - values["fan_diameter"]) / 2.0
    if clearance <= 0.0:
        raise _infeasible("guard clearance must be positive")
    if values["guard_offset"] <= 0.0:
        raise _infeasible("guard offset must be positive")
    if values["stand_height"] < values["motor_housing_thickness"] + 20.0:
        raise _infeasible("stand too short for the motor housing")


def build_source(spec: DesignSpec, values: dict[str, float]) -> str:
    check_feasible(values)
    count = int(values["blade_count"])
    rotor_z = (
        values["base_thickness"] + values["stand_height"] + values["motor_housing_thickness"] / 2
    )
    hub_r = values["hub_diameter"] / 2
    blade_len = (values["fan_diameter"] / 2) - hub_r - 2.0
    blade_z = round(rotor_z + values["motor_housing_thickness"] / 2 + values["hub_depth"] / 2, 9)
    lines = [
        "from build123d import *",
        "import math as _math",
        "",
        f"FAN_DIA = {values['fan_diameter']!r}",
        f"BLADE_COUNT = {count}",
        f"HUB_DIA = {values['hub_diameter']!r}",
        f"HUB_DEPTH = {values['hub_depth']!r}",
        f"SHAFT_DIA = {values['shaft_diameter']!r}",
        f"MOTOR_DIA = {values['motor_housing_diameter']!r}",
        f"MOTOR_T = {values['motor_housing_thickness']!r}",
        f"GUARD_DIA = {values['guard_diameter']!r}",
        f"GUARD_RING_W = {values['guard_ring_width']!r}",
        f"GUARD_OFFSET = {values['guard_offset']!r}",
        f"BASE_W = {values['base_width']!r}",
        f"BASE_D = {values['base_depth']!r}",
        f"BASE_T = {values['base_thickness']!r}",
        f"STAND_H = {values['stand_height']!r}",
        f"BLADE_T = {values['blade_thickness']!r}",
        "",
        f"ROTOR_Z = {rotor_z!r}",
        "",
        "base = Pos(0, 0, BASE_T / 2) * Box(BASE_W, BASE_D, BASE_T)",
        "show(base, name='base')",
        "",
        "stand = Pos(0, 0, BASE_T + STAND_H / 2) * Cylinder(",
        "    radius=14.0, height=STAND_H",
        ")",
        "show(stand, name='stand')",
        "",
        "motor_housing = Pos(0, 0, ROTOR_Z) * Cylinder(",
        "    radius=MOTOR_DIA / 2, height=MOTOR_T",
        ")",
        "show(motor_housing, name='motor_housing')",
        "",
        "shaft = Pos(0, 0, ROTOR_Z) * Cylinder(",
        "    radius=SHAFT_DIA / 2, height=MOTOR_T + HUB_DEPTH + 4.0",
        ")",
        "show(shaft, name='shaft')",
        "",
        "hub = Pos(0, 0, ROTOR_Z + MOTOR_T / 2 + HUB_DEPTH / 2) * Cylinder(",
        "    radius=HUB_DIA / 2, height=HUB_DEPTH",
        ")",
        "show(hub, name='hub')",
        "",
        "blade_len = FAN_DIA / 2 - HUB_DIA / 2 - 2.0",
        "radial_r = HUB_DIA / 2 + blade_len / 2",
        f"BLADE_Z = {blade_z!r}",
        "_definitions = {}",
        "def _build_blade():",
        "    blade = Box(blade_len, 24.0, BLADE_T)",
        "    return Rot(Y=18.0) * blade",
        "_definitions['blade'] = _build_blade",
        "",
    ]
    for index in range(count):
        angle = 360.0 * index / count
        rad = math.radians(angle)
        hub_r = values["hub_diameter"] / 2
        blade_len = (values["fan_diameter"] / 2) - hub_r - 2.0
        radial_r = hub_r + blade_len / 2
        cx = radial_r * math.cos(rad)
        cy = radial_r * math.sin(rad)
        lines.extend(
            [
                f"blade_{index + 1:02d} = (Pos({cx!r}, {cy!r}, BLADE_Z)",
                f"    * Rot(Z={angle!r})) * _definitions['blade']()",
                f"show(blade_{index + 1:02d}, name='blade_{index + 1:02d}')",
            ]
        )
    lines.extend(
        [
            "",
            "def _build_guard():",
            "    ring_outer = Pos(0, 0, ROTOR_Z) * Cylinder(",
            "        radius=GUARD_DIA / 2, height=GUARD_RING_W",
            "    )",
            "    ring_inner = Pos(0, 0, ROTOR_Z) * Cylinder(",
            "        radius=GUARD_DIA / 2 - GUARD_RING_W, height=GUARD_RING_W",
            "    )",
            "    return ring_outer - ring_inner",
            "_definitions['guard'] = _build_guard",
            "",
            "rear_guard = Pos(0, 0, ROTOR_Z - GUARD_OFFSET) * _definitions['guard']()",
            "show(rear_guard, name='rear_guard')",
            "front_guard = Pos(0, 0, ROTOR_Z + GUARD_OFFSET) * _definitions['guard']()",
            "show(front_guard, name='front_guard')",
            "",
        ]
    )
    part_names = (
        ["base", "stand", "motor_housing", "shaft", "hub"]
        + [f"blade_{i + 1:02d}" for i in range(count)]
        + ["rear_guard", "front_guard"]
    )
    children = ", ".join(part_names)
    lines.extend(
        [
            f"fan_assembly = Compound(children=[{children}])",
            "show(fan_assembly, name='fan_assembly')",
            "_cadforge_parts = {"
            + ", ".join(f"'{n}': {n}" for n in part_names)
            + ", 'fan_assembly': fan_assembly}",
            "result = 'cadforge-fan-built'",
        ]
    )
    return "\n".join(lines)


def observable_parts_for(values: dict[str, float]) -> tuple[str, ...]:
    count = int(values["blade_count"])
    return (
        "base",
        "stand",
        "motor_housing",
        "shaft",
        "hub",
        *(f"blade_{i + 1:02d}" for i in range(count)),
        "rear_guard",
        "front_guard",
        "fan_assembly",
    )


def radial_r_for(values: dict[str, float]) -> float:
    hub_r = values["hub_diameter"] / 2
    blade_len = (values["fan_diameter"] / 2) - hub_r - 2.0
    return hub_r + blade_len / 2


def assembly_metadata(values: dict[str, float]) -> dict[str, Any]:
    count = int(values["blade_count"])
    rotor_z = (
        values["base_thickness"] + values["stand_height"] + values["motor_housing_thickness"] / 2
    )
    instances: list[dict[str, Any]] = []
    for name, z in (
        ("base", values["base_thickness"] / 2),
        ("stand", values["base_thickness"] + values["stand_height"] / 2),
        ("motor_housing", rotor_z),
        ("shaft", rotor_z),
        ("hub", rotor_z + values["motor_housing_thickness"] / 2 + values["hub_depth"] / 2),
        ("rear_guard", rotor_z - values["guard_offset"]),
        ("front_guard", rotor_z + values["guard_offset"]),
    ):
        instances.append(
            {
                "instance_id": name,
                "definition_key": name,
                "placement": Transform(z_mm=round(z, 9)).model_dump(),
            }
        )
    for i in range(count):
        angle = 360.0 * i / count
        rad = math.radians(angle)
        blade_z = rotor_z + values["motor_housing_thickness"] / 2 + values["hub_depth"] / 2
        instances.append(
            {
                "instance_id": f"blade_{i + 1:02d}",
                "definition_key": "blade",
                "placement": Transform(
                    x_mm=round(radial_r_for(values) * math.cos(rad), 9),
                    y_mm=round(radial_r_for(values) * math.sin(rad), 9),
                    z_mm=round(blade_z, 9),
                    rot_z_deg=angle,
                ).model_dump(),
            }
        )
    relationships: list[dict[str, str]] = [
        {"kind": "concentric_z", "child": child, "reference": "shaft"}
        for child in ("hub", "motor_housing", "front_guard", "rear_guard")
    ]
    relationships.append({"kind": "fixed_offset", "child": "stand", "reference": "base"})
    relationships.append({"kind": "radial_pattern", "child": "blade_*", "reference": "hub"})
    return {
        "root": "fan_assembly",
        "instances": instances,
        "relationships": relationships,
        "relationship_kinds": sorted({r["kind"] for r in relationships}),
    }


def _infeasible(reason: str) -> GenerationError:
    return GenerationError(GenerationErrorCode.RECIPE_INFEASIBLE, reason)


register(
    Recipe(
        recipe_id=RECIPE_ID,
        families=frozenset({"fan"}),
        build_source=build_source,
        assembly_target="fan_assembly",
        parts=(),
        parts_for=observable_parts_for,
        version="0.1",
        description="Axial desk fan with patterned blades and two guards.",
        license="MIT",
        kind="assembly",
        assembly_metadata_of=assembly_metadata,
    )
)
