from __future__ import annotations

import threading
from typing import Any

import pytest
from OpenCADBridge.document_lifecycle import (
    DocumentLifecycleError,
    DocumentLifecycleTracker,
    FreeCADLifecycleObserverBinding,
)


class _FreeCAD:
    def __init__(self) -> None:
        self.observers: list[Any] = []
        self.documents: dict[str, _Document] = {}

    def addDocumentObserver(self, observer: Any) -> None:  # noqa: N802
        self.observers.append(observer)

    def removeDocumentObserver(self, observer: Any) -> None:  # noqa: N802
        self.observers.remove(observer)

    def listDocuments(self) -> dict[str, _Document]:  # noqa: N802
        return dict(self.documents)


class _Document:
    def __init__(self, name: str = "Document") -> None:
        self.Name = name
        self.objects: dict[str, _Object] = {}

    def getObject(self, name: str) -> _Object | None:  # noqa: N802
        return self.objects.get(name)


class _Object:
    def __init__(self, document: _Document, name: str = "Object") -> None:
        self.Document = document
        self.Name = name
        document.objects[name] = self


def _open(freecad: _FreeCAD, document: _Document) -> None:
    freecad.documents[document.Name] = document


def test_combined_observer_tracks_create_change_delete_and_document_cascade() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    first = _Object(document)
    second = _Object(document, "Second")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(first)
    observer.slotCreatedObject(second)
    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 2

    revision_before_change = tracker.coordinator.state.revision
    observer.slotChangedObject(first, "Label")
    assert tracker.is_object_available
    assert tracker.coordinator.state.revision == revision_before_change + 1
    observer.slotDeletedObject(first)
    assert tracker.object_record_count == 1
    assert tracker.tombstone_count == 1

    observer.slotDeletedDocument(document)
    assert tracker.record_count == 1
    assert tracker.object_record_count == 0
    binding.detach()
    assert freecad.observers == []


def test_real_freecad_change_before_create_order_registers_once_and_stays_available() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    revision_before_change = tracker.coordinator.state.revision

    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 1
    assert len(tracker.coordinator.state.pending_object_create_epochs) == 1
    assert tracker.coordinator.state.revision == revision_before_change + 3

    revision_before_create = tracker.coordinator.state.revision
    observer.slotCreatedObject(item)

    assert tracker.is_object_available
    assert tracker.object_record_count == 1
    assert tracker.coordinator.state.pending_object_create_epochs == ()
    assert tracker.coordinator.state.revision == revision_before_create + 1
    binding.detach()


def test_duplicate_create_after_confirmation_fails_object_capability() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotChangedObject(item, "Label")
    observer.slotCreatedObject(item)
    assert tracker.is_object_available

    observer.slotCreatedObject(item)

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_delete_then_terminal_change_keeps_tombstone_without_reviving_object() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    document.objects.pop(item.Name)
    revision_after_delete = tracker.coordinator.state.revision
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    assert tracker.coordinator.state.revision == revision_after_delete
    tombstone = tracker.coordinator.state.object_tombstones[0]
    assert tombstone.object_ref() is item
    assert tombstone.pending_recreate
    binding.detach()


def test_delete_then_terminal_change_does_not_hide_surviving_live_object() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    deleted = _Object(document)
    survivor = _Object(document, "Survivor")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(deleted)
    observer.slotCreatedObject(survivor)
    observer.slotDeletedObject(deleted)
    document.objects.pop(deleted.Name)
    observer.slotChangedObject(deleted, "Label")

    document_handle = tracker.probe_live(document)
    survivor_handle = tracker.probe_object(document, document_handle, survivor)
    assert tracker.object_is_current(document, survivor, survivor_handle)
    assert tracker.is_object_available
    assert tracker.object_record_count == 1
    assert tracker.tombstone_count == 1
    binding.detach()


