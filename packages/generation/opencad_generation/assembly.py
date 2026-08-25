"""Assembly building blocks: canonical transforms and instance emission.

v0.1 relationship allowlist (closed): fixed_offset, concentric_z,
radial_pattern. Relationships are DECLARED INTENT recorded by assembly
recipes; placements resolve to closed-form transforms; verification observes
the placed result. No solver.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MAX_ASSEMBLY_INSTANCES = 24
MAX_RELATIONSHIPS = 64


@dataclass(frozen=True)
class Transform:
    """Canonical transform: translation mm + Euler XYZ degrees."""

    x_mm: float = 0.0
    y_mm: float = 0.0
    z_mm: float = 0.0
    rot_x_deg: float = 0.0
    rot_y_deg: float = 0.0
    rot_z_deg: float = 0.0

    def model_dump(self) -> dict[str, float]:
        return {
            "x_mm": self.x_mm,
            "y_mm": self.y_mm,
            "z_mm": self.z_mm,
            "rot_x_deg": self.rot_x_deg,
            "rot_y_deg": self.rot_y_deg,
            "rot_z_deg": self.rot_z_deg,
        }


@dataclass(frozen=True)
class Instance:
    instance_id: str
    definition_key: str
    transform: Transform


def radial_pattern_instances(
    definition_key: str,
    prefix: str,
    count: int,
    radius_mm: float,
    *,
    z_mm: float = 0.0,
    phase_deg: float = 0.0,
) -> list[Instance]:
    """Deterministic angular pattern: 360/count step, documented initial phase."""
    if not 1 <= count <= MAX_ASSEMBLY_INSTANCES:
        raise ValueError(f"pattern count {count} outside bounded range")
    instances: list[Instance] = []
    for index in range(count):
        angle_deg = phase_deg + 360.0 * index / count
        rad = math.radians(angle_deg)
        instances.append(
            Instance(
                instance_id=f"{prefix}_{index + 1:02d}",
                definition_key=definition_key,
                transform=Transform(
                    x_mm=round(radius_mm * math.cos(rad), 9),
                    y_mm=round(radius_mm * math.sin(rad), 9),
                    z_mm=z_mm,
                    rot_z_deg=angle_deg,
                ),
            )
        )
    return instances


def embed_child_source(
    child_source_text: str,
    part_variable: str,
    function_name: str,
) -> list[str]:
    """Wrap a validated single-part recipe source as a definition function.

    show()/result/_cadforge_parts bookkeeping lines are stripped; the child's
    final part variable is returned. Definitions are modeled centered on
    their own local origin (pinned G-06 convention).
    """
    lines: list[str] = [f"def {function_name}():"]
    for raw in child_source_text.splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith(("show(", "result ", "result=", "_cadforge_parts")):
            continue
        lines.append("    " + raw)
    lines.append(f"    return {part_variable}")
    return lines


def emit_instance_lines(
    lines: list[str],
    instance_id: str,
    definition_function: str,
    transform: Transform,
) -> None:
    t = transform
    rotation = ""
    if t.rot_x_deg or t.rot_y_deg or t.rot_z_deg:
        rotation = f"Rot(X={t.rot_x_deg!r}, Y={t.rot_y_deg!r}, Z={t.rot_z_deg!r}) * "
    lines.append(
        f"{instance_id} = Pos({t.x_mm!r}, {t.y_mm!r}, {t.z_mm!r}) * {rotation}"
        f"{definition_function}()"
    )
    lines.append(f"show({instance_id}, name='{instance_id}')")
