"""Bounded GUI-thread-only active-document object summary inspection."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from opencad_protocol.inspection import (
    ObjectStatus,
    ObjectSummary,
    PageMetadata,
    TruncationMetadata,
    VisibilityStatus,
    clean_bounded_text,
    clean_type_id,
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
    MAX_OBJECTS_PER_RESPONSE,
)
from opencad_protocol.object_listing import ObjectSummaryCollection
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.validation import ProtocolValidationError

try:
    from .document_lifecycle import DocumentLifecycleError, DocumentLifecycleTracker
    from .gui_dispatcher import PreparedDispatchResult
    from .identity_session import (
        IdentitySession,
        IdentitySessionError,
        PreparedObjectBatch,
    )
    from .response_encoding import encode_response_line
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


@dataclass(frozen=True)
class _DocumentScalars:
    internal_name: str
    label: str
    is_modified: bool


@dataclass(frozen=True)
class _ObjectScalars:
    internal_name: str
    label: str
    type_id: str
    visibility: VisibilityStatus


class _ListingFailure(RuntimeError):
    def __init__(self, message_code: str) -> None:
        super().__init__(message_code)
        self.message_code = message_code


def create_document_list_objects_operation(
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    modified_state_reader: Callable[[Any], bool] | None = None,
) -> Callable[[Any], dict[str, Any] | PreparedDispatchResult]:
    """Bind object listing to one immutable bridge generation."""

    def operation(request: Any) -> dict[str, Any] | PreparedDispatchResult:
        return _inspect_active_document_objects(
            freecad_module=freecad_module,
            identity_session=identity_session,
            lifecycle_tracker=lifecycle_tracker,
            request_id=request.request_id,
            modified_state_reader=modified_state_reader,
            prepare_result=True,
        )

    return operation


def inspect_active_document_objects(
    *,
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    request_id: str,
    modified_state_reader: Callable[[Any], bool] | None = None,
) -> dict[str, Any]:
    """Run the adapter directly and synchronously commit a successful batch."""

    outcome = _inspect_active_document_objects(
        freecad_module=freecad_module,
        identity_session=identity_session,
        lifecycle_tracker=lifecycle_tracker,
        request_id=request_id,
        modified_state_reader=modified_state_reader,
        prepare_result=False,
    )
    if isinstance(outcome, PreparedDispatchResult):
        change = outcome.state_change
        committed = change.coordinator.replace_if_current(
            change.base_state,
            change.next_state,
        )
        if committed:
            change.release_after_commit()
            return outcome.result
        change.discard()
        return outcome.conflict_result
    return outcome


def _inspect_active_document_objects(
    *,
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    request_id: str,
    modified_state_reader: Callable[[Any], bool] | None,
    prepare_result: bool,
) -> dict[str, Any] | PreparedDispatchResult:
    try:
        identity_session.assert_owner_thread()
        lifecycle_tracker.assert_owner_thread()
    except (IdentitySessionError, DocumentLifecycleError):
        return _failure_payload(request_id, "identity_thread_violation")
    if not lifecycle_tracker.is_object_available:
        return _failure_payload(request_id, "object_lifecycle_unavailable")

    active_document = getattr(freecad_module, "activeDocument", None)
    if not callable(active_document):
        return _failure_payload(request_id, "active_document_changed")

    observed_document = False
    last_failure = "object_collection_unstable"
    for _attempt in range(2):
        first_handles: tuple[Any, ...] = ()
        prepared_batch: PreparedObjectBatch | None = None
        try:
            first_document = active_document()
        except Exception:
            last_failure = "active_document_changed"
            continue
        if first_document is None:
            if observed_document:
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
        observed_document = True

        try:
            document_lifecycle = identity_session.probe_live_document(first_document)
            first_document_scalars = _read_document_scalars(
                first_document,
                modified_state_reader,
            )
            first_collection = cast(Any, first_document).Objects
            first_total = _bounded_collection_length(first_collection)
            if first_total > MAX_DOCUMENT_OBJECT_COUNT:
                return _error_payload(
                    request_id,
                    InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
                    "document_object_count_limit_exceeded",
                )
            candidate_count = min(first_total, MAX_OBJECTS_PER_RESPONSE)
            first_prefix = _indexed_prefix(first_collection, candidate_count)
            first_handles = tuple(
                lifecycle_tracker.probe_object(
                    first_document,
                    document_lifecycle,
                    object_proxy,
                )
                for object_proxy in first_prefix
            )
            first_scalars = tuple(_read_object_scalars(item) for item in first_prefix)
        except DocumentLifecycleError:
            _discard_handles(locals().get("first_handles", ()))
            return _failure_payload(request_id, "object_lifecycle_unavailable")
        except IdentitySessionError as exc:
            _discard_handles(locals().get("first_handles", ()))
            return _failure_payload(request_id, exc.message_code)
        except _ListingFailure as exc:
            _discard_handles(locals().get("first_handles", ()))
            last_failure = exc.message_code
            continue

        try:
            second_document = active_document()
        except Exception:
            _discard_handles(first_handles)
            last_failure = "active_document_changed"
            continue
        if second_document is None:
            _discard_handles(first_handles)
            last_failure = "document_closed"
            continue
        if (
            second_document is not first_document
            or document_lifecycle.document_ref() is not second_document
        ):
            _discard_handles(first_handles)
            last_failure = "active_document_changed"
            continue

        try:
            second_document_scalars = _read_document_scalars(
                second_document,
                modified_state_reader,
            )
            second_collection = cast(Any, first_document).Objects
            second_total = _bounded_collection_length(second_collection)
            second_prefix = _indexed_prefix(second_collection, candidate_count)
            second_scalars = tuple(_read_object_scalars(item) for item in second_prefix)
        except _ListingFailure as exc:
            _discard_handles(first_handles)
            last_failure = exc.message_code
            continue

        if second_document_scalars != first_document_scalars:
            _discard_handles(first_handles)
            last_failure = "object_collection_unstable"
            continue
        if second_total != first_total or len(second_prefix) != len(first_prefix):
            _discard_handles(first_handles)
            last_failure = "object_collection_unstable"
            continue
        pairs = zip(first_prefix, second_prefix, strict=False)
        if any(first is not second for first, second in pairs):
            _discard_handles(first_handles)
            last_failure = "object_collection_unstable"
            continue
        if second_scalars != first_scalars:
            _discard_handles(first_handles)
            last_failure = "object_summary_unstable"
            continue
        if not all(
            lifecycle_tracker.object_is_current(
                first_document,
                object_proxy,
                handle,
            )
            for object_proxy, handle in zip(first_prefix, first_handles, strict=False)
        ):
            _discard_handles(first_handles)
            return _failure_payload(request_id, "object_lifecycle_unavailable")

        try:
            live_documents = _read_live_documents(freecad_module)
            prepared_batch = identity_session.prepare_object_snapshot(
                first_document,
                document_lifecycle,
                tuple(
                    (object_proxy, handle, scalars.internal_name)
                    for object_proxy, handle, scalars in zip(
                        first_prefix,
                        first_handles,
                        first_scalars,
                        strict=False,
                    )
                ),
                live_documents,
            )
            prepared = _prepare_largest_response(
                request_id=request_id,
                total_object_count=first_total,
                scalars=first_scalars,
                identity_batch=prepared_batch,
            )
            final_failure = _revalidate_prepared_capture(
                active_document=active_document,
                document=first_document,
                document_scalars=first_document_scalars,
                current_collection=second_collection,
                total_object_count=first_total,
                document_lifecycle=document_lifecycle,
                object_proxies=first_prefix,
                object_handles=first_handles,
                object_scalars=first_scalars,
                lifecycle_tracker=lifecycle_tracker,
                prepared_batch=prepared_batch,
                modified_state_reader=modified_state_reader,
            )
            if final_failure is not None:
                prepared.state_change.discard()
                last_failure = final_failure
                continue
        except IdentitySessionError as exc:
            _discard_handles(first_handles)
            if exc.message_code == "document_not_live":
                last_failure = "document_closed"
                continue
            return _failure_payload(request_id, exc.message_code)
        except _ListingFailure as exc:
            _discard_batch(prepared_batch)
            return _error_payload(
                request_id,
                InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
                exc.message_code,
            )
        except ProtocolValidationError:
            _discard_batch(prepared_batch)
            return _failure_payload(request_id, "schema_validation_failed")

        if prepare_result:
            return prepared
        change = prepared.state_change
        committed = change.coordinator.replace_if_current(
            change.base_state,
            change.next_state,
        )
        if committed:
            change.release_after_commit()
            return prepared.result
        change.discard()
        return prepared.conflict_result

    if last_failure == "document_closed":
        return _error_payload(
            request_id,
            InspectionErrorCode.DOCUMENT_CLOSED,
            "document_closed",
        )
    return _failure_payload(request_id, last_failure)


def _prepare_largest_response(
    *,
    request_id: str,
    total_object_count: int,
    scalars: tuple[_ObjectScalars, ...],
    identity_batch: PreparedObjectBatch,
) -> PreparedDispatchResult:
    max_count = len(scalars)
    candidate_counts: list[int] = []
    if total_object_count == 0:
        candidate_counts.append(0)
    else:
        low = 1
        high = max_count
        while low <= high:
            middle = (low + high) // 2
            candidate_counts.append(middle)
            collection = _build_collection(
                total_object_count=total_object_count,
                scalars=scalars[:middle],
                identity_batch=identity_batch,
            )
            probe_envelope = InspectionResultEnvelope(
                request_id=request_id,
                ok=True,
                result=collection.model_dump(mode="json"),
                error=None,
            )
            if len(encode_response_line(probe_envelope)) <= MAX_PAYLOAD_BYTES:
                low = middle + 1
            else:
                high = middle - 1
        candidate_counts = [high] if high >= 1 else []

    for count in candidate_counts:
        collection = _build_collection(
            total_object_count=total_object_count,
            scalars=scalars[:count],
            identity_batch=identity_batch,
        )
        envelope = InspectionResultEnvelope(
            request_id=request_id,
            ok=True,
            result=collection.model_dump(mode="json"),
            error=None,
        )
        encoded = encode_response_line(envelope)
        if len(encoded) > MAX_PAYLOAD_BYTES:
            continue
        change = identity_batch.select_prefix(count)
        conflict_error = inspection_error(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "identity_generation_failed",
        )
        conflict_envelope = InspectionResultEnvelope(
            request_id=request_id,
            ok=False,
            result=None,
            error=conflict_error,
        )
        result = envelope.model_dump(mode="json")["result"]
        conflict_result = conflict_envelope.model_dump(mode="json")["error"]
        if not isinstance(result, dict) or not isinstance(conflict_result, dict):
            change.discard()
            raise ProtocolValidationError("inspection result serialization failed")
        return PreparedDispatchResult(
            result=result,
            encoded_line=encoded,
            conflict_result=conflict_result,
            conflict_encoded_line=encode_response_line(conflict_envelope),
            state_change=change,
        )
    raise _ListingFailure("response_size_limit_exceeded")


def _revalidate_prepared_capture(
    *,
    active_document: Callable[[], Any],
    document: Any,
    document_scalars: _DocumentScalars,
    current_collection: Any,
    total_object_count: int,
    document_lifecycle: Any,
    object_proxies: tuple[Any, ...],
    object_handles: tuple[Any, ...],
    object_scalars: tuple[_ObjectScalars, ...],
    lifecycle_tracker: DocumentLifecycleTracker,
    prepared_batch: PreparedObjectBatch,
    modified_state_reader: Callable[[Any], bool] | None,
) -> str | None:
    if prepared_batch.base_state is not lifecycle_tracker.coordinator.state:
        return "object_lifecycle_unavailable"
    try:
        current_document = active_document()
    except Exception:
        return "active_document_changed"
    if current_document is None:
        return "document_closed"
    if current_document is not document or document_lifecycle.document_ref() is not document:
        return "active_document_changed"
    try:
        if _read_document_scalars(document, modified_state_reader) != document_scalars:
            return "object_collection_unstable"
        if _bounded_collection_length(current_collection) != total_object_count:
            return "object_collection_unstable"
        current_scalars = tuple(
            _read_object_scalars(object_proxy) for object_proxy in object_proxies
        )
    except _ListingFailure:
        return "object_field_read_failed"
    if current_scalars != object_scalars:
        return "object_summary_unstable"
    if not all(
        _is_current_document_member(document, object_proxy, scalars.internal_name)
        for object_proxy, scalars in zip(
            object_proxies,
            object_scalars,
            strict=True,
        )
    ):
        return "object_collection_unstable"
    if not all(
        lifecycle_tracker.object_is_current(document, object_proxy, handle)
        for object_proxy, handle in zip(
            object_proxies,
            object_handles,
            strict=True,
        )
    ):
        return "object_lifecycle_unavailable"
    return None


def _is_current_document_member(
    document: Any,
    object_proxy: Any,
    internal_name: str,
) -> bool:
    try:
        if object_proxy.Document is not document:
            return False
        get_object = getattr(document, "getObject", None)
        if not callable(get_object):
            return False
        return get_object(internal_name) is object_proxy
    except Exception:
        return False


def _build_collection(
    *,
    total_object_count: int,
    scalars: tuple[_ObjectScalars, ...],
    identity_batch: PreparedObjectBatch,
) -> ObjectSummaryCollection:
    count = len(scalars)
    summaries = tuple(
        ObjectSummary(
            object_id=identity.object_id,
            document_id=identity_batch.document_id,
            snapshot_id=identity_batch.snapshot_id,
            internal_name=fields.internal_name,
            label=fields.label,
            type_id=fields.type_id,
            visibility=fields.visibility,
            has_shape=None,
            status=ObjectStatus.UNKNOWN,
            parent_ids=(),
            child_ids=(),
            dependency_ids=(),
            dependent_ids=(),
            property_categories=(),
        )
        for identity, fields in zip(identity_batch.objects[:count], scalars, strict=False)
    )
    omitted = total_object_count - count
    truncated = omitted > 0
    return ObjectSummaryCollection(
        document_id=identity_batch.document_id,
        snapshot_id=identity_batch.snapshot_id,
        identity_session_id=identity_batch.identity_session_id,
        total_object_count=total_object_count,
        objects=summaries,
        page=PageMetadata(
            limit=MAX_OBJECTS_PER_RESPONSE,
            returned_count=count,
            pagination_supported=False,
            next_cursor=None,
        ),
        truncation=TruncationMetadata(
            truncated=truncated,
            object_limit_reached=truncated,
            edge_limit_reached=False,
            omitted_node_count=omitted if truncated else None,
            omitted_edge_count=None,
        ),
    )


def _read_document_scalars(
    document: Any,
    modified_state_reader: Callable[[Any], bool] | None,
) -> _DocumentScalars:
    try:
        internal_name = clean_bounded_text(
            document.Name,
            "internal_name",
            max_length=MAX_INTERNAL_NAME_LENGTH,
        )
        label = clean_bounded_text(
            document.Label,
            "label",
            max_length=MAX_LABEL_LENGTH,
        )
        if modified_state_reader is None:
            modified_getter = getattr(document, "isModified", None)
            if not callable(modified_getter):
                raise _ListingFailure("object_field_read_failed")
            is_modified = modified_getter()
        else:
            is_modified = modified_state_reader(document)
    except _ListingFailure:
        raise
    except Exception as exc:
        raise _ListingFailure("object_field_read_failed") from exc
    if not isinstance(is_modified, bool):
        raise _ListingFailure("object_field_read_failed")
    return _DocumentScalars(internal_name, label, is_modified)


def _read_object_scalars(object_proxy: Any) -> _ObjectScalars:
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
        raise _ListingFailure("object_field_read_failed") from exc
    visibility = VisibilityStatus.UNKNOWN
    try:
        view_object = object_proxy.ViewObject
        value = view_object.Visibility
        if isinstance(value, bool):
            visibility = VisibilityStatus.VISIBLE if value else VisibilityStatus.HIDDEN
    except Exception:
        pass
    return _ObjectScalars(internal_name, label, type_id, visibility)


def _bounded_collection_length(collection: Any) -> int:
    try:
        value = len(collection)
    except Exception as exc:
        raise _ListingFailure("object_collection_unstable") from exc
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise _ListingFailure("object_collection_unstable")
    return value


def _indexed_prefix(collection: Any, count: int) -> tuple[Any, ...]:
    result: list[Any] = []
    try:
        for index in range(count):
            result.append(collection[index])
    except Exception as exc:
        raise _ListingFailure("object_collection_unstable") from exc
    return tuple(result)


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


def _discard_handles(handles: Any) -> None:
    for handle in handles if isinstance(handles, tuple | list) else ():
        if not getattr(handle, "provisional", False):
            continue
        clear = getattr(handle.object_ref, "clear", None)
        if callable(clear):
            clear()


def _discard_batch(batch: PreparedObjectBatch | None) -> None:
    if batch is None:
        return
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
        raise ProtocolValidationError("inspection error could not be serialized")
    return dumped
