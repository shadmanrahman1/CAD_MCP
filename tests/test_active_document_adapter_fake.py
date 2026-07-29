from __future__ import annotations

from collections.abc import Iterator
from typing import Any, cast

from opencad_protocol.inspection import DocumentSummary, RecomputeStatus
from opencad_protocol.inspection_errors import InspectionErrorCode, InspectionErrorDetails
from OpenCADBridge.document_lifecycle import (
    DocumentLifecycleTracker,
    FreeCADDocumentObserverBinding,
)
from OpenCADBridge.identity_session import IdentitySession
from OpenCADBridge.readonly_adapter import inspect_active_document


class _ByteSource:
    def __init__(self) -> None:
        self.value = 1

    def __call__(self, size: int) -> bytes:
        value = self.value
        self.value += 1
        return value.to_bytes(size, "big")


class _RaisingByteSource(_ByteSource):
    def __call__(self, size: int) -> bytes:
        if self.value == 2:
            self.value += 1
            raise RuntimeError("private random provider detail")
        return super().__call__(size)


class _ScalarOnlyObjects:
    def __init__(self, count: int) -> None:
        self.count = count
        self.iteration_count = 0

    def __len__(self) -> int:
        return self.count

    def __iter__(self) -> Iterator[object]:
        self.iteration_count += 1
        raise AssertionError("object proxies must not be iterated")


class _DynamicLengthObjects(_ScalarOnlyObjects):
    def __init__(self, counts: list[int]) -> None:
        super().__init__(counts[0])
        self._counts = counts
        self._index = 0

    def __len__(self) -> int:
        index = min(self._index, len(self._counts) - 1)
        self._index += 1
        return self._counts[index]


class _Document:
    def __init__(
        self,
        name: str = "Unnamed",
        label: str = "Unnamed",
        *,
        object_count: int = 0,
        modified: bool = False,
    ) -> None:
        self.Name = name
        self.Label = label
        self.Objects = _ScalarOnlyObjects(object_count)
        self._modified = modified
        self.recompute_calls = 0

    def isModified(self) -> bool:  # noqa: N802 - FreeCAD API name.
        return self._modified

    def recompute(self) -> None:
        self.recompute_calls += 1
        raise AssertionError("006C must not recompute")


class _DynamicLabelDocument(_Document):
    def __init__(self, labels: list[str]) -> None:
        super().__init__()
        self._labels = labels
        self._label_index = 0

    @property
    def Label(self) -> str:  # type: ignore[override]
        index = min(self._label_index, len(self._labels) - 1)
        self._label_index += 1
        return self._labels[index]

    @Label.setter
    def Label(self, value: str) -> None:
        if not hasattr(self, "_labels"):
            return
        self._labels = [value]
        self._label_index = 0


class _BrokenNameDocument(_Document):
    @property
    def Name(self) -> str:  # type: ignore[override]
        raise RuntimeError("private path and secret token")

    @Name.setter
    def Name(self, _value: str) -> None:
        return


class _ModifiedUnavailableDocument(_Document):
    isModified = None  # type: ignore[assignment]


class _NoWeakReferenceDocument:
    __slots__ = ("Label", "Name", "Objects", "_modified")

    def __init__(self) -> None:
        self.Name = "NoWeakReference"
        self.Label = "Observer backed"
        self.Objects = _ScalarOnlyObjects(0)
        self._modified = False

    def isModified(self) -> bool:  # noqa: N802 - FreeCAD API name.
        return self._modified


class _FakeFreeCAD:
    def __init__(
        self,
        active_sequence: list[object | None],
        live_documents: list[object] | None = None,
    ) -> None:
        self._active_sequence = active_sequence
        self._active_index = 0
        self._live_documents = (
            live_documents
            if live_documents is not None
            else [item for item in active_sequence if item is not None]
        )
        self.active_document_calls = 0
        self.list_document_calls = 0
        self.observers: list[object] = []

    def activeDocument(self) -> object | None:  # noqa: N802 - FreeCAD API name.
        self.active_document_calls += 1
        index = min(self._active_index, len(self._active_sequence) - 1)
        self._active_index += 1
        return self._active_sequence[index]

    def listDocuments(self) -> dict[str, object]:  # noqa: N802 - FreeCAD API name.
        self.list_document_calls += 1
        return {f"Document{index}": item for index, item in enumerate(self._live_documents)}

    def addDocumentObserver(self, observer: object) -> None:  # noqa: N802
        self.observers.append(observer)

    def removeDocumentObserver(self, observer: object) -> None:  # noqa: N802
        self.observers.remove(observer)


def _inspect(
    freecad: _FakeFreeCAD,
    session: IdentitySession,
    request_id: str = "request-1",
    modified_state_reader: Any | None = None,
) -> dict[str, object]:
    return inspect_active_document(
        freecad_module=freecad,
        identity_session=session,
        request_id=request_id,
        modified_state_reader=modified_state_reader,
    )


def _session(random_bytes: _ByteSource | None = None) -> IdentitySession:
    tracker = DocumentLifecycleTracker()
    tracker.activate()
    return IdentitySession(
        lifecycle_tracker=tracker,
        random_bytes=random_bytes or _ByteSource(),
    )


