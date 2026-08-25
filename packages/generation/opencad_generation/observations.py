"""Typed observations of generated geometry, guarded finite and normalized."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


def _clean(value: Any) -> float:
    if isinstance(value, bool) or type(value) not in (int, float):
        raise ValueError("observation value must be numeric")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("observation value must be finite")
    return 0.0 if number == 0.0 else number


@dataclass(frozen=True)
class BoundingBoxObservation:
    target: str
    length_mm: float
    width_mm: float
    height_mm: float
    center_x_mm: float = 0.0
    center_y_mm: float = 0.0
    center_z_mm: float = 0.0

    @classmethod
    def from_payload(cls, target: str, payload: Any) -> BoundingBoxObservation:
        size = payload["size"]
        if "center" not in payload:
            raise ValueError("observation payload missing world bbox center")
        center = payload["center"]
        return cls(
            target=target,
            length_mm=_clean(size[0]),
            width_mm=_clean(size[1]),
            height_mm=_clean(size[2]),
            center_x_mm=_clean(center[0]),
            center_y_mm=_clean(center[1]),
            center_z_mm=_clean(center[2]),
        )


@dataclass(frozen=True)
class VolumeObservation:
    target: str
    volume_mm3: float

    @classmethod
    def from_payload(cls, target: str, payload: Any) -> VolumeObservation:
        return cls(target=target, volume_mm3=_clean(payload["volume"]))


@dataclass(frozen=True)
class HoleObservation:
    part: str
    diameter_mm: float
    center_x_mm: float = 0.0
    center_y_mm: float = 0.0
    center_z_mm: float = 0.0

    @classmethod
    def from_payload(cls, payload: Any) -> HoleObservation:
        center = payload["center"]
        return cls(
            part=str(payload["part"]),
            diameter_mm=_clean(payload["diameter"]),
            center_x_mm=_clean(center[0]),
            center_y_mm=_clean(center[1]),
            center_z_mm=_clean(center[2]),
        )


@dataclass(frozen=True)
class CylinderCensusEntry:
    radius_mm: float
    face_count: int

    @classmethod
    def from_payload(cls, payload: Any) -> CylinderCensusEntry:
        return cls(radius_mm=_clean(payload["radius_mm"]), face_count=int(payload["face_count"]))


@dataclass(frozen=True)
class GeometryObservations:
    """One immutable observation pass over one generated artifact set."""

    bounding_boxes: dict[str, BoundingBoxObservation]
    volumes: dict[str, VolumeObservation]
    holes: tuple[HoleObservation, ...]
    part_names: tuple[str, ...]
    backend_valid: bool
    validity_note: str
    holes_error: bool = False
    cylinders: dict[str, tuple[CylinderCensusEntry, ...]] = field(default_factory=dict)
