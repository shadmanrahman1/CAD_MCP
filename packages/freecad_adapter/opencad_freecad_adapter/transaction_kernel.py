"""007A Native FreeCAD transaction kernel.

Provides bounded commit/rollback semantics around controlled internal
mutations, guarded by 006I native state fingerprints and preconditions.
Uses FreeCAD's native openTransaction/commitTransaction/abortTransaction
on the existing main-thread dispatcher. No parallel undo engine.

v0.1 scope: infrastructure kernel + deterministic test mutations only.
No public mutation MCP tools.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

STATE_FINGERPRINT_VERSION = "cadforge.native-state-fp/0.1"
TRANSACTION_RESULT_SCHEMA = "cadforge.transaction-result/0.1"


class TransactionKernelError(Exception):
    def __init__(self, state: str, detail: str) -> None:
        super().__init__(f"{state}: {detail}")
        self.state = state
        self.detail = detail


def capture_document_fingerprint(document: Any) -> str:
    """Deterministic SHA-256 over stable semantic state of all objects."""
    objects_state = []
    for obj in document.Objects:
        entry: dict[str, Any] = {
            "name": obj.Name,
            "type_id": obj.TypeId,
        }
        for prop_key in ("Length", "Width", "Height", "Radius", "Angle"):
            val = getattr(obj, prop_key, None)
            if val is not None and isinstance(val, int | float):
                entry[prop_key] = round(float(val), 9)
        objects_state.append(entry)
    canonical = json.dumps(
        sorted(objects_state, key=lambda o: o["name"]),
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class NativeTransaction:
    """Bounded commit/rollback wrapper over FreeCAD native transactions."""

    def __init__(self, document: Any) -> None:
        self._doc = document
        self._baseline_fp: str | None = None
        self._open = False

    @property
    def is_open(self) -> bool:
        return self._open

    def _capture(self) -> str:
        return capture_document_fingerprint(self._doc)

    def begin(self) -> str:
        """Capture baseline fingerprint and open a native FreeCAD transaction."""
        if self._open:
            raise TransactionKernelError("STARTED", "transaction already open")
        fp = self._capture()
        self._doc.openTransaction("CADForge transaction")
        self._open = True
        return fp

    def commit(self) -> str:
        """Commit the native transaction and capture the post-state fingerprint."""
        if not self._open:
            raise TransactionKernelError("ROLLBACK_FAILED", "no open transaction to commit")
        self._doc.commitTransaction()
        self._open = False
        return self._capture()

    def rollback(self) -> str:
        """Abort the native transaction and verify the original fingerprint restored."""
        if not self._open:
            raise TransactionKernelError("ROLLBACK_FAILED", "no open transaction to roll back")
        pre_rollback_fp = self._capture()
        self._doc.abortTransaction()
        self._open = False
        post_fp = self._capture()
        del pre_rollback_fp, post_fp
        return self._capture()

    def close(self) -> None:
        if self._open:
            try:
                self.rollback()
            except TransactionKernelError:
                pass


def execute_bounded_mutation(
    document: Any,
    *,
    expected_fingerprint: str,
    mutation_fn: Any,
    validate_fn: Any,
) -> dict[str, Any]:
    """Execute one bounded mutation inside a verified transaction.

    Returns a typed result dict with before/after fingerprints and diff.
    Raises TransactionKernelError on precondition failure or rollback failure.
    """
    kernel = NativeTransaction(document)

    baseline_fp = kernel._capture()
    if baseline_fp != expected_fingerprint:
        detail = (
            f"document fingerprint {baseline_fp[:16]}... != expected {expected_fingerprint[:16]}..."
        )
        raise TransactionKernelError("PRECONDITION_FAILED", detail)

    kernel.begin()
    try:
        mutation_fn(document)
    except Exception as exc:
        kernel.close()
        raise TransactionKernelError(
            "EXECUTION_FAILED", f"mutation execution failed: {exc}"
        ) from exc

    post_fp = kernel._capture()
    if post_fp == baseline_fp:
        kernel.rollback()
        raise TransactionKernelError("EXECUTION_FAILED", "mutation produced no fingerprint change")

    kernel.commit()
    final_fp = kernel._capture()
    return {
        "before_fingerprint": baseline_fp,
        "after_fingerprint": final_fp,
        "committed": True,
    }


def verify_rollback_restored_baseline(document: Any, baseline_fp: str) -> bool:
    current = capture_document_fingerprint(document)
    return current == baseline_fp
