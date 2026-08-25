"""Centralized verification tolerance policy.

Two reviewed profiles exist; no other tolerance literals are permitted in
verification code. Boundary semantics for absolute tolerances: an assertion
passes when |actual - expected| <= value_mm (inclusive) and fails strictly
above it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from opencad_protocol.validation import ProtocolValidationError


@dataclass(frozen=True)
class AbsoluteTolerance:
    """Absolute tolerance expressed in canonical millimetres."""

    value_mm: float

    def __post_init__(self) -> None:
        if type(self.value_mm) is not float or not math.isfinite(self.value_mm):
            raise ProtocolValidationError("tolerance must be a finite float")
        if self.value_mm < 0.0:
            raise ProtocolValidationError("tolerance must not be negative")

    def satisfies(self, actual: float, expected: float) -> bool:
        return abs(_normalize(actual) - _normalize(expected)) <= self.value_mm

    def deviation(self, actual: float, expected: float) -> float:
        return abs(_normalize(actual) - _normalize(expected))

    def model_dump(self) -> dict[str, object]:
        return {"mode": "absolute", "value": self.value_mm, "unit": "mm"}


@dataclass(frozen=True)
class DiscreteExact:
    """Exact equality semantics for counts and validity."""

    def satisfies(self, actual: object, expected: object) -> bool:  # noqa: ANN401
        return actual == expected

    def deviation(self, actual: object, expected: object) -> float:  # noqa: ANN401
        return 0.0 if actual == expected else 1.0

    def model_dump(self) -> dict[str, object]:
        return {"mode": "exact"}


KERNEL_CONSTRUCTED_DIMENSION = AbsoluteTolerance(1e-6)
DISCRETE_EXACT = DiscreteExact()
ANGULAR_TOLERANCE_DEG = 0.01
VOLUME_RELATIVE_TOLERANCE = 1e-6
VOLUME_ABSOLUTE_FLOOR_MM3 = 1e-4


def angular_difference_deg(a: float, b: float) -> float:
    """Minimal circular difference between two angles in degrees, in [0,180]."""
    diff = abs(a - b) % 360.0
    return diff if diff <= 180.0 else 360.0 - diff


def _normalize(value: float) -> float:
    return 0.0 if value == 0.0 else value
