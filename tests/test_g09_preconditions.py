"""006I state fingerprint, precondition, and bounded diff tests."""

from __future__ import annotations

from opencad_generation.preconditions import (
    capture_snapshot,
    verify_precondition,
)
from opencad_protocol.preconditions import compute_state_fingerprint


def test_same_state_produces_same_fingerprint() -> None:
    fp1 = compute_state_fingerprint(
        document_name="Test",
        document_ref="doc_1",
        objects=[{"internal_name": "Box", "type_id": "Part::Box"}],
    )
    fp2 = compute_state_fingerprint(
        document_name="Test",
        document_ref="doc_1",
        objects=[{"internal_name": "Box", "type_id": "Part::Box"}],
    )
    assert fp1.fingerprint == fp2.fingerprint


def test_changed_state_produces_different_fingerprint() -> None:
    fp1 = compute_state_fingerprint(
        document_name="T",
        document_ref="d",
        objects=[{"internal_name": "A", "type_id": "Part::Box"}],
    )
    fp2 = compute_state_fingerprint(
        document_name="T",
        document_ref="d",
        objects=[{"internal_name": "B", "type_id": "Part::Box"}],
    )
    assert fp1.fingerprint != fp2.fingerprint


def test_capture_snapshot_is_deterministic() -> None:
    s1 = capture_snapshot(design_id="d", parameters={"length": 100.0}, object_count=3)
    s2 = capture_snapshot(design_id="d", parameters={"length": 100.0}, object_count=3)
    assert s1 == s2
    assert s1.fingerprint != ""


def test_precondition_passes_when_unchanged() -> None:
    snap = capture_snapshot(design_id="d", parameters={"length": 100.0}, object_count=2)
    assert verify_precondition(snap, current_parameters={"length": 100.0}, current_object_count=2)


def test_precondition_fails_when_parameters_change() -> None:
    snap = capture_snapshot(design_id="d", parameters={"length": 100.0}, object_count=2)
    assert not verify_precondition(
        snap, current_parameters={"length": 200.0}, current_object_count=2
    )


def test_precondition_fails_when_object_count_changes() -> None:
    snap = capture_snapshot(design_id="d", parameters={"length": 100.0}, object_count=2)
    assert not verify_precondition(
        snap, current_parameters={"length": 100.0}, current_object_count=5
    )


def test_design_id_change_invalidates_fingerprint() -> None:
    snap = capture_snapshot(design_id="old", parameters={}, object_count=0)
    new_snap = capture_snapshot(design_id="new", parameters={}, object_count=0)
    assert snap.fingerprint != new_snap.fingerprint
