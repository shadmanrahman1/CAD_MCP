from __future__ import annotations

import threading
from typing import Any

from OpenCADBridge.document_lifecycle import (
    DocumentLifecycleTracker,
    FreeCADLifecycleObserverBinding,
)


class _FreeCAD:
    def __init__(self) -> None:
        self.observers: list[Any] = []

    def addDocumentObserver(self, observer: Any) -> None:  # noqa: N802
        self.observers.append(observer)

    def removeDocumentObserver(self, observer: Any) -> None:  # noqa: N802
        self.observers.remove(observer)


class _Document:
    pass


class _Object:
    def __init__(self, document: _Document) -> None:
        self.Document = document


def test_combined_observer_tracks_create_change_delete_and_document_cascade() -> None:
    freecad = _FreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADLifecycleObserverBinding(freecad, tracker)
    document = _Document()
    first = _Object(document)
    second = _Object(document)

    assert binding.attach()
    observer = freecad.observers[0]
    observer.slotCreatedObject(first)
    observer.slotCreatedObject(second)
    assert tracker.is_available
    assert tracker.is_object_available
    assert tracker.object_record_count == 2

    observer.slotChangedObject(first, "Label")
    assert tracker.is_object_available
    observer.slotDeletedObject(first)
    assert tracker.object_record_count == 1
    assert tracker.tombstone_count == 1

    observer.slotDeletedDocument(document)
    assert tracker.record_count == 1
    assert tracker.object_record_count == 0
    binding.detach()
    assert freecad.observers == []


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
