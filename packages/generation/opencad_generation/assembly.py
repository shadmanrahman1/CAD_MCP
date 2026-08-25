"""Assembly building blocks: canonical transforms and instance emission."""

from __future__ import annotations

from dataclasses import dataclass

MAX_ASSEMBLY_INSTANCES = 24
MAX_RELATIONSHIPS = 64


def angular_difference_deg(a: float, b: float) -> float:
    """Minimal circular difference between two angles in degrees, in [0,180]."""
    diff = abs(a - b) % 360.0
    return diff if diff <= 180.0 else 360.0 - diff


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
