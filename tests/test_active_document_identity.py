from __future__ import annotations

import gc
import threading
import weakref
from typing import Any, cast

import pytest
from OpenCADBridge import identity_session as identity_module
from OpenCADBridge.document_lifecycle import (
    DocumentLifecycleError,
    DocumentLifecycleTracker,
    FreeCADDocumentObserverBinding,
)
from OpenCADBridge.identity_session import IdentitySession, IdentitySessionError


class _ByteSource:
    def __init__(self, start: int = 1) -> None:
        self.value = start

    def __call__(self, size: int) -> bytes:
        assert size == 16
        value = self.value
        self.value += 1
        return value.to_bytes(size, "big")


class _ScriptedByteSource:
    def __init__(self, values: list[bytes | BaseException]) -> None:
        self.values = values
        self.index = 0

    def __call__(self, size: int) -> bytes:
        value = self.values[self.index]
        self.index += 1
        if isinstance(value, BaseException):
            raise value
        return value


class _Document:
    def __init__(self, name: str, label: str | None = None) -> None:
        self.Name = name
        self.Label = label or name


class _NoWeakReferenceDocument:
    __slots__ = ("Name",)

    def __init__(self) -> None:
        self.Name = "NoWeakReference"


def _active_tracker() -> DocumentLifecycleTracker:
    tracker = DocumentLifecycleTracker()
    tracker.activate()
    return tracker


def _session(
    *,
    random_bytes: _ByteSource | _ScriptedByteSource | None = None,
    tracker: DocumentLifecycleTracker | None = None,
) -> IdentitySession:
    return IdentitySession(
        lifecycle_tracker=tracker or _active_tracker(),
        random_bytes=random_bytes or _ByteSource(),
    )


def test_identity_session_generates_frozen_opaque_id_grammar() -> None:
    session = _session()
    document = _Document("Unnamed")

    document_id, snapshot_id = session.resolve_document_snapshot(document, (document,))

    assert str(session.identity_session_id).startswith("ids_")
    assert str(document_id).startswith("doc_")
    assert str(snapshot_id).startswith("snap_")
    assert len(str(session.identity_session_id)) == 26
    assert len(str(document_id)) == 26
    assert len(str(snapshot_id)) == 27
    assert "Unnamed" not in str(document_id)


def test_same_live_document_and_label_rename_preserve_document_id() -> None:
    session = _session()
    document = _Document("Unnamed", "First label")

    first_document_id, first_snapshot_id = session.resolve_document_snapshot(
        document,
        (document,),
    )
    document.Label = "Renamed label"
    second_document_id, second_snapshot_id = session.resolve_document_snapshot(
        document,
        (document,),
    )

    assert first_document_id == second_document_id
    assert first_snapshot_id != second_snapshot_id
    assert session.document_entry_count == 1


def test_different_live_documents_receive_different_document_ids() -> None:
    session = _session()
    first = _Document("First")
    second = _Document("Second")

    first_id, _ = session.resolve_document_snapshot(first, (first, second))
    second_id, _ = session.resolve_document_snapshot(second, (first, second))

    assert first_id != second_id


def test_close_and_reopen_same_name_cannot_revive_old_document_id() -> None:
    session = _session()
    first = _Document("Shared", "Shared")
    first_id, _ = session.resolve_document_snapshot(first, (first,))

    replacement = _Document("Shared", "Shared")
    replacement_id, _ = session.resolve_document_snapshot(replacement, (replacement,))

    assert replacement_id != first_id
    assert session.document_entry_count == 1


def test_dead_weak_reference_is_purged_without_reuse() -> None:
    session = _session()
    first = _Document("First")
    first_ref = weakref.ref(first)
    session.resolve_document_snapshot(first, (first,))
    del first
    gc.collect()
    assert first_ref() is None

    second = _Document("Second")
    session.resolve_document_snapshot(second, (second,))

    assert session.document_entry_count == 1


def test_unsupported_weak_reference_identity_fails_closed_without_doc_or_snap_id() -> None:
    session = _session()
    initial_issued_count = session.issued_id_count
    document = _NoWeakReferenceDocument()

    with pytest.raises(IdentitySessionError) as exc_info:
        session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_generation_failed"
    assert session.issued_id_count == initial_issued_count


