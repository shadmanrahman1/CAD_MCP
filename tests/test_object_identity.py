from __future__ import annotations

from typing import Any

import pytest
from OpenCADBridge import identity_session as identity_module
from OpenCADBridge.document_lifecycle import (
    DocumentLifecycleTracker,
    ObjectLifecycleHandle,
)
from OpenCADBridge.identity_session import IdentitySession, IdentitySessionError


class _ByteSource:
    def __init__(self, start: int = 1) -> None:
        self.value = start

    def __call__(self, size: int) -> bytes:
        value = self.value
        self.value += 1
        return value.to_bytes(size, "big")


class _Document:
    def __init__(self, name: str = "Unnamed") -> None:
        self.Name = name
        self.Objects: list[_Object] = []

    def getObject(self, name: str) -> _Object | None:
        return next((item for item in self.Objects if item.Name == name), None)


class _Object:
    def __init__(self, document: _Document, name: str, label: str | None = None) -> None:
        self.Document = document
        self.Name = name
        self.Label = label or name
        document.Objects.append(self)


def _runtime() -> tuple[DocumentLifecycleTracker, IdentitySession]:
    tracker = DocumentLifecycleTracker()
    tracker.activate(object_backed=True)
    return tracker, IdentitySession(
        lifecycle_tracker=tracker,
        random_bytes=_ByteSource(),
    )


def _prepare(
    tracker: DocumentLifecycleTracker,
    session: IdentitySession,
    document: _Document,
    objects: tuple[_Object, ...],
):
    document_handle = session.probe_live_document(document)
    handles = tuple(tracker.probe_object(document, document_handle, item) for item in objects)
    return session.prepare_object_snapshot(
        document,
        document_handle,
        tuple((item, handle, item.Name) for item, handle in zip(objects, handles, strict=True)),
        (document,),
    )


def _commit(batch: Any, count: int):
    change = batch.select_prefix(count)
    assert change.coordinator.replace_if_current(
        change.base_state,
        change.next_state,
    )
    change.release_after_commit()
    return change


def test_same_live_object_and_label_rename_preserve_id_with_fresh_snapshot() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box", "First")

    first = _prepare(tracker, session, document, (item,))
    first_object_id = first.objects[0].object_id
    first_snapshot_id = first.snapshot_id
    _commit(first, 1)

    item.Label = "Renamed"
    second = _prepare(tracker, session, document, (item,))
    assert second.objects[0].object_id == first_object_id
    assert second.snapshot_id != first_snapshot_id
    _commit(second, 1)
    assert session.object_entry_count == 1


def test_resolver_returns_only_the_current_live_proxy_without_state_change() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box", "First")
    batch = _prepare(tracker, session, document, (item,))
    object_id = batch.objects[0].object_id
    _commit(batch, 1)
    before = tracker.coordinator.state

    resolved = session.resolve_object_id(object_id, document)

    assert resolved.object_id == object_id
    assert resolved.object_proxy is item
    assert resolved.document is document
    assert resolved.internal_name == "Box"
    assert resolved.base_state is before
    assert tracker.coordinator.state is before


def test_resolver_allows_label_change_but_rejects_name_change_and_foreign_document() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box", "First")
    batch = _prepare(tracker, session, document, (item,))
    object_id = batch.objects[0].object_id
    _commit(batch, 1)

    item.Label = "Renamed"
    assert session.resolve_object_id(object_id, document).object_proxy is item

    with pytest.raises(IdentitySessionError, match="stale_object_id"):
        session.resolve_object_id(object_id, _Document("Foreign"))

    item.Name = "Changed"
    with pytest.raises(IdentitySessionError, match="stale_object_id"):
        session.resolve_object_id(object_id, document)


def test_resolver_never_falls_back_to_reused_name_or_unknown_id() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box")
    batch = _prepare(tracker, session, document, (item,))
    old_id = batch.objects[0].object_id
    _commit(batch, 1)
    document.Objects.remove(item)
    replacement = _Object(document, "Box")

    with pytest.raises(IdentitySessionError, match="stale_object_id"):
        session.resolve_object_id(old_id, document)
    assert replacement is not item

    unknown = identity_module.ObjectSessionId.model_validate("obj_ZZZZZZZZZZZZZZZZZZZZZZ")
    with pytest.raises(IdentitySessionError, match="stale_object_id"):
        session.resolve_object_id(unknown, document)


