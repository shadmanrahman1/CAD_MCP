"""Bounded GUI-thread targeted property inspection for one opaque object ID."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from opencad_protocol.inspection import clean_bounded_text, clean_type_id
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionResultEnvelope,
    inspection_error,
)
from opencad_protocol.limits import MAX_INTERNAL_NAME_LENGTH, MAX_LABEL_LENGTH
from opencad_protocol.object_inspection import (
    ObjectInspectionCapability,
    TargetedObjectInspection,
    TypedPropertyEntry,
)
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.validation import ProtocolValidationError

try:
    from .document_lifecycle import DocumentLifecycleError, DocumentLifecycleTracker
    from .gui_dispatcher import PreparedDispatchResult
    from .identity_session import IdentitySession, IdentitySessionError, PreparedObjectBatch
    from .response_encoding import encode_response_line
    from .typed_property_registry import (
        ObjectTypeDescriptor,
        PropertyReadError,
        get_object_type_descriptor,
    )
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from document_lifecycle import (  # type: ignore
        DocumentLifecycleError,
        DocumentLifecycleTracker,
    )
    from gui_dispatcher import PreparedDispatchResult  # type: ignore
    from identity_session import (  # type: ignore
        IdentitySession,
        IdentitySessionError,
        PreparedObjectBatch,
    )
    from response_encoding import encode_response_line  # type: ignore
    from typed_property_registry import (  # type: ignore
        ObjectTypeDescriptor,
        PropertyReadError,
        get_object_type_descriptor,
    )


@dataclass(frozen=True)
class _CapturedObject:
    internal_name: str
    label: str
    type_id: str
    descriptor: ObjectTypeDescriptor
    properties: tuple[TypedPropertyEntry, ...]


class _TargetedFailure(RuntimeError):
    def __init__(self, message_code: str) -> None:
        self.message_code = message_code
        super().__init__(message_code)


def create_object_inspect_operation(
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
) -> Callable[[Any], dict[str, Any] | PreparedDispatchResult]:
    """Bind targeted inspection to one generation-owned GUI operation."""

    def operation(request: Any) -> dict[str, Any] | PreparedDispatchResult:
        return _inspect_object(
            freecad_module=freecad_module,
            identity_session=identity_session,
            lifecycle_tracker=lifecycle_tracker,
            object_id=request.payload["object_id"],
            request_id=request.request_id,
            prepare_result=True,
        )

    return operation


def inspect_object(
    *,
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    object_id: Any,
    request_id: str,
) -> dict[str, Any]:
    """Run synchronously and commit only the stable one-object snapshot."""

    outcome = _inspect_object(
        freecad_module=freecad_module,
        identity_session=identity_session,
        lifecycle_tracker=lifecycle_tracker,
        object_id=object_id,
        request_id=request_id,
        prepare_result=False,
    )
    if not isinstance(outcome, PreparedDispatchResult):
        return outcome
    change = outcome.state_change
    if change.coordinator.replace_if_current(change.base_state, change.next_state):
        change.release_after_commit()
        return outcome.result
    change.discard()
    return outcome.conflict_result


def _inspect_object(
    *,
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    object_id: Any,
    request_id: str,
    prepare_result: bool,
) -> dict[str, Any] | PreparedDispatchResult:
    try:
        identity_session.assert_owner_thread()
        lifecycle_tracker.assert_owner_thread()
    except (IdentitySessionError, DocumentLifecycleError):
        return _failure_payload(request_id, "identity_thread_violation")
    active_document = getattr(freecad_module, "activeDocument", None)
    if not callable(active_document):
        return _failure_payload(request_id, "object_property_snapshot_unstable")

    for _attempt in range(2):
        prepared_batch: PreparedObjectBatch | None = None
        try:
            document = active_document()
        except Exception:
            continue
        if document is None:
            return _error_payload(
                request_id,
                InspectionErrorCode.NO_ACTIVE_DOCUMENT,
                "no_active_document",
            )
        try:
            first = identity_session.resolve_object_id(object_id, document)
        except (IdentitySessionError, ProtocolValidationError):
            return _error_payload(
                request_id,
                InspectionErrorCode.STALE_OBJECT_ID,
                "stale_object_id",
            )
        try:
            first_capture = _read_capture(first.object_proxy)
        except _TargetedFailure as exc:
            return _failure_payload(request_id, exc.message_code)

        try:
            if active_document() is not document:
                continue
            second = identity_session.resolve_object_id(object_id, document)
            second_capture = _read_capture(second.object_proxy)
        except IdentitySessionError:
            return _error_payload(
                request_id,
                InspectionErrorCode.STALE_OBJECT_ID,
                "stale_object_id",
            )
        except (_TargetedFailure, Exception):
            continue
        if (
            second.object_proxy is not first.object_proxy
            or second.document is not first.document
            or second.base_state is not first.base_state
            or second_capture != first_capture
        ):
            continue

        try:
            prepared_batch = identity_session.prepare_object_snapshot(
                document,
                second.document_lifecycle,
                (
                    (
                        second.object_proxy,
                        second.object_lifecycle,
                        second.internal_name,
                    ),
                ),
                _read_live_documents(freecad_module),
            )
            if (
                len(prepared_batch.objects) != 1
                or prepared_batch.objects[0].object_id != second.object_id
            ):
                raise _TargetedFailure("object_property_snapshot_unstable")
            prepared = _prepare_result(
                request_id=request_id,
                capture=first_capture,
                identity_batch=prepared_batch,
            )
            if not _capture_is_current(
                active_document=active_document,
                identity_session=identity_session,
                lifecycle_tracker=lifecycle_tracker,
                resolved=second,
                capture=first_capture,
                prepared_batch=prepared_batch,
            ):
                prepared.state_change.discard()
                continue
        except IdentitySessionError as exc:
            _discard_batch(prepared_batch)
            if exc.message_code == "stale_object_id":
                return _error_payload(
                    request_id,
                    InspectionErrorCode.STALE_OBJECT_ID,
                    "stale_object_id",
                )
            continue
        except _TargetedFailure as exc:
            _discard_batch(prepared_batch)
            if exc.message_code == "response_size_limit_exceeded":
                return _error_payload(
                    request_id,
                    InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
                    exc.message_code,
                )
            continue
        except ProtocolValidationError:
            _discard_batch(prepared_batch)
            return _failure_payload(request_id, "schema_validation_failed")

        if prepare_result:
            return prepared
        change = prepared.state_change
        if change.coordinator.replace_if_current(change.base_state, change.next_state):
            change.release_after_commit()
            return prepared.result
        change.discard()
        return prepared.conflict_result

    return _failure_payload(request_id, "object_property_snapshot_unstable")


def _read_capture(object_proxy: Any) -> _CapturedObject:
    try:
        internal_name = clean_bounded_text(
            object_proxy.Name,
            "internal_name",
            max_length=MAX_INTERNAL_NAME_LENGTH,
        )
        label = clean_bounded_text(
            object_proxy.Label,
            "label",
            max_length=MAX_LABEL_LENGTH,
        )
        type_id = clean_type_id(object_proxy.TypeId)
    except Exception as exc:
        raise _TargetedFailure("property_value_rejected") from exc
    descriptor = get_object_type_descriptor(type_id)
    if descriptor is None:
        raise _TargetedFailure("unsupported_object_type")
    entries: list[TypedPropertyEntry] = []
    for property_descriptor in descriptor.properties:
        try:
            value = property_descriptor.read_value(object_proxy)
        except PropertyReadError as exc:
            raise _TargetedFailure(_property_failure_code(exc.reason)) from exc
        entries.append(
            TypedPropertyEntry(
                property_id=property_descriptor.property_id,
                label=property_descriptor.label,
                group=property_descriptor.group,  # type: ignore[arg-type]
                value=value,
            )
        )
    return _CapturedObject(
        internal_name=internal_name,
        label=label,
        type_id=type_id,
        descriptor=descriptor,
        properties=tuple(entries),
    )


def _property_failure_code(reason: str) -> str:
    if reason == "property_absent":
        return "required_property_unavailable"
    if reason in {"property_type_mismatch", "property_type_probe_failed"}:
        return "property_type_mismatch"
    return "property_value_rejected"


def _prepare_result(
    *,
    request_id: str,
    capture: _CapturedObject,
    identity_batch: PreparedObjectBatch,
) -> PreparedDispatchResult:
    groups = tuple(sorted({item.group for item in capture.properties}))
    inspection = TargetedObjectInspection(
        document_id=identity_batch.document_id,
        object_id=identity_batch.objects[0].object_id,
        snapshot_id=identity_batch.snapshot_id,
        identity_session_id=identity_batch.identity_session_id,
        internal_name=capture.internal_name,
        label=capture.label,
        type_id=capture.type_id,
        capability=ObjectInspectionCapability(
            classification=capture.descriptor.classification,
            supported_groups=groups,  # type: ignore[arg-type]
            property_count=len(capture.properties),
        ),
        properties=capture.properties,
    )
    envelope = InspectionResultEnvelope(
        request_id=request_id,
        ok=True,
        result=inspection.model_dump(mode="json"),
        error=None,
    )
    encoded = encode_response_line(envelope)
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise _TargetedFailure("response_size_limit_exceeded")
    change = identity_batch.select_prefix(1)
    conflict_envelope = InspectionResultEnvelope(
        request_id=request_id,
        ok=False,
        result=None,
        error=inspection_error(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "identity_generation_failed",
        ),
    )
    result = envelope.model_dump(mode="json")["result"]
    conflict = conflict_envelope.model_dump(mode="json")["error"]
    if not isinstance(result, dict) or not isinstance(conflict, dict):
        change.discard()
        raise ProtocolValidationError("targeted result serialization failed")
    return PreparedDispatchResult(
        result=result,
        encoded_line=encoded,
        conflict_result=conflict,
        conflict_encoded_line=encode_response_line(conflict_envelope),
        state_change=change,
    )


def _capture_is_current(
    *,
    active_document: Callable[[], Any],
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    resolved: Any,
    capture: _CapturedObject,
    prepared_batch: PreparedObjectBatch,
) -> bool:
    if prepared_batch.base_state is not lifecycle_tracker.coordinator.state:
        return False
    try:
        if active_document() is not resolved.document:
            return False
        current = identity_session.resolve_object_id(resolved.object_id, resolved.document)
        if current.base_state is not resolved.base_state:
            return False
        if current.object_proxy is not resolved.object_proxy:
            return False
        return _read_capture(current.object_proxy) == capture
    except Exception:
        return False


def _read_live_documents(freecad_module: Any) -> Sequence[Any]:
    list_documents = getattr(freecad_module, "listDocuments", None)
    if not callable(list_documents):
        raise IdentitySessionError("document_not_live")
    try:
        documents = list_documents()
    except Exception as exc:
        raise IdentitySessionError("document_not_live") from exc
    if not isinstance(documents, Mapping):
        raise IdentitySessionError("document_not_live")
    return tuple(documents.values())


def _discard_batch(batch: PreparedObjectBatch | None) -> None:
    if batch is not None:
        batch.select_prefix(0).discard()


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
    envelope = InspectionResultEnvelope(
        request_id=request_id,
        ok=False,
        result=None,
        error=inspection_error(code, message_code),
    )
    dumped = envelope.model_dump(mode="json")["error"]
    if not isinstance(dumped, dict):
        raise ProtocolValidationError("targeted inspection error serialization failed")
    return dumped