def test_observer_backed_identity_supports_non_weakref_proxy_and_close_reopen() -> None:
    class _FakeFreeCAD:
        def __init__(self) -> None:
            self.observers: list[object] = []
            self.documents: dict[str, object] = {}

        def addDocumentObserver(self, observer: object) -> None:  # noqa: N802
            self.observers.append(observer)

        def removeDocumentObserver(self, observer: object) -> None:  # noqa: N802
            self.observers.remove(observer)

        def listDocuments(self) -> dict[str, object]:  # noqa: N802
            return dict(self.documents)

    freecad = _FakeFreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADDocumentObserverBinding(freecad, tracker)
    assert binding.attach() is True
    session = _session(tracker=tracker)
    document = _NoWeakReferenceDocument()
    freecad.documents[document.Name] = document

    first_id, _ = session.resolve_document_snapshot(document, (document,))
    cast(Any, freecad.observers[0]).slotDeletedDocument(document)
    reopened = _NoWeakReferenceDocument()
    freecad.documents[reopened.Name] = reopened
    cast(Any, freecad.observers[0]).slotCreatedDocument(reopened)
    second_id, _ = session.resolve_document_snapshot(reopened, (reopened,))

    assert second_id != first_id
    assert session.document_entry_count == 1
    binding.detach()


def test_proxy_identity_methods_reject_non_owner_threads() -> None:
    session = _session()
    document = _Document("Unnamed")
    holder: list[IdentitySessionError] = []

    def worker() -> None:
        try:
            session.resolve_document_snapshot(document, (document,))
        except IdentitySessionError as exc:
            holder.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(timeout=1)

    assert holder
    assert holder[0].message_code == "identity_thread_violation"
    assert session.issued_id_count == 1


def test_clear_rejects_future_identity_allocation_and_restart_is_fresh() -> None:
    source = _ByteSource()
    first_tracker = _active_tracker()
    first_session = _session(random_bytes=source, tracker=first_tracker)
    document = _Document("Unnamed")
    first_document_id, _ = first_session.resolve_document_snapshot(document, (document,))
    first_identity_id = first_session.identity_session_id
    first_session.clear()
    assert first_tracker.is_available is False
    assert first_tracker.record_count == 0

    with pytest.raises(IdentitySessionError) as exc_info:
        first_session.resolve_document_snapshot(document, (document,))

    second_session = _session(random_bytes=source)
    second_document_id, _ = second_session.resolve_document_snapshot(document, (document,))
    assert exc_info.value.message_code == "identity_session_unavailable"
    assert second_session.identity_session_id != first_identity_id
    assert second_document_id != first_document_id


def test_fresh_proxy_close_reopen_uses_new_lifecycle_epoch_and_document_id() -> None:
    tracker = _active_tracker()
    session = _session(tracker=tracker)
    document = _Document("Shared")
    original_handle = tracker.register_live(document)
    first_id, _ = session.resolve_document_snapshot(document, (document,))

    assert tracker.mark_document_closed(document) is True
    assert tracker.is_current(document, original_handle.epoch) is False
    reopened = _Document("Shared")
    assert tracker.register_created_document(
        reopened,
        current_membership_proven=True,
    )
    second_id, _ = session.resolve_document_snapshot(reopened, (reopened,))

    assert second_id != first_id
    assert tracker.is_current(document, original_handle.epoch) is False
    assert session.document_entry_count == 1
    with pytest.raises(
        IdentitySessionError,
        match="identity_lifecycle_unavailable",
    ):
        session.probe_live_document(document)
    assert not tracker.register_created_document(
        document,
        current_membership_proven=True,
    )
    assert not tracker.is_available


def test_preclose_handle_and_delayed_same_proxy_create_cannot_revive_document() -> None:
    tracker = _active_tracker()
    document = _Document("Shared")
    handle = tracker.probe_live(document)
    assert tracker.commit_live(document, handle)
    assert tracker.mark_document_closed(document)

    assert not tracker.commit_live(document, handle)
    assert tracker.record_count == 1
    assert not tracker.register_created_document(
        document,
        current_membership_proven=True,
    )
    assert not tracker.is_available


