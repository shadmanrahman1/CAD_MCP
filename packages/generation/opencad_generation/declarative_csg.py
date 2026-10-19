"""Strict declarative multi-part CSG and pattern assembly compiler.

Allows AI agents to construct complex multi-part 3D assemblies (including
angled coordinate frames, chamfers, fillets, hexagonal/polygonal prisms,
linear/honeycomb patterns, polar patterns, and lofted hull wedges) via
schema-validated millimetre/degree specifications without exposing arbitrary
Python execution.
"""

from __future__ import annotations

import math
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_PART_ID_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{0,47}$")


class CsgOperationSpec(BaseModel):
    """Single bounded CSG primitive, hull, or pattern operation in explicit mm/deg."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal[
        "box",
        "cylinder",
        "sphere",
        "cone",
        "hull_wedge",
        "linear_pattern",
        "polar_pattern",
    ]
    mode: Literal["add", "subtract", "intersect"] = "add"

    # Primitive dimensions in mm
    length_mm: float | None = Field(default=None, gt=0.0, le=5000.0)
    width_mm: float | None = Field(default=None, gt=0.0, le=5000.0)
    height_mm: float | None = Field(default=None, gt=0.0, le=5000.0)
    diameter_mm: float | None = Field(default=None, gt=0.0, le=5000.0)
    top_diameter_mm: float | None = Field(default=None, ge=0.0, le=5000.0)
    sides: int | None = Field(
        default=None,
        ge=3,
        le=64,
        description="Optional polygon side count (e.g. 6 for hexagonal vents/standoffs).",
    )
    chamfer_mm: float | None = Field(default=None, gt=0.0, le=500.0)
    fillet_mm: float | None = Field(default=None, gt=0.0, le=500.0)

    # Transform in mm and Euler XYZ degrees
    center_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)

    # Hull wedge parameters (rear box + front box loft/hull)
    rear_box_mm: tuple[float, float, float] | None = None
    rear_offset_mm: tuple[float, float, float] | None = None
    front_box_mm: tuple[float, float, float] | None = None
    front_offset_mm: tuple[float, float, float] | None = None

    # Pattern sub-shape ("box", "cylinder", "hex") and repetition parameters
    pattern_shape: Literal["box", "cylinder", "hex"] = "box"
    count_x: int = Field(default=1, ge=1, le=32)
    count_y: int = Field(default=1, ge=1, le=32)
    count_z: int = Field(default=1, ge=1, le=32)
    spacing_x_mm: float = Field(default=10.0, ge=0.0, le=2000.0)
    spacing_y_mm: float = Field(default=10.0, ge=0.0, le=2000.0)
    spacing_z_mm: float = Field(default=10.0, ge=0.0, le=2000.0)

    # Polar pattern parameters
    count: int = Field(default=4, ge=1, le=64)
    radius_mm: float = Field(default=20.0, ge=0.0, le=2000.0)
    start_angle_deg: float = Field(default=0.0, ge=-360.0, le=360.0)
    full_angle_deg: float = Field(default=360.0, gt=0.0, le=360.0)

    @model_validator(mode="after")
    def _validate_required_dimensions(self) -> CsgOperationSpec:
        if self.kind == "box":
            if self.length_mm is None or self.width_mm is None or self.height_mm is None:
                raise ValueError("box operation requires length_mm, width_mm, and height_mm")
        elif self.kind == "cylinder":
            if self.diameter_mm is None or self.height_mm is None:
                raise ValueError("cylinder operation requires diameter_mm and height_mm")
        elif self.kind == "sphere":
            if self.diameter_mm is None:
                raise ValueError("sphere operation requires diameter_mm")
        elif self.kind == "cone":
            if self.diameter_mm is None or self.top_diameter_mm is None or self.height_mm is None:
                raise ValueError(
                    "cone operation requires diameter_mm, top_diameter_mm, and height_mm"
                )
        elif self.kind == "hull_wedge":
            if (
                self.rear_box_mm is None
                or self.rear_offset_mm is None
                or self.front_box_mm is None
                or self.front_offset_mm is None
            ):
                raise ValueError(
                    "hull_wedge requires rear_box_mm, rear_offset_mm, "
                    "front_box_mm, and front_offset_mm"
                )
        elif self.kind in {"linear_pattern", "polar_pattern"}:
            if self.pattern_shape == "box":
                if self.length_mm is None or self.width_mm is None or self.height_mm is None:
                    raise ValueError(
                        f"{self.kind} with pattern_shape='box' requires "
                        "length_mm, width_mm, height_mm"
                    )
            else:
                if self.diameter_mm is None or self.height_mm is None:
                    raise ValueError(
                        f"{self.kind} with pattern_shape='{self.pattern_shape}' "
                        "requires diameter_mm, height_mm"
                    )
        return self


class CsgPartSpec(BaseModel):
    """Declarative specification for one named 3D solid part in an assembly."""

    model_config = ConfigDict(extra="forbid")

    part_id: str = Field(min_length=1, max_length=48)
    color_rgb: tuple[float, float, float] = (0.28, 0.65, 0.92)
    transparency: int = Field(default=0, ge=0, le=90)
    placement_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    operations: list[CsgOperationSpec] = Field(min_length=1, max_length=64)

    @field_validator("part_id")
    @classmethod
    def _check_part_id(cls, value: str) -> str:
        if _PART_ID_RE.fullmatch(value) is None:
            raise ValueError(f"invalid part_id: {value!r}")
        return value

    @field_validator("color_rgb")
    @classmethod
    def _check_color(cls, value: tuple[float, float, float]) -> tuple[float, float, float]:
        for channel in value:
            if not math.isfinite(channel) or not 0.0 <= channel <= 1.0:
                raise ValueError("color_rgb channels must be finite floats in [0.0, 1.0]")
        return value


def _emit_primitive_expr(op: CsgOperationSpec, var_name: str) -> list[str]:
    lines: list[str] = []
    cx, cy, cz = op.center_mm
    rx, ry, rz = op.rotation_deg

    if op.kind == "box":
        lines.append(f"{var_name} = Box({op.length_mm!r}, {op.width_mm!r}, {op.height_mm!r})")
        if op.chamfer_mm is not None:
            lines.append(
                f"try:\n    {var_name} = chamfer({var_name}.edges(), {op.chamfer_mm!r})\n"
                "except Exception:\n    pass"
            )
        if op.fillet_mm is not None:
            lines.append(
                f"try:\n    {var_name} = fillet({var_name}.edges(), {op.fillet_mm!r})\n"
                "except Exception:\n    pass"
            )
    elif op.kind == "cylinder":
        rad = float(op.diameter_mm or 1.0) / 2.0
        if op.sides is not None and op.sides >= 3:
            h_half = float(op.height_mm or 1.0) / 2.0
            lines.append(
                f"_poly_{var_name} = RegularPolygon(radius={rad!r}, side_count={op.sides})"
            )
            lines.append(
                f"{var_name} = Pos(0, 0, -{h_half!r}) * "
                f"extrude(_poly_{var_name}, amount={op.height_mm!r})"
            )
        else:
            lines.append(f"{var_name} = Cylinder(radius={rad!r}, height={op.height_mm!r})")
    elif op.kind == "sphere":
        rad = float(op.diameter_mm or 1.0) / 2.0
        lines.append(f"{var_name} = Sphere(radius={rad!r})")
    elif op.kind == "cone":
        b_rad = float(op.diameter_mm or 1.0) / 2.0
        t_rad = max(0.01, float(op.top_diameter_mm or 0.01) / 2.0)
        lines.append(
            f"{var_name} = Cone("
            f"bottom_radius={b_rad!r}, top_radius={t_rad!r}, height={op.height_mm!r})"
        )
    elif op.kind == "hull_wedge":
        rb = op.rear_box_mm or (10.0, 10.0, 10.0)
        ro = op.rear_offset_mm or (0.0, 0.0, 0.0)
        fb = op.front_box_mm or (10.0, 10.0, 5.0)
        fo = op.front_offset_mm or (0.0, 0.0, 0.0)
        lines.extend(
            [
                f"_rear_{var_name} = Pos({ro[0]!r}, {ro[1]!r}, {ro[2]!r}) * "
                f"Box({rb[0]!r}, {rb[1]!r}, {rb[2]!r})",
                f"_front_{var_name} = Pos({fo[0]!r}, {fo[1]!r}, {fo[2]!r}) * "
                f"Box({fb[0]!r}, {fb[1]!r}, {fb[2]!r})",
                f"_mid_{var_name} = loft(["
                f"_rear_{var_name}.faces().sort_by(Axis.Y)[0], "
                f"_front_{var_name}.faces().sort_by(Axis.Y)[-1]])",
                f"{var_name} = _rear_{var_name} + _front_{var_name} + _mid_{var_name}",
            ]
        )
    elif op.kind == "linear_pattern":
        lines.append(f"_pat_items_{var_name} = []")
        if op.pattern_shape == "box":
            base_expr = f"Box({op.length_mm!r}, {op.width_mm!r}, {op.height_mm!r})"
        elif op.pattern_shape == "hex":
            rad = float(op.diameter_mm or 1.0) / 2.0
            h_half = float(op.height_mm or 1.0) / 2.0
            base_expr = (
                f"(Pos(0, 0, -{h_half!r}) * extrude("
                f"RegularPolygon(radius={rad!r}, side_count=6), amount={op.height_mm!r}))"
            )
        else:
            rad = float(op.diameter_mm or 1.0) / 2.0
            base_expr = f"Cylinder(radius={rad!r}, height={op.height_mm!r})"
        lines.append(f"_base_{var_name} = {base_expr}")
        for ix in range(op.count_x):
            for iy in range(op.count_y):
                for iz in range(op.count_z):
                    dx = round((ix - (op.count_x - 1) / 2.0) * op.spacing_x_mm, 6)
                    dy = round((iy - (op.count_y - 1) / 2.0) * op.spacing_y_mm, 6)
                    dz = round((iz - (op.count_z - 1) / 2.0) * op.spacing_z_mm, 6)
                    lines.append(
                        f"_pat_items_{var_name}.append("
                        f"Pos({dx!r}, {dy!r}, {dz!r}) * _base_{var_name})"
                    )
        lines.append(f"{var_name} = _pat_items_{var_name}[0]")
        lines.append(f"for _it in _pat_items_{var_name}[1:]:\n    {var_name} = {var_name} + _it")
    elif op.kind == "polar_pattern":
        lines.append(f"_pol_items_{var_name} = []")
        if op.pattern_shape == "box":
            base_expr = f"Box({op.length_mm!r}, {op.width_mm!r}, {op.height_mm!r})"
        else:
            rad = float(op.diameter_mm or 1.0) / 2.0
            base_expr = f"Cylinder(radius={rad!r}, height={op.height_mm!r})"
        lines.append(f"_base_{var_name} = {base_expr}")
        for i in range(op.count):
            ang = op.start_angle_deg + (op.full_angle_deg * i / max(1, op.count))
            rad_a = math.radians(ang)
            px = round(op.radius_mm * math.cos(rad_a), 6)
            py = round(op.radius_mm * math.sin(rad_a), 6)
            lines.append(
                f"_pol_items_{var_name}.append("
                f"Pos({px!r}, {py!r}, 0.0) * Rot(Z={ang!r}) * _base_{var_name})"
            )
        lines.append(f"{var_name} = _pol_items_{var_name}[0]")
        lines.append(f"for _it in _pol_items_{var_name}[1:]:\n    {var_name} = {var_name} + _it")

    if any(abs(v) > 1e-9 for v in (rx, ry, rz)):
        lines.append(f"{var_name} = Rot({rx!r}, {ry!r}, {rz!r}) * {var_name}")
    if any(abs(v) > 1e-9 for v in (cx, cy, cz)):
        lines.append(f"{var_name} = Pos({cx!r}, {cy!r}, {cz!r}) * {var_name}")
    return lines


def compile_declarative_csg_to_build123d(
    parts: list[CsgPartSpec],
    *,
    assembly_target: str = "custom_assembly",
) -> str:
    """Compile validated CsgPartSpec list into deterministic build123d Python source."""
    lines: list[str] = ["from build123d import *", ""]
    part_names: list[str] = []

    for p_idx, part in enumerate(parts):
        pname = part.part_id
        part_names.append(pname)
        for op_idx, op in enumerate(part.operations):
            op_var = f"_op_{p_idx}_{op_idx}"
            lines.extend(_emit_primitive_expr(op, op_var))
            if op_idx == 0:
                lines.append(f"{pname} = {op_var}")
            elif op.mode == "add":
                lines.append(f"{pname} = {pname} + {op_var}")
            elif op.mode == "subtract":
                lines.append(f"{pname} = {pname} - {op_var}")
            elif op.mode == "intersect":
                lines.append(f"{pname} = {pname} & {op_var}")

        px, py, pz = part.placement_mm
        prx, pry, prz = part.rotation_deg
        if any(abs(v) > 1e-9 for v in (prx, pry, prz)):
            lines.append(f"{pname} = Rot({prx!r}, {pry!r}, {prz!r}) * {pname}")
        if any(abs(v) > 1e-9 for v in (px, py, pz)):
            lines.append(f"{pname} = Pos({px!r}, {py!r}, {pz!r}) * {pname}")
        lines.append(f"show({pname}, name={pname!r})")
        lines.append("")

    if len(part_names) == 1 and part_names[0] == assembly_target:
        lines.append(f"_cadforge_parts = {{{assembly_target!r}: {assembly_target}}}")
    else:
        children_str = ", ".join(part_names)
        lines.append(f"{assembly_target} = Compound(children=[{children_str}])")
        lines.append(f"show({assembly_target}, name={assembly_target!r})")
        entries = ", ".join(f"{n!r}: {n}" for n in part_names)
        lines.append(f"_cadforge_parts = {{{entries}, {assembly_target!r}: {assembly_target}}}")

    lines.append("result = 'cadforge-declarative-csg-built'")
    return "\n".join(lines)