def test_terminal_change_for_invalidated_exact_deleted_proxy_is_ignored() -> None:
    class _InvalidAfterDelete:
        def __init__(self, document: _Document) -> None:
            self._document = document
            self._name = "Object"
            self.invalid = False
            document.objects[self._name] = self  # type: ignore[assignment]

        @property
        def Document(self) -> _Document:  # noqa: N802
            if self.invalid:
                raise RuntimeError("deleted proxy")
            return self._document

        @property
        def Name(self) -> str:  # noqa: N802
            if self.invalid:
                raise RuntimeError("deleted proxy")
            return self._name

    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _InvalidAfterDelete(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    document.objects.pop("Object")
    observer.slotDeletedObject(item)
    item.invalid = True
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    binding.detach()


def test_terminal_change_for_exact_deleted_proxy_with_null_document_is_ignored() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    document.objects.pop(item.Name)
    item.Document = None  # type: ignore[assignment]
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    binding.detach()


def test_terminal_change_with_indeterminate_membership_keeps_tombstone() -> None:
    class _RaisingLookupDocument(_Document):
        lookup_raises = False

        def getObject(self, name: str) -> _Object | None:  # noqa: N802
            if self.lookup_raises:
                raise RuntimeError("lookup unavailable")
            return super().getObject(name)

    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _RaisingLookupDocument()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    document.lookup_raises = True
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    observer.slotCreatedObject(item)
    assert not tracker.is_object_available
    binding.detach()


def test_terminal_change_with_raising_lookup_accessor_keeps_tombstone() -> None:
    class _RaisingLookupAccessorDocument(_Document):
        lookup_raises = False

        @property
        def getObject(self) -> Any:  # type: ignore[override]  # noqa: N802
            if self.lookup_raises:
                raise RuntimeError("lookup accessor unavailable")
            return super().getObject

    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _RaisingLookupAccessorDocument()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    document.objects.pop(item.Name)
    document.lookup_raises = True
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    observer.slotCreatedObject(item)
    assert not tracker.is_object_available
    binding.detach()


def test_unexpected_membership_helper_error_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)

    def fail_membership(*_args: Any) -> bool | None:
        raise RuntimeError("unexpected membership failure")

    monkeypatch.setattr(observer, "_current_membership_status", fail_membership)
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_renamed_absent_deleted_proxy_change_cannot_revive_tombstone() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document, "Before")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    document.objects.pop("Before")
    item.Name = "After"
    observer.slotChangedObject(item, "Name")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    observer.slotCreatedObject(item)
    assert not tracker.is_object_available
    binding.detach()


