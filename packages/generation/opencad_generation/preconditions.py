"""State fingerprint and precondition checking for CADForge designs.

Captures a deterministic semantic fingerprint of generated geometry state
and later verifies that the state has not changed before allowing mutations.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

FINGERPRINT_VERSION = "cadforge.state-fingerprint/0.1"


@dataclass(frozen=True)
class StateSnapshot:
    """Immutable capture of a bounded semantic design state."""

    design_id: str
    fingerprint: str
    parameters: dict[str, float]
    object_count: int


def compute_fingerprint(
    *,
    design_id: str,
    parameters: dict[str, float],
    object_count: int,
) -> str:
    import json

    canonical = json.dumps(
        {
            "design_id": design_id,
            "parameters": dict(sorted(parameters.items())),
            "object_count": object_count,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def capture_snapshot(
    *,
    design_id: str,
    parameters: dict[str, float],
    object_count: int,
) -> StateSnapshot:
    return StateSnapshot(
        design_id=design_id,
        fingerprint=compute_fingerprint(
            design_id=design_id, parameters=parameters, object_count=object_count
        ),
        parameters=dict(sorted(parameters.items())),
        object_count=object_count,
    )


def verify_precondition(
    snapshot: StateSnapshot,
    *,
    current_parameters: dict[str, float],
    current_object_count: int,
) -> bool:
    current_fp = compute_fingerprint(
        design_id=snapshot.design_id,
        parameters=current_parameters,
        object_count=current_object_count,
    )
    return current_fp == snapshot.fingerprint
