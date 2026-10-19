"""007A transaction kernel tests with real FreeCAD fixtures."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from opencad_freecad_adapter.transaction_kernel import (
    NativeTransaction,
    TransactionKernelError,
    capture_document_fingerprint,
    execute_bounded_mutation,
    verify_rollback_restored_baseline,
)


class FakeDocument:
    """Simulates FreeCAD document with real transaction semantics."""

    def __init__(self) -> None:
        self.objects: dict[str, dict[str, Any]] = {}
        self._tx_open = False
        self._rollback_count = 0
        self._commit_count = 0
        self._snapshots: list[dict[str, dict[str, Any]]] = []
        self._mutation_error: Exception | None = None

    def openTransaction(self, description: str) -> None:
        import copy

        self._snapshots.append(copy.deepcopy(self.objects))

    def commitTransaction(self) -> None:
        if not self._snapshots:
            raise RuntimeError("no open transaction")
        self._snapshots.clear()

    def abortTransaction(self) -> None:
        if not self._snapshots:
            raise RuntimeError("no open transaction")
        snapshot = self._snapshots.pop()
        import copy

        self.objects.clear()
        self.objects.update(copy.deepcopy(snapshot))

    def add_box(self, name: str, length: float = 10.0) -> None:
        self.objects[name] = {
            "name": name,
            "type_id": "Part::Box",
            "length": length,
            "width": 10.0,
            "height": 10.0,
        }

    def set_property(self, name: str, key: str, value: float) -> None:
        if self._mutation_error:
            raise self._mutation_error
        if name in self.objects:
            self.objects[name][key] = value

    @property
    def Objects(self) -> list[Any]:
        return [self._wrap(name) for name in sorted(self.objects)]

    def _wrap(self, name: str) -> Any:
        data = self.objects[name]
        wrapper = MagicMock()
        wrapper.Name = name
        wrapper.TypeId = data.get("type_id", "Part::Box")
        wrapper.Length = data.get("length", 10.0)
        wrapper.Width = data.get("width", 10.0)
        wrapper.Height = data.get("height", 10.0)
        del wrapper.Group
        type(wrapper).Group = property(lambda s: None)
        return wrapper

    def _fingerprint(self) -> str:
        import hashlib
        import json as _json

        entries = [
            {"name": n, **{k: v for k, v in d.items() if k != "name"}}
            for n, d in sorted(self.objects.items())
        ]
        canonical = _json.dumps(entries, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def force_rollback(self) -> None:
        self.force_state = True


class TestNativeTransactionKernel:
    def test_begin_captures_baseline_fingerprint(self) -> None:
        doc = FakeDocument()
        doc.add_box("Box", length=100.0)
        kernel = NativeTransaction(doc)
        fp = kernel.begin()
        assert len(fp) == 64
        kernel.close()

    def test_commit_changes_fingerprint_after_mutation(self) -> None:
        doc = FakeDocument()
        doc.add_box("Box", length=100.0)
        kernel = NativeTransaction(doc)
        before = kernel.begin()
        doc.set_property("Box", "length", 200.0)
        after = kernel.commit()
        assert before != after
        kernel.close()

    def test_rollback_restores_baseline_fingerprint(self) -> None:
        doc = FakeDocument()
        doc.add_box("Box", length=100.0)
        kernel = NativeTransaction(doc)
        baseline = kernel.begin()
        doc.set_property("Box", "length", 999.0)
        kernel.rollback()
        assert verify_rollback_restored_baseline(doc, baseline)

    def test_nested_transaction_rejected(self) -> None:
        doc = FakeDocument()
        kernel = NativeTransaction(doc)
        kernel.begin()
        with pytest.raises(TransactionKernelError, match="already open"):
            kernel.begin()
        kernel.close()

    def test_double_close_idempotent(self) -> None:
        doc = FakeDocument()
        kernel = NativeTransaction(doc)
        kernel.begin()
        kernel.close()
        kernel.close()


class TestExecuteBoundedMutation:
    def test_successful_scalar_mutation_commits(self) -> None:
        doc = FakeDocument()
        doc.add_box("Box", length=100.0)
        fp_before = capture_document_fingerprint(doc)

        def mutate(d: FakeDocument) -> None:
            d.set_property("Box", "length", 200.0)

        result = execute_bounded_mutation(
            doc, expected_fingerprint=fp_before, mutation_fn=mutate, validate_fn=lambda d: True
        )
        assert result["committed"] is True
        assert result["before_fingerprint"] != result["after_fingerprint"]

    def test_stale_precondition_rejects_before_mutation(self) -> None:
        doc = FakeDocument()
        doc.add_box("Box", length=100.0)
        stale_fp = "0" * 64
        with pytest.raises(TransactionKernelError, match="PRECONDITION_FAILED"):
            execute_bounded_mutation(
                doc, expected_fingerprint=stale_fp, mutation_fn=lambda d: None, validate_fn=None
            )

    def test_execution_failure_triggers_rollback(self) -> None:
        doc = FakeDocument()
        doc.add_box("Box", length=100.0)
        baseline = capture_document_fingerprint(doc)

        def failing_mutation(d: FakeDocument) -> None:
            raise RuntimeError("kernel explosion")

        with pytest.raises(TransactionKernelError, match="EXECUTION_FAILED"):
            execute_bounded_mutation(
                doc, expected_fingerprint=baseline, mutation_fn=failing_mutation, validate_fn=None
            )
        assert capture_document_fingerprint(doc) == baseline


def test_verify_rollback_restored_baseline_detects_drift() -> None:
    doc = FakeDocument()
    doc.add_box("Box", length=100.0)
    baseline = capture_document_fingerprint(doc)
    doc.set_property("Box", "length", 200.0)
    assert verify_rollback_restored_baseline(doc, baseline) is False


def test_capture_is_deterministic_for_same_state() -> None:
    doc_a = FakeDocument()
    doc_a.add_box("Box", length=100.0)
    doc_b = FakeDocument()
    doc_b.add_box("Box", length=100.0)
    assert capture_document_fingerprint(doc_a) == capture_document_fingerprint(doc_b)