def test_duplicate_and_unknown_close_events_are_safe() -> None:
    tracker = _active_tracker()
    known = _Document("Known")
    unknown = _Document("Unknown")
    tracker.register_live(known)

    assert tracker.mark_document_closed(known) is True
    assert tracker.mark_document_closed(known) is False
    assert tracker.mark_document_closed(unknown) is False


def test_freecad_observer_callback_invalidates_same_proxy_identity() -> None:
    class _FakeFreeCAD:
        def __init__(self) -> None:
            self.observers: list[object] = []
            self.documents: dict[str, object] = {}

        def addDocumentObserver(self, observer: object) -> None:  # noqa: N802
            self.observers.append(observer)

        def removeDocumentObserver(self, observer: object) -> None:  # noqa: N802
            self.observers.remove(observer)

        def listDocuments(self) -> dict[str, object]:  # noqa: N802
            return dict(self.documents)

    freecad = _FakeFreeCAD()
    tracker = DocumentLifecycleTracker()
    binding = FreeCADDocumentObserverBinding(freecad, tracker)
    assert binding.attach() is True
    session = _session(tracker=tracker)
    document = _Document("Observed")
    freecad.documents[document.Name] = document
    first_id, _ = session.resolve_document_snapshot(document, (document,))

    cast(Any, freecad.observers[0]).slotDeletedDocument(document)
    reopened = _Document("Observed")
    freecad.documents[reopened.Name] = reopened
    cast(Any, freecad.observers[0]).slotCreatedDocument(reopened)
    second_id, _ = session.resolve_document_snapshot(reopened, (reopened,))

    assert second_id != first_id
    binding.detach()
    assert freecad.observers == []


def test_lifecycle_proxy_comparison_rejects_non_owner_threads() -> None:
    tracker = _active_tracker()
    document = _Document("Owned")
    tracker.register_live(document)
    holder: list[DocumentLifecycleError] = []

    def worker() -> None:
        try:
            tracker.mark_document_closed(document)
        except DocumentLifecycleError as exc:
            holder.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(timeout=1)

    assert holder
    assert holder[0].message_code == "identity_thread_violation"


def test_unavailable_lifecycle_fails_closed_before_document_id_allocation() -> None:
    tracker = DocumentLifecycleTracker()
    session = _session(tracker=tracker)
    document = _Document("Unavailable")
    initial_count = session.issued_id_count

    with pytest.raises(IdentitySessionError) as exc_info:
        session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_lifecycle_unavailable"
    assert session.issued_id_count == initial_count
    assert session.document_entry_count == 0


def test_random_provider_exception_is_normalized_without_partial_state() -> None:
    tracker = _active_tracker()
    source = _ScriptedByteSource(
        [
            (1).to_bytes(16, "big"),
            RuntimeError("private random backend detail"),
            (2).to_bytes(16, "big"),
            (3).to_bytes(16, "big"),
        ]
    )
    session = _session(random_bytes=source, tracker=tracker)
    document = _Document("RandomFailure")

    with pytest.raises(IdentitySessionError) as exc_info:
        session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_generation_failed"
    assert "private" not in str(exc_info.value)
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0
    assert tracker.record_count == 0
    session.resolve_document_snapshot(document, (document,))
    assert session.issued_id_count == 3
    assert session.document_entry_count == 1


def test_snapshot_candidate_failure_does_not_commit_document_candidate() -> None:
    tracker = _active_tracker()
    source = _ScriptedByteSource(
        [
            (1).to_bytes(16, "big"),
            (2).to_bytes(16, "big"),
            b"invalid",
            (3).to_bytes(16, "big"),
            (4).to_bytes(16, "big"),
        ]
    )
    session = _session(random_bytes=source, tracker=tracker)
    document = _Document("SnapshotFailure")

    with pytest.raises(IdentitySessionError) as exc_info:
        session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_generation_failed"
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0
    assert tracker.record_count == 0
    session.resolve_document_snapshot(document, (document,))
    assert session.issued_id_count == 3
    assert session.document_entry_count == 1