def test_internal_name_change_and_delete_recreate_receive_new_object_ids() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Feature")

    first = _prepare(tracker, session, document, (item,))
    first_id = first.objects[0].object_id
    _commit(first, 1)

    item.Name = "RenamedInternally"
    tracker.mark_object_changed(
        item,
        "Name",
        current_membership_proven=True,
    )
    renamed = _prepare(tracker, session, document, (item,))
    renamed_id = renamed.objects[0].object_id
    assert renamed_id != first_id
    _commit(renamed, 1)

    assert tracker.mark_object_deleted(item)
    replacement = _Object(document, "RenamedInternally")
    tracker.mark_object_changed(
        replacement,
        "Label",
        current_membership_proven=True,
    )
    assert tracker.register_created_object(
        replacement,
        document,
        current_membership_proven=True,
    )
    recreated = _prepare(tracker, session, document, (replacement,))
    assert recreated.objects[0].object_id != renamed_id


def test_prepare_rejects_forged_provisional_handle_for_tombstoned_proxy() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Deleted")
    tracker.register_object_live(item, document)
    assert tracker.mark_object_deleted(item)
    document_handle = session.probe_live_document(document)
    state = tracker.coordinator.state
    tombstone = state.object_tombstones[0]
    provisional = ObjectLifecycleHandle(
        object_ref=tombstone.object_ref,
        document_ref=document_handle.document_ref,
        epoch=object(),
        document_epoch=document_handle.epoch,
        base_state=state,
        provisional=True,
    )

    with pytest.raises(IdentitySessionError, match="object_lifecycle_unavailable"):
        session.prepare_object_snapshot(
            document,
            document_handle,
            ((item, provisional, item.Name),),
            (document,),
        )

    assert not tracker.is_object_available


def test_unselected_new_object_ids_are_not_committed() -> None:
    tracker, session = _runtime()
    document = _Document()
    objects = (_Object(document, "One"), _Object(document, "Two"))
    before = session.issued_id_count

    batch = _prepare(tracker, session, document, objects)
    selected = _commit(batch, 1)

    assert session.issued_id_count == before + 3
    assert session.object_entry_count == 1
    assert str(batch.objects[1].object_id) not in selected.next_state.issued_ids


def test_omitted_name_mismatch_retires_old_mapping_before_name_round_trip() -> None:
    tracker, session = _runtime()
    document = _Document()
    first = _Object(document, "First")
    omitted = _Object(document, "Original")
    initial = _prepare(tracker, session, document, (first, omitted))
    original_id = initial.objects[1].object_id
    _commit(initial, 2)

    omitted.Name = "Changed"
    shortened = _prepare(tracker, session, document, (first, omitted))
    assert shortened.objects[1].object_id != original_id
    _commit(shortened, 1)

    omitted.Name = "Original"
    round_trip = _prepare(tracker, session, document, (first, omitted))

    assert round_trip.objects[1].object_id != original_id
    assert session.object_entry_count == 1


def test_prepared_batch_conflict_is_all_or_none_and_releases_candidates() -> None:
    tracker, session = _runtime()
    document = _Document()
    item = _Object(document, "Box")
    batch = _prepare(tracker, session, document, (item,))
    change = batch.select_prefix(1)
    before = session.issued_id_count

    tracker.fail_object_closed()

    assert not change.coordinator.replace_if_current(
        change.base_state,
        change.next_state,
    )
    change.discard()
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_object_lifecycle_unavailable_fails_before_candidate_generation() -> None:
    tracker = DocumentLifecycleTracker()
    tracker.activate()
    source = _ByteSource()
    session = IdentitySession(lifecycle_tracker=tracker, random_bytes=source)
    document = _Document()
    item = _Object(document, "Box")
    document_handle = session.probe_live_document(document)
    before = source.value

    with pytest.raises(IdentitySessionError) as exc_info:
        session.prepare_object_snapshot(
            document,
            document_handle,
            (),
            (document,),
        )

    assert exc_info.value.message_code == "object_lifecycle_unavailable"
    assert source.value == before
    assert item.Name == "Box"


def test_provisional_promotion_enforces_combined_lifecycle_record_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(identity_module, "MAX_DOCUMENT_OBJECT_COUNT", 1)
    tracker, session = _runtime()
    document = _Document()
    first = _Object(document, "First")
    second = _Object(document, "Second")
    initial = _prepare(tracker, session, document, (first,))
    _commit(initial, 1)
    overflowing = _prepare(tracker, session, document, (first, second))

    with pytest.raises(IdentitySessionError) as exc_info:
        overflowing.select_prefix(2)

    assert exc_info.value.message_code == "object_lifecycle_unavailable"
    assert tracker.is_available
    assert not tracker.is_object_available
