"""Native FreeCAD state fingerprint, precondition check, and bounded diff.

Captures deterministic semantic state from real FreeCAD documents using
lifecycle-safe opaque identities. Fingerprints are SHA-256 over canonical
JSON of stable semantic inputs — never Python id(), repr(), timestamps,
or unstable topology indices.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

STATE_FINGERPRINT_VERSION = "cadforge.native-state-fp/0.1"

# Properties included in per-object fingerprint material.
# Only allowlisted inspected fields; no arbitrary reflection.
_FP_PROPERTY_KEYS = ("Length", "Width", "Height", "Radius", "Angle", "Value")


def _canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def capture_object_state(
    *,
    internal_name: str,
    type_id: str,
    opaque_id: str,
    properties: dict[str, Any],
    parent_names: list[str],
    dependency_names: list[str],
) -> dict[str, Any]:
    """Capture one object's bounded semantic state from live FreeCAD data."""
    safe_props: dict[str, Any] = {}
    for key in _FP_PROPERTY_KEYS:
        if key in properties:
            val = properties[key]
            if isinstance(val, (int, float)) and math_is_finite(val):
                safe_props[key] = val
            elif isinstance(val, str):
                safe_props[key] = val[:200]
    return {
        "internal_name": internal_name,
        "type_id": type_id,
        "opaque_id": opaque_id,
        "properties": safe_props,
        "parents": sorted(parent_names),
        "dependencies": sorted(dependency_names),
    }


def math_is_finite(val: Any) -> bool:
    try:
        return val == val and val not in (float("inf"), float("-inf"))
    except TypeError:
        return False


def compute_document_fingerprint(
    *,
    document_name: str,
    objects_state: list[dict[str, Any]],
) -> str:
    """SHA-256 over sorted, canonicalized object states."""
    sorted_states = sorted(objects_state, key=lambda s: s["internal_name"])
    canonical = _canonical({"document": document_name, "objects": sorted_states})
    return _sha256(canonical)


def compute_object_fingerprint(obj_state: dict[str, Any]) -> str:
    """Per-object fingerprint from stable semantic inputs."""
    canonical = _canonical(obj_state)
    return _sha256(canonical)


def diff_document_states(
    old_objects: list[dict[str, Any]],
    new_objects: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministic bounded diff between two captured document states."""
    old_map = {o["internal_name"]: o for o in old_objects}
    new_map = {o["internal_name"]: o for o in new_objects}

    added = sorted(set(new_map) - set(old_map))
    removed = sorted(set(old_map) - set(new_map))

    prop_changed: list[dict[str, Any]] = []
    hierarchy_changed: list[dict[str, str]] = []
    dep_changed: list[dict[str, str]] = []

    for name in sorted(set(old_map) & set(new_map)):
        old_o, new_o = old_map[name], new_map[name]
        if old_o.get("properties") != new_o.get("properties"):
            prop_changed.append({"internal_name": name})
        if old_o.get("parents") != new_o.get("parents"):
            hierarchy_changed.append({"internal_name": name})
        if old_o.get("dependencies") != new_o.get("dependencies"):
            dep_changed.append({"internal_name": name})

    truncated = len(prop_changed) > 32 or len(added) > 32 or len(removed) > 32

    return {
        "object_added": added[:32],
        "object_removed": removed[:32],
        "property_changed": prop_changed[:32],
        "hierarchy_changed": hierarchy_changed[:16],
        "dependency_changed": dep_changed[:16],
        "truncated": truncated,
    }


class NativePreconditionResult:
    def __init__(self, status: str, detail: str = "") -> None:
        self.status = status
        self.detail = detail


def evaluate_precondition(
    baseline_fp: str,
    current_objects: list[dict[str, Any]],
    *,
    document_name: str = "",
) -> NativePreconditionResult:
    """Check whether the current document state matches the baseline fingerprint."""
    current_fp = compute_document_fingerprint(
        document_name=document_name, objects_state=current_objects
    )
    if current_fp != baseline_fp:
        return NativePreconditionResult(
            "STALE", f"fingerprint {current_fp[:16]}... != {baseline_fp[:16]}..."
        )
    return NativePreconditionResult("PASS")