def _error(outcome: dict[str, object]) -> InspectionErrorDetails:
    return InspectionErrorDetails.model_validate(outcome)


def test_no_active_document_returns_frozen_domain_error_without_snapshot_ids() -> None:
    session = _session()
    outcome = _inspect(_FakeFreeCAD([None]), session)

    error = _error(outcome)
    assert error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT
    assert error.retryable is True
    assert session.issued_id_count == 1


def test_empty_document_returns_strict_summary_with_unknown_recompute_state() -> None:
    document = _Document(label="Empty")
    session = _session()
    outcome = _inspect(_FakeFreeCAD([document], [document]), session)

    summary = DocumentSummary.model_validate(outcome)
    assert summary.object_count == 0
    assert summary.recompute_status.status == RecomputeStatus.UNKNOWN
    assert summary.recompute_status.failed_object_ids == ()
    assert summary.recompute_status.pending_object_ids == ()
    assert summary.recompute_status.message_code == "RECOMPUTE_STATUS_UNAVAILABLE"
    assert document.recompute_calls == 0


def test_observer_backed_non_weakref_proxy_inspects_and_reopens_with_new_id() -> None:
    document = _NoWeakReferenceDocument()
    freecad = _FakeFreeCAD([document], [document])
    tracker = DocumentLifecycleTracker()
    binding = FreeCADDocumentObserverBinding(freecad, tracker)
    assert binding.attach() is True
    session = IdentitySession(lifecycle_tracker=tracker, random_bytes=_ByteSource())

    first = DocumentSummary.model_validate(_inspect(freecad, session, "first"))
    cast(Any, freecad.observers[0]).slotDeletedDocument(document)
    reopened = _NoWeakReferenceDocument()
    freecad._active_sequence = cast(list[object | None], [reopened])
    freecad._active_index = 0
    freecad._live_documents = cast(list[object], [reopened])
    cast(Any, freecad.observers[0]).slotCreatedDocument(reopened)
    second = DocumentSummary.model_validate(_inspect(freecad, session, "second"))

    assert second.document_id != first.document_id
    assert second.snapshot_id != first.snapshot_id
    assert session.document_entry_count == 1
    binding.detach()


def test_injected_gui_modified_state_reader_is_used_and_must_be_boolean() -> None:
    document = _ModifiedUnavailableDocument()
    freecad = _FakeFreeCAD([document], [document])
    session = _session()
    calls: list[object] = []

    outcome = _inspect(
        freecad,
        session,
        modified_state_reader=lambda observed: calls.append(observed) or True,
    )

    summary = DocumentSummary.model_validate(outcome)
    assert summary.is_modified is True
    assert calls == [document, document]

    invalid = _inspect(
        _FakeFreeCAD([document], [document]),
        _session(),
        request_id="invalid-reader",
        modified_state_reader=lambda _observed: "yes",
    )
    error = _error(invalid)
    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "modified_state_unavailable"


def test_modified_state_reader_instability_uses_one_retry_and_mints_no_ids() -> None:
    document = _ModifiedUnavailableDocument()
    freecad = _FakeFreeCAD([document], [document])
    session = _session()
    states = iter((False, True, False, True))

    error = _error(
        _inspect(
            freecad,
            session,
            modified_state_reader=lambda _observed: next(states),
        )
    )

    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "document_snapshot_unstable"
    assert freecad.active_document_calls == 4
    assert session.issued_id_count == 1


def test_scalar_object_count_succeeds_without_object_iteration() -> None:
    document = _Document(label="One object", object_count=1)
    session = _session()
    outcome = _inspect(_FakeFreeCAD([document], [document]), session)

    summary = DocumentSummary.model_validate(outcome)
    assert summary.object_count == 1
    assert document.Objects.iteration_count == 0


def test_label_rename_preserves_document_id_and_mints_new_snapshot() -> None:
    document = _Document(label="Before")
    session = _session()
    first = DocumentSummary.model_validate(_inspect(_FakeFreeCAD([document]), session))
    document.Label = "After"
    second = DocumentSummary.model_validate(_inspect(_FakeFreeCAD([document]), session))

    assert first.document_id == second.document_id
    assert first.snapshot_id != second.snapshot_id
    assert second.label == "After"


def test_modified_state_unavailable_fails_closed_after_two_attempts() -> None:
    document = _ModifiedUnavailableDocument()
    freecad = _FakeFreeCAD([document], [document])
    session = _session()

    error = _error(_inspect(freecad, session))

    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "modified_state_unavailable"
    assert freecad.active_document_calls == 2
    assert session.issued_id_count == 1


def test_field_exception_is_sanitized_and_mints_no_document_or_snapshot_id() -> None:
    document = _BrokenNameDocument()
    session = _session()
    outcome = _inspect(_FakeFreeCAD([document], [document]), session)

    error = _error(outcome)
    assert error.message_code == "document_field_read_failed"
    assert "private" not in str(outcome).lower()
    assert "token" not in str(outcome).lower()
    assert session.issued_id_count == 1


