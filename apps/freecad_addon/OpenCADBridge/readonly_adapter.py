"""Narrow GUI-thread-only active-document inspection adapter."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from opencad_protocol.inspection import (
    DocumentSummary,
    RecomputeStatus,
    RecomputeSummary,
    clean_bounded_text,
)
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionResultEnvelope,
    inspection_error,
)
from opencad_protocol.limits import (
    MAX_DOCUMENT_OBJECT_COUNT,
    MAX_INTERNAL_NAME_LENGTH,
    MAX_LABEL_LENGTH,
)
from opencad_protocol.validation import ProtocolValidationError

try:
    from .identity_session import IdentitySession, IdentitySessionError
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from identity_session import IdentitySession, IdentitySessionError  # type: ignore


@dataclass(frozen=True)
class _CapturedScalars:
    internal_name: str
    label: str
    object_count: int
    is_modified: bool


class _CaptureFailure(RuntimeError):
    def __init__(self, message_code: str) -> None:
        super().__init__(message_code)
        self.message_code = message_code


def create_document_get_active_operation(
    freecad_module: Any,
    identity_session: IdentitySession,
    modified_state_reader: Callable[[Any], bool] | None = None,
) -> Callable[[Any], dict[str, Any]]:
    """Bind the active-document operation to one runtime identity generation."""

    def operation(request: Any) -> dict[str, Any]:
        return inspect_active_document(
            freecad_module=freecad_module,
            identity_session=identity_session,
            request_id=request.request_id,
            modified_state_reader=modified_state_reader,
        )

    return operation


def inspect_active_document(
    *,
    freecad_module: Any,
    identity_session: IdentitySession,
    request_id: str,
    modified_state_reader: Callable[[Any], bool] | None = None,
) -> dict[str, Any]:
    """Capture one stable active-document summary in at most two attempts."""

    try:
        identity_session.assert_owner_thread()
    except IdentitySessionError as exc:
        return _failure_payload(request_id, exc.message_code)

    active_document = getattr(freecad_module, "activeDocument", None)
    if not callable(active_document):
        return _failure_payload(request_id, "active_document_api_unavailable")

    observed_live_document = False
    last_failure_code = "document_snapshot_unstable"

    for _attempt in range(2):
        if not identity_session.is_active:
            return _failure_payload(request_id, "identity_session_unavailable")

        try:
            first_document = active_document()
        except Exception:
            last_failure_code = "active_document_read_failed"
            continue

        if first_document is None:
            if observed_live_document:
                return _error_payload(
                    request_id,
                    InspectionErrorCode.DOCUMENT_CLOSED,
                    "document_closed",
                )
            return _error_payload(
                request_id,
                InspectionErrorCode.NO_ACTIVE_DOCUMENT,
                "no_active_document",
            )

        observed_live_document = True
        try:
            lifecycle = identity_session.probe_live_document(first_document)
        except IdentitySessionError as exc:
            return _failure_payload(request_id, exc.message_code)

        try:
            first_scalars = _read_required_scalars(
                first_document,
                modified_state_reader,
            )
        except _CaptureFailure as exc:
            last_failure_code = exc.message_code
            continue

        try:
            second_document = active_document()
        except Exception:
            last_failure_code = "active_document_read_failed"
            continue

        if second_document is None:
            last_failure_code = "document_closed"
            continue
        if second_document is not first_document or lifecycle.document_ref() is not second_document:
            last_failure_code = "active_document_changed"
            continue

        try:
            second_scalars = _read_required_scalars(
                second_document,
                modified_state_reader,
            )
        except _CaptureFailure as exc:
            last_failure_code = exc.message_code
            continue
        if second_scalars != first_scalars:
            last_failure_code = "document_snapshot_unstable"
            continue
        if not identity_session.is_active:
            return _failure_payload(request_id, "identity_session_unavailable")

        try:
            live_documents = _read_live_documents(freecad_module)
        except _CaptureFailure as exc:
            last_failure_code = exc.message_code
            continue
        if not any(item is first_document for item in live_documents):
            last_failure_code = "document_closed"
            continue

        try:
            document_id, snapshot_id = identity_session.resolve_document_snapshot(
                first_document,
                live_documents,
            )
            summary = DocumentSummary(
                document_id=document_id,
                snapshot_id=snapshot_id,
                identity_session_id=identity_session.identity_session_id,
                internal_name=first_scalars.internal_name,
                label=first_scalars.label,
                is_active=True,
                object_count=first_scalars.object_count,
                is_modified=first_scalars.is_modified,
                recompute_status=_unknown_recompute_summary(),
            )
            envelope = InspectionResultEnvelope(
                request_id=request_id,
                ok=True,
                result=summary.model_dump(mode="json"),
                error=None,
            )
        except IdentitySessionError as exc:
            if exc.message_code == "document_not_live":
                last_failure_code = "document_closed"
                continue
            return _failure_payload(request_id, exc.message_code)
        except ProtocolValidationError:
            return _failure_payload(request_id, "schema_validation_failed")

        result = envelope.model_dump(mode="json")["result"]
        if not isinstance(result, dict):
            return _failure_payload(request_id, "schema_validation_failed")
        return result

    if last_failure_code == "document_closed":
        return _error_payload(
            request_id,
            InspectionErrorCode.DOCUMENT_CLOSED,
            "document_closed",
        )
    return _failure_payload(request_id, last_failure_code)


def _read_required_scalars(
    document: Any,
    modified_state_reader: Callable[[Any], bool] | None,
) -> _CapturedScalars:
    try:
        internal_name = document.Name
        label = document.Label
        objects = document.Objects
        object_count = len(objects)
    except Exception as exc:
        raise _CaptureFailure("document_field_read_failed") from exc

    try:
        if modified_state_reader is None:
            modified_getter = getattr(document, "isModified", None)
            if not callable(modified_getter):
                raise _CaptureFailure("modified_state_unavailable")
            is_modified = modified_getter()
        else:
            is_modified = modified_state_reader(document)
    except _CaptureFailure:
        raise
    except Exception as exc:
        raise _CaptureFailure("modified_state_read_failed") from exc
    if not isinstance(is_modified, bool):
        raise _CaptureFailure("modified_state_unavailable")
    if not isinstance(object_count, int) or isinstance(object_count, bool):
        raise _CaptureFailure("object_count_unavailable")
    if not 0 <= object_count <= MAX_DOCUMENT_OBJECT_COUNT:
        raise _CaptureFailure("object_count_out_of_bounds")

    try:
        cleaned_internal_name = clean_bounded_text(
            internal_name,
            "internal_name",
            max_length=MAX_INTERNAL_NAME_LENGTH,
        )
        cleaned_label = clean_bounded_text(
            label,
            "label",
            max_length=MAX_LABEL_LENGTH,
        )
    except ProtocolValidationError as exc:
        raise _CaptureFailure("schema_validation_failed") from exc

    return _CapturedScalars(
        internal_name=cleaned_internal_name,
        label=cleaned_label,
        object_count=object_count,
        is_modified=is_modified,
    )


def _read_live_documents(freecad_module: Any) -> Sequence[Any]:
    list_documents = getattr(freecad_module, "listDocuments", None)
    if not callable(list_documents):
        raise _CaptureFailure("live_document_set_unavailable")
    try:
        documents = list_documents()
    except Exception as exc:
        raise _CaptureFailure("live_document_set_unavailable") from exc
    if not isinstance(documents, Mapping):
        raise _CaptureFailure("live_document_set_unavailable")
    return tuple(documents.values())


def _unknown_recompute_summary() -> RecomputeSummary:
    return RecomputeSummary(
        status=RecomputeStatus.UNKNOWN,
        failed_object_ids=(),
        pending_object_ids=(),
        message_code="RECOMPUTE_STATUS_UNAVAILABLE",
    )


def _failure_payload(request_id: str, message_code: str) -> dict[str, Any]:
    return _error_payload(
        request_id,
        InspectionErrorCode.FREECAD_INSPECTION_FAILED,
        message_code,
    )


def _error_payload(
    request_id: str,
    code: InspectionErrorCode,
    message_code: str,
) -> dict[str, Any]:
    error = inspection_error(code, message_code)
    envelope = InspectionResultEnvelope(
        request_id=request_id,
        ok=False,
        result=None,
        error=error,
    )
    dumped = envelope.model_dump(mode="json")["error"]
    if not isinstance(dumped, dict):
        raise ProtocolValidationError("inspection error could not be serialized")
    return dumped