def test_document_candidate_validation_failure_is_atomic_and_retryable() -> None:
    tracker = _active_tracker()
    source = _ScriptedByteSource(
        [
            (1).to_bytes(16, "big"),
            b"invalid",
            (2).to_bytes(16, "big"),
            (3).to_bytes(16, "big"),
        ]
    )
    session = _session(random_bytes=source, tracker=tracker)
    document = _Document("DocumentCandidateFailure")

    with pytest.raises(IdentitySessionError) as exc_info:
        session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_generation_failed"
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0
    assert tracker.record_count == 0
    session.resolve_document_snapshot(document, (document,))
    assert session.issued_id_count == 3
    assert session.document_entry_count == 1


def test_snapshot_provider_exception_is_atomic_and_retryable() -> None:
    tracker = _active_tracker()
    source = _ScriptedByteSource(
        [
            (1).to_bytes(16, "big"),
            (2).to_bytes(16, "big"),
            RuntimeError("private snapshot backend detail"),
            (3).to_bytes(16, "big"),
            (4).to_bytes(16, "big"),
        ]
    )
    session = _session(random_bytes=source, tracker=tracker)
    document = _Document("SnapshotProviderFailure")

    with pytest.raises(IdentitySessionError) as exc_info:
        session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_generation_failed"
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0
    assert tracker.record_count == 0
    session.resolve_document_snapshot(document, (document,))
    assert session.issued_id_count == 3
    assert session.document_entry_count == 1


def test_document_and_snapshot_collisions_retry_without_partial_commit() -> None:
    raw1 = (1).to_bytes(16, "big")
    raw2 = (2).to_bytes(16, "big")
    raw3 = (3).to_bytes(16, "big")
    source = _ScriptedByteSource(
        [
            raw1,
            raw2,
            raw3,
            raw2,
            (4).to_bytes(16, "big"),
            (5).to_bytes(16, "big"),
            (6).to_bytes(16, "big"),
            raw3,
            (7).to_bytes(16, "big"),
        ]
    )
    session = _session(random_bytes=source)
    first = _Document("First")
    second = _Document("Second")
    session.resolve_document_snapshot(first, (first, second))

    second_id, _ = session.resolve_document_snapshot(second, (first, second))
    repeated_id, repeated_snapshot = session.resolve_document_snapshot(
        first,
        (first, second),
    )

    assert second_id != repeated_id
    assert str(repeated_snapshot).startswith("snap_")
    assert session.document_entry_count == 2
    assert session.issued_id_count == 6


def test_entry_construction_failure_is_normalized_and_retry_is_clean(monkeypatch) -> None:
    tracker = _active_tracker()
    session = _session(tracker=tracker)
    document = _Document("EntryFailure")
    initial_count = session.issued_id_count

    with monkeypatch.context() as patch:
        patch.setattr(
            identity_module,
            "_DocumentEntry",
            lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("private entry detail")),
        )
        with pytest.raises(IdentitySessionError) as exc_info:
            session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_generation_failed"
    assert session.issued_id_count == initial_count
    assert session.document_entry_count == 0
    assert tracker.record_count == 0
    session.resolve_document_snapshot(document, (document,))
    assert session.document_entry_count == 1


def test_lifecycle_change_before_commit_leaves_identity_state_unchanged() -> None:
    tracker = _active_tracker()
    document = _Document("LifecycleRace")
    tracker.register_live(document)

    class _CloseDuringSnapshot:
        def __init__(self) -> None:
            self.calls = 0
            self.closed = False

        def __call__(self, size: int) -> bytes:
            self.calls += 1
            if self.calls == 3 and not self.closed:
                self.closed = True
                tracker.mark_document_closed(document)
            return self.calls.to_bytes(size, "big")

    session = _session(random_bytes=_CloseDuringSnapshot(), tracker=tracker)  # type: ignore[arg-type]

    with pytest.raises(IdentitySessionError) as exc_info:
        session.resolve_document_snapshot(document, (document,))

    assert exc_info.value.message_code == "identity_generation_failed"
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0
    assert tracker.record_count == 1
    reopened = _Document("LifecycleRace")
    assert tracker.register_created_document(
        reopened,
        current_membership_proven=True,
    )
    session.resolve_document_snapshot(reopened, (reopened,))
    assert session.document_entry_count == 1
