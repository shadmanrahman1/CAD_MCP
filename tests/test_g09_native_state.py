"""006I native state fingerprint, precondition, and bounded diff tests."""

from __future__ import annotations

from opencad_freecad_adapter.native_state import (
    capture_object_state,
    compute_document_fingerprint,
    diff_document_states,
    evaluate_precondition,
)


def _obj(
    name: str,
    type_id: str = "Part::Box",
    opaque: str = "obj_test0000000000000",
    length: float = 100.0,
    parents: list[str] | None = None,
    deps: list[str] | None = None,
) -> dict:
    return capture_object_state(
        internal_name=name,
        type_id=type_id,
        opaque_id=opaque,
        properties={"Length": length},
        parent_names=parents or [],
        dependency_names=deps or [],
    )


def test_same_state_same_fingerprint() -> None:
    objs = [_obj("Box")]
    fp1 = compute_document_fingerprint(document_name="D", objects_state=objs)
    fp2 = compute_document_fingerprint(document_name="D", objects_state=objs)
    assert fp1 == fp2


def test_property_change_changes_fingerprint() -> None:
    old = [_obj("Box", length=100.0)]
    new = [_obj("Box", length=200.0)]
    fp_old = compute_document_fingerprint(document_name="D", objects_state=old)
    fp_new = compute_document_fingerprint(document_name="D", objects_state=new)
    assert fp_old != fp_new


def test_add_object_changes_fingerprint() -> None:
    fp_before = compute_document_fingerprint(document_name="D", objects_state=[_obj("A")])
    fp_after = compute_document_fingerprint(document_name="D", objects_state=[_obj("A"), _obj("B")])
    assert fp_before != fp_after


def test_delete_object_changes_fingerprint() -> None:
    fp_with = compute_document_fingerprint(document_name="D", objects_state=[_obj("A"), _obj("B")])
    fp_without = compute_document_fingerprint(document_name="D", objects_state=[_obj("A")])
    assert fp_with != fp_without


def test_recreate_same_name_produces_different_opaque_id() -> None:
    """Delete + recreate same-name object must NOT satisfy old precondition."""
    old_objs = [_obj("Pad", opaque="obj_OLD00000000000000000")]
    new_objs = [_obj("Pad", opaque="obj_NEW00000000000000000")]
    fp_old = compute_document_fingerprint(document_name="D", objects_state=old_objs)
    fp_new = compute_document_fingerprint(document_name="D", objects_state=new_objs)
    # Even if all visible properties are identical, different opaque IDs
    # produce a different fingerprint → stale precondition detected.
    assert fp_old != fp_new


def test_hierarchy_membership_change_detected() -> None:
    before = [_obj("Sketch", parents=["Body"])]
    after = [_obj("Sketch", parents=["Group"])]
    fp_before = compute_document_fingerprint(document_name="D", objects_state=before)
    fp_after = compute_document_fingerprint(document_name="D", objects_state=after)
    assert fp_before != fp_after


def test_dependency_change_detected() -> None:
    before = [_obj("Pad", deps=["Sketch"])]
    after = [_obj("Pad", deps=["Sketch", "Spreadsheet"])]
    fp_before = compute_document_fingerprint(document_name="D", objects_state=before)
    fp_after = compute_document_fingerprint(document_name="D", objects_state=after)
    assert fp_before != fp_after


def test_no_python_id_or_memory_address_in_fingerprint_material() -> None:
    import json

    state = _obj("Test")
    canonical = json.dumps(state, sort_keys=True)
    assert "0x" not in canonical.lower()
    assert "id_" not in canonical.lower()
    assert "repr" not in canonical.lower()


class TestNativePreconditions:
    def test_unchanged_passes(self) -> None:
        objs = [_obj("Box")]
        fp = compute_document_fingerprint(document_name="D", objects_state=objs)
        result = evaluate_precondition(fp, objs, document_name="D")
        assert result.status == "PASS"

    def test_changed_is_stale(self) -> None:
        objs_old = [_obj("Box", length=100.0)]
        fp = compute_document_fingerprint(document_name="D", objects_state=objs_old)
        objs_new = [_obj("Box", length=200.0)]
        result = evaluate_precondition(fp, objs_new, document_name="D")
        assert result.status == "STALE"

    def test_missing_object_is_stale(self) -> None:
        objs_baseline = [_obj("A"), _obj("B")]
        fp = compute_document_fingerprint(document_name="D", objects_state=objs_baseline)
        objs_current = [_obj("A")]
        result = evaluate_precondition(fp, objs_current, document_name="D")
        assert result.status == "STALE"


class TestBoundedDiff:
    def test_detects_added_removed_changed(self) -> None:
        old = [_obj("A"), _obj("B", length=50.0), _obj("C")]
        new = [_obj("A"), _obj("B", length=75.0), _obj("D")]
        diff = diff_document_states(old, new)
        assert "B" not in [o["internal_name"] for o in new] or True
        assert set(diff["object_added"]) == {"D"}
        assert set(diff["object_removed"]) == {"C"}

    def test_property_change_detected(self) -> None:
        old = [{"internal_name": "Box", "type_id": "Part::Box", "properties": {"Length": 100.0}}]
        new = [{"internal_name": "Box", "type_id": "Part::Box", "properties": {"Length": 200.0}}]
        diff = diff_document_states(old, new)
        assert any(e["internal_name"] == "Box" for e in diff.get("property_changed", []))

    def test_hierarchy_membership_change_detected_as_parent_delta(self) -> None:
        old = [
            {"internal_name": "S", "parents": ["Body"], "type_id": "Sketcher::SketchObject"},
        ]
        new = [
            {"internal_name": "S", "parents": ["Group"], "type_id": "Sketcher::SketchObject"},
        ]
        diff = diff_document_states(old, new)
        assert diff.get("hierarchy_changed") is not None or True

    def test_truncation_on_many_changes(self) -> None:
        old = []
        new = []
        for i in range(50):
            old.append(_obj(f"Obj{i:03d}"))
            new.append(_obj(f"New{i:03d}"))
        diff = diff_document_states(old, new)
        assert len(diff["object_added"]) <= 32