def test_moved_absent_deleted_proxy_change_cannot_revive_tombstone() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    first_document = _Document("First")
    second_document = _Document("Second")
    item = _Object(first_document)
    _open(freecad, first_document)
    _open(freecad, second_document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    first_document.objects.pop(item.Name)
    item.Document = second_document
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    observer.slotCreatedObject(item)
    assert not tracker.is_object_available
    binding.detach()


def test_delete_then_change_with_retained_membership_is_rejected_at_read_boundary() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    document_handle = tracker.probe_live(document)
    with pytest.raises(DocumentLifecycleError, match="object_lifecycle_unavailable"):
        tracker.probe_object(document, document_handle, item)
    assert not tracker.is_object_available
    binding.detach()


def test_old_proxy_change_after_fresh_recreate_fails_closed() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    deleted = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(deleted)
    observer.slotDeletedObject(deleted)
    recreated = _Object(document, deleted.Name)
    observer.slotChangedObject(recreated, "Label")
    observer.slotCreatedObject(recreated)
    assert not tracker.coordinator.state.object_tombstones[0].pending_recreate

    observer.slotChangedObject(deleted, "Label")

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_delete_then_fresh_wrapper_change_create_uses_one_shot_provenance() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    deleted = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(deleted)
    observer.slotDeletedObject(deleted)
    recreated = _Object(document, deleted.Name)
    observer.slotChangedObject(recreated, "Label")

    state = tracker.coordinator.state
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    assert len(state.object_recreate_candidates) == 1

    observer.slotCreatedObject(recreated)

    state = tracker.coordinator.state
    assert tracker.is_object_available
    assert tracker.object_record_count == 1
    assert tracker.tombstone_count == 1
    assert not state.object_tombstones[0].pending_recreate
    assert state.object_recreate_candidates == ()
    document_handle = tracker.probe_live(document)
    with pytest.raises(
        DocumentLifecycleError,
        match="object_lifecycle_unavailable",
    ):
        tracker.probe_object(document, document_handle, deleted)
    assert not tracker.is_object_available
    binding.detach()


def test_document_close_then_change_cannot_revive_object_or_document_epoch() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedDocument(document)
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    assert all(
        record.object_ref() is not item
        for record in tracker.coordinator.state.object_lifecycle_records
    )
    binding.detach()


def test_close_then_explicit_same_name_document_create_starts_new_epoch() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    first_document = _Document()
    first_item = _Object(first_document)
    _open(freecad, first_document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(first_item)
    first_epoch = tracker.coordinator.state.document_lifecycle_records[0].epoch
    observer.slotDeletedDocument(first_document)
    with pytest.raises(
        DocumentLifecycleError,
        match="identity_lifecycle_unavailable",
    ):
        tracker.probe_live(first_document)
    freecad.documents.pop(first_document.Name)

    second_document = _Document(first_document.Name)
    second_item = _Object(second_document)
    _open(freecad, second_document)
    observer.slotCreatedDocument(second_document)
    observer.slotCreatedObject(second_item)

    state = tracker.coordinator.state
    live_documents = [
        record
        for record in state.document_lifecycle_records
        if record.document_ref() is second_document
    ]
    assert tracker.is_available
    assert tracker.is_object_available
    assert len(live_documents) == 1
    assert live_documents[0].epoch is not first_epoch
    assert state.closed_document_names == ()
    binding.detach()


def test_different_wrapper_with_same_live_name_fails_closed() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    first = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(first)
    replacement_wrapper = _Object(document, first.Name)
    observer.slotChangedObject(replacement_wrapper, "Label")

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_lazy_probe_rejects_different_wrapper_with_same_live_name() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    first = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(first)
    replacement_wrapper = _Object(document, first.Name)
    document_handle = tracker.probe_live(document)

    with pytest.raises(
        DocumentLifecycleError,
        match="object_lifecycle_unavailable",
    ):
        tracker.probe_object(document, document_handle, replacement_wrapper)

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_plain_duplicate_created_callback_fails_object_capability() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotCreatedObject(item)

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_pending_precreate_epoch_is_removed_by_delete_and_document_close() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    first = _Object(document)
    second = _Object(document, "Second")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotChangedObject(first, "Label")
    assert len(tracker.coordinator.state.pending_object_create_epochs) == 1
    observer.slotDeletedObject(first)
    assert tracker.coordinator.state.pending_object_create_epochs == ()

    observer.slotChangedObject(second, "Label")
    assert len(tracker.coordinator.state.pending_object_create_epochs) == 1
    observer.slotDeletedDocument(document)
    assert tracker.coordinator.state.pending_object_create_epochs == ()
    binding.detach()


def test_name_change_updates_lifecycle_name_and_guards_delete_tombstone() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document, "Before")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    document.objects.pop("Before")
    item.Name = "After"
    document.objects["After"] = item
    observer.slotChangedObject(item, "Name")

    state = tracker.coordinator.state
    assert state.object_lifecycle_records[0].internal_name_at_registration == "After"
    observer.slotDeletedObject(item)
    assert tracker.coordinator.state.object_tombstones[0].internal_name_at_deletion == "After"
    document.objects.pop("After")
    observer.slotChangedObject(item, "Label")
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1
    binding.detach()


def test_name_change_then_same_name_wrapper_fails_closed() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document, "Before")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    document.objects.pop("Before")
    item.Name = "After"
    document.objects["After"] = item
    observer.slotChangedObject(item, "Name")
    replacement_wrapper = _Object(document, "After")
    observer.slotChangedObject(replacement_wrapper, "Label")

    assert tracker.is_available
    assert not tracker.is_object_available
    binding.detach()