def test_document_close_mid_capture_returns_document_closed_after_one_retry() -> None:
    document = _Document()
    session = _session()
    freecad = _FakeFreeCAD([document, None, None], [])

    error = _error(_inspect(freecad, session))

    assert error.code == InspectionErrorCode.DOCUMENT_CLOSED
    assert freecad.active_document_calls == 3
    assert session.issued_id_count == 1


def test_first_document_switch_is_discarded_and_second_stable_document_wins() -> None:
    first = _Document(name="First", label="First")
    second = _Document(name="Second", label="Second")
    session = _session()
    freecad = _FakeFreeCAD([first, second, second, second], [second])

    summary = DocumentSummary.model_validate(_inspect(freecad, session))

    assert summary.internal_name == "Second"
    assert session.document_entry_count == 1
    assert session.issued_id_count == 3


def test_first_scalar_instability_can_retry_once_and_succeed() -> None:
    document = _DynamicLabelDocument(["A", "B", "B", "B"])
    session = _session()
    freecad = _FakeFreeCAD([document], [document])

    summary = DocumentSummary.model_validate(_inspect(freecad, session))

    assert summary.label == "B"
    assert freecad.active_document_calls == 4
    assert session.issued_id_count == 3


def test_two_unstable_attempts_fail_closed_without_document_or_snapshot_ids() -> None:
    document = _DynamicLabelDocument(["A", "B", "C", "D"])
    session = _session()
    freecad = _FakeFreeCAD([document], [document])

    error = _error(_inspect(freecad, session))

    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "document_snapshot_unstable"
    assert freecad.active_document_calls == 4
    assert session.issued_id_count == 1


def test_object_count_change_retries_once_then_fails_closed() -> None:
    document = _Document()
    document.Objects = _DynamicLengthObjects([0, 1, 2, 3])
    session = _session()

    error = _error(_inspect(_FakeFreeCAD([document], [document]), session))

    assert error.message_code == "document_snapshot_unstable"
    assert session.issued_id_count == 1
    assert document.Objects.iteration_count == 0


def test_two_active_document_switches_fail_closed_without_ids() -> None:
    first = _Document(name="First")
    second = _Document(name="Second")
    session = _session()
    freecad = _FakeFreeCAD([first, second, first, second], [first, second])

    error = _error(_inspect(freecad, session))

    assert error.message_code == "active_document_changed"
    assert session.issued_id_count == 1


def test_unsafe_label_maps_to_schema_validation_failure_without_leakage() -> None:
    document = _Document(label=r"C:\Users\USER\private.FCStd")
    session = _session()
    outcome = _inspect(_FakeFreeCAD([document], [document]), session)

    error = _error(outcome)
    assert error.message_code == "schema_validation_failed"
    assert "users" not in str(outcome).lower()
    assert session.issued_id_count == 1


def test_repeated_100_inspections_keep_document_id_and_refresh_snapshot_id() -> None:
    document = _Document(label="Repeated")
    session = _session()
    summaries = [
        DocumentSummary.model_validate(_inspect(_FakeFreeCAD([document]), session, f"req-{i}"))
        for i in range(100)
    ]

    assert len({str(summary.document_id) for summary in summaries}) == 1
    assert len({str(summary.snapshot_id) for summary in summaries}) == 100
    assert session.document_entry_count == 1


def test_cleared_generation_fails_before_reading_freecad_state() -> None:
    document = _Document()
    freecad = _FakeFreeCAD([document], [document])
    session = _session()
    session.clear()

    error = _error(_inspect(freecad, session))

    assert error.message_code == "identity_session_unavailable"
    assert freecad.active_document_calls == 0


def test_terminal_getter_failure_overrides_discarded_attempt_disappearance() -> None:
    first = _Document(name="First")
    broken = _BrokenNameDocument(name="Second")
    session = _session()
    freecad = _FakeFreeCAD([first, None, broken, broken], [broken])

    error = _error(_inspect(freecad, session))

    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "document_field_read_failed"
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0


def test_terminal_instability_overrides_discarded_attempt_disappearance() -> None:
    first = _Document(name="First")
    unstable = _DynamicLabelDocument(["A", "B"])
    session = _session()
    freecad = _FakeFreeCAD([first, None, unstable, unstable], [unstable])

    error = _error(_inspect(freecad, session))

    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "document_snapshot_unstable"
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0


def test_identity_random_failure_maps_to_sanitized_domain_error() -> None:
    document = _Document()
    session = _session(_RaisingByteSource())

    outcome = _inspect(_FakeFreeCAD([document], [document]), session)
    error = _error(outcome)

    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "identity_generation_failed"
    assert "private" not in str(outcome).lower()
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0


def test_unavailable_lifecycle_maps_to_sanitized_domain_error() -> None:
    tracker = DocumentLifecycleTracker()
    session = IdentitySession(
        lifecycle_tracker=tracker,
        random_bytes=_ByteSource(),
    )
    document = _Document()

    outcome = _inspect(_FakeFreeCAD([document], [document]), session)
    error = _error(outcome)

    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "identity_lifecycle_unavailable"
    assert session.issued_id_count == 1
    assert session.document_entry_count == 0
    assert tracker.record_count == 0
