"""State fingerprint, precondition, and bounded diff schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

STATE_FINGERPRINT_SCHEMA_VERSION = "cadforge.state-fingerprint/0.1"
PRECONDITION_CHECK_SCHEMA_VERSION = "cadforge.precondition-check/0.1"
BOUNDED_DIFF_SCHEMA_VERSION = "cadforge.bounded-diff/0.1"

PreconditionStatus = Literal[
    "pass",
    "stale",
    "missing_object",
    "document_changed",
    "not_evaluable",
]

DiffCategory = Literal[
    "object_added",
    "object_removed",
    "property_changed",
    "hierarchy_changed",
    "dependency_changed",
]

MAX_DIFF_ENTRIES = 100
MAX_CHANGED_FIELDS = 32


class StateFingerprint(BaseModel):
    """Deterministic SHA-256 fingerprint of a bounded semantic state."""

    model_config = ConfigDict(extra="forbid")
    schema_version: str = STATE_FINGERPRINT_SCHEMA_VERSION
    document_ref: str = ""
    fingerprint: str = Field(min_length=64, max_length=64)
    object_count: int = 0
    captured_at_epoch_s: float = 0.0


class PreconditionEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(min_length=1)
    target: str = ""
    expected_fingerprint: str = ""
    status: PreconditionStatus = "pass"
    detail: str = ""


class PreconditionCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = PRECONDITION_CHECK_SCHEMA_VERSION
    overall: PreconditionStatus = "pass"
    entries: list[PreconditionEntry] = Field(default_factory=list)


class BoundedDiff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = BOUNDED_DIFF_SCHEMA_VERSION
    categories: list[DiffCategory] = Field(default_factory=list)
    entries: list[dict[str, Any]] = Field(default_factory=list)
    truncated: bool = False

    def add(self, category: DiffCategory, **kwargs: Any) -> None:
        if len(self.entries) >= MAX_DIFF_ENTRIES:
            self.truncated = True
            return
        entry: dict[str, Any] = {"category": category}
        entry.update(kwargs)
        self.entries.append(entry)


def compute_state_fingerprint(
    *,
    document_name: str,
    document_ref: str,
    objects: list[dict[str, Any]],
) -> StateFingerprint:
    """Compute a deterministic SHA-256 over canonical semantic state.

    `objects` must be a list of dicts with stable semantic keys only:
    internal_name, type_id, selected typed property values.
    No Python id(), memory addresses, timestamps, or repr().
    """
    import hashlib

    canonical = json.dumps(
        {
            "document": document_name,
            "objects": sorted(objects, key=lambda o: o.get("internal_name", "")),
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    fp = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return StateFingerprint(
        document_ref=document_ref,
        fingerprint=fp,
        object_count=len(objects),
    )


import json  # noqa: E402


def check_preconditions(
    baseline_fp: str,
    current_fp: str,
    *,
    document_unchanged: bool = True,
    missing_objects: list[str] | None = None,
) -> PreconditionCheckResult:
    if not document_unchanged:
        return PreconditionCheckResult(
            overall="document_changed",
            entries=[
                PreconditionEntry(
                    kind="document",
                    status="stale" if not document_unchanged else "pass",
                )
            ],
        )
    if baseline_fp != current_fp:
        return PreconditionCheckResult(overall="stale")
    return PreconditionCheckResult(overall="pass")


def bounded_diff(
    old_objects: list[dict[str, Any]], new_objects: list[dict[str, Any]]
) -> dict[str, Any]:
    old_by_name = {o["internal_name"]: o for o in old_objects}
    new_by_name = {o["internal_name"]: o for o in new_objects}

    added = sorted(set(new_by_name) - set(old_by_name))
    removed = sorted(set(old_by_name) - set(new_by_name))
    changed = sorted(
        n for n in set(old_by_name) & set(new_by_name) if old_by_name[n] != new_by_name[n]
    )

    diff: dict[str, Any] = {
        "schema_version": BOUNDED_DIFF_SCHEMA_VERSION,
        "added": added[:MAX_DIFF_ENTRIES],
        "removed": removed[:MAX_DIFF_ENTRIES],
        "changed": [
            {
                "name": n,
                "old": {k: v for k, v in old_by_name[n].items() if k in ("type_id",)},
                "new": {k: v for k, v in new_by_name[n].items() if k in ("type_id",)},
            }
            for n in changed[:MAX_CHANGED_FIELDS]
        ],
        "truncated": len(added) > MAX_DIFF_ENTRIES or len(removed) > MAX_DIFF_ENTRIES,
    }
    return diff


def canonical_json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