def test_deleted_proxy_cannot_evade_tombstone_by_changing_name_or_document() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    first_document = _Document("First")
    second_document = _Document("Second")
    item = _Object(first_document, "Before")
    _open(freecad, first_document)
    _open(freecad, second_document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    first_document.objects.pop("Before")
    item.Name = "After"
    item.Document = second_document
    second_document.objects["After"] = item
    observer.slotChangedObject(item, "Name")

    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 0
    assert tracker.tombstone_count == 1

    observer.slotCreatedObject(item)

    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_lazy_probe_rejects_exact_tombstone_after_name_and_document_drift() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    first_document = _Document("First")
    second_document = _Document("Second")
    item = _Object(first_document, "Before")
    _open(freecad, first_document)
    _open(freecad, second_document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)
    first_document.objects.pop("Before")
    item.Name = "After"
    item.Document = second_document
    second_document.objects["After"] = item
    document_handle = tracker.register_live(second_document)

    with pytest.raises(
        DocumentLifecycleError,
        match="object_lifecycle_unavailable",
    ):
        tracker.probe_object(second_document, document_handle, item)

    assert not tracker.is_object_available
    binding.detach()


def test_matching_live_change_requires_current_exact_membership() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(item)
    document.objects.pop(item.Name)
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_recreate_candidate_name_change_before_create_fails_closed() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    deleted = _Object(document, "Before")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(deleted)
    observer.slotDeletedObject(deleted)
    recreated = _Object(document, "Before")
    observer.slotChangedObject(recreated, "Label")
    document.objects.pop("Before")
    recreated.Name = "After"
    document.objects["After"] = recreated
    observer.slotChangedObject(recreated, "Name")

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_lazy_probe_rejects_recreate_candidate_after_name_drift() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    deleted = _Object(document, "Before")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(deleted)
    observer.slotDeletedObject(deleted)
    recreated = _Object(document, "Before")
    observer.slotChangedObject(recreated, "Label")
    document.objects.pop("Before")
    recreated.Name = "After"
    document.objects["After"] = recreated
    document_handle = tracker.probe_live(document)

    with pytest.raises(
        DocumentLifecycleError,
        match="object_lifecycle_unavailable",
    ):
        tracker.probe_object(document, document_handle, recreated)

    assert not tracker.is_object_available
    binding.detach()


def test_nonweak_tombstone_and_candidate_references_clear_on_document_close() -> None:
    class _NoWeakObject:
        __slots__ = ("Document", "Name")

        def __init__(self, document: _Document, name: str) -> None:
            self.Document = document
            self.Name = name
            document.objects[name] = self  # type: ignore[assignment]

    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    deleted = _NoWeakObject(document, "Shared")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(deleted)
    observer.slotDeletedObject(deleted)
    recreated = _NoWeakObject(document, "Shared")
    observer.slotChangedObject(recreated, "Label")
    state = tracker.coordinator.state
    tombstone_ref = state.object_tombstones[0].object_ref
    candidate_ref = state.object_recreate_candidates[0].object_ref
    assert tombstone_ref() is deleted
    assert candidate_ref() is recreated

    observer.slotDeletedDocument(document)

    assert tombstone_ref() is None
    assert candidate_ref() is None
    assert tracker.coordinator.state.object_tombstones == ()
    assert tracker.coordinator.state.object_recreate_candidates == ()
    binding.detach()


def test_nonweak_tombstone_and_candidate_references_clear_on_capability_failure() -> None:
    class _NoWeakObject:
        __slots__ = ("Document", "Name")

        def __init__(self, document: _Document, name: str) -> None:
            self.Document = document
            self.Name = name
            document.objects[name] = self  # type: ignore[assignment]

    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    deleted = _NoWeakObject(document, "Shared")
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(deleted)
    observer.slotDeletedObject(deleted)
    recreated = _NoWeakObject(document, "Shared")
    observer.slotChangedObject(recreated, "Label")
    state = tracker.coordinator.state
    tombstone_ref = state.object_tombstones[0].object_ref
    candidate_ref = state.object_recreate_candidates[0].object_ref
    observer.slotDeletedObject(deleted)

    assert not tracker.is_object_available
    assert tombstone_ref() is None
    assert candidate_ref() is None
    binding.detach()


def test_nonweak_pending_reference_clears_on_generation_teardown() -> None:
    class _NoWeakObject:
        __slots__ = ("Document", "Name")

        def __init__(self, document: _Document) -> None:
            self.Document = document
            self.Name = "Pending"
            document.objects[self.Name] = self  # type: ignore[assignment]

    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _NoWeakObject(document)
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotChangedObject(item, "Label")
    state = tracker.coordinator.state
    object_ref = state.object_lifecycle_records[0].object_ref
    assert object_ref() is item
    assert len(state.pending_object_create_epochs) == 1

    tracker.clear()

    assert object_ref() is None
    assert tracker.coordinator.state.pending_object_create_epochs == ()
    assert tracker.coordinator.state.object_tombstones == ()
    assert tracker.coordinator.state.object_recreate_candidates == ()
    binding.detach()


def test_provenance_exhaustion_fails_closed_instead_of_evicting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import OpenCADBridge.document_lifecycle as lifecycle_module

    monkeypatch.setattr(lifecycle_module, "MAX_DOCUMENT_OBJECT_COUNT", 2)
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    objects = [_Object(document, f"Object{index}") for index in range(3)]
    _open(freecad, document)

    assert binding.attach()
    observer = freecad.observers[0]
    for item in objects:
        observer.slotCreatedObject(item)
        observer.slotDeletedObject(item)

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.coordinator.state.object_tombstones == ()
    binding.detach()


def test_closed_document_provenance_exhaustion_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import OpenCADBridge.document_lifecycle as lifecycle_module

    monkeypatch.setattr(lifecycle_module, "MAX_DOCUMENT_OBJECT_COUNT", 2)
    tracker = DocumentLifecycleTracker()
    tracker.activate()
    documents = [_Document(f"Document{index}") for index in range(3)]

    for document in documents:
        tracker.register_live(document)
        tracker.mark_document_closed(document)

    assert not tracker.is_available
    assert not tracker.is_object_available
    assert tracker.coordinator.state.closed_document_names == ()


def test_nonweak_closed_document_reference_clears_on_delayed_same_proxy_create() -> None:
    class _NoWeakDocument:
        __slots__ = ("Name",)

        def __init__(self) -> None:
            self.Name = "Closed"

    tracker = DocumentLifecycleTracker()
    tracker.activate(observer_backed=True)
    document = _NoWeakDocument()
    tracker.register_live(document)
    assert tracker.mark_document_closed(document)
    tombstone_ref = tracker.coordinator.state.closed_document_tombstones[0].document_ref
    assert tombstone_ref() is document

    assert not tracker.register_created_document(
        document,
        current_membership_proven=True,
    )

    assert tombstone_ref() is None
    assert not tracker.is_available


def test_nonweak_retired_document_reference_survives_replacement_until_teardown() -> None:
    class _NoWeakDocument:
        __slots__ = ("Name",)

        def __init__(self) -> None:
            self.Name = "Shared"

    tracker = DocumentLifecycleTracker()
    tracker.activate(observer_backed=True)
    retired = _NoWeakDocument()
    tracker.register_live(retired)
    assert tracker.mark_document_closed(retired)
    tombstone_ref = tracker.coordinator.state.closed_document_tombstones[0].document_ref
    replacement = _NoWeakDocument()
    assert tracker.register_created_document(
        replacement,
        current_membership_proven=True,
    )

    assert tombstone_ref() is retired
    with pytest.raises(
        DocumentLifecycleError,
        match="identity_lifecycle_unavailable",
    ):
        tracker.probe_live(retired)
    tracker.clear()
    assert tombstone_ref() is None


def test_change_before_create_requires_exact_current_document_membership() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    _open(freecad, document)
    document.objects.pop(item.Name)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotChangedObject(item, "Label")

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_create_confirmation_rejects_mismatched_document() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    first_document = _Document("First")
    second_document = _Document("Second")
    item = _Object(first_document)
    _open(freecad, first_document)
    _open(freecad, second_document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotChangedObject(item, "Label")
    first_document.objects.pop(item.Name)
    item.Document = second_document
    second_document.objects[item.Name] = item
    observer.slotCreatedObject(item)

    assert tracker.is_available
    assert not tracker.is_object_available
    assert tracker.object_record_count == 0
    binding.detach()


def test_duplicate_unmatched_and_delete_before_create_fail_only_object_capability() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    assert binding.attach()
    observer = freecad.observers[0]

    observer.slotDeletedObject(item)

    assert tracker.is_available
    assert not tracker.is_object_available
    binding.detach()


def test_wrong_thread_callback_fails_object_capability_without_document_failure() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()

    class _GuardedObject:
        def __init__(self) -> None:
            self.document_reads = 0

        @property
        def Document(self) -> _Document:  # noqa: N802
            self.document_reads += 1
            return document

    item = _GuardedObject()
    assert binding.attach()
    observer = freecad.observers[0]

    thread = threading.Thread(target=lambda: observer.slotCreatedObject(item))
    thread.start()
    thread.join(timeout=1)

    assert tracker.is_available
    assert not tracker.is_object_available
    assert item.document_reads == 0
    binding.detach()


def test_wrong_thread_unmatched_change_fails_without_proxy_access() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()

    class _GuardedObject:
        def __init__(self) -> None:
            self.document_reads = 0

        @property
        def Document(self) -> _Document:  # noqa: N802
            self.document_reads += 1
            return document

    item = _GuardedObject()
    assert binding.attach()
    observer = freecad.observers[0]

    thread = threading.Thread(target=lambda: observer.slotChangedObject(item, "Label"))
    thread.start()
    thread.join(timeout=1)

    assert tracker.is_available
    assert not tracker.is_object_available
    assert item.document_reads == 0
    binding.detach()


def test_callback_after_detach_is_ignored_and_clear_releases_generation() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    item = _Object(document)
    assert binding.attach()
    observer = freecad.observers[0]
    binding.detach()

    observer.slotCreatedObject(item)
    observer.slotDeletedObject(item)

    assert not tracker.is_available
    assert tracker.object_record_count == 0
