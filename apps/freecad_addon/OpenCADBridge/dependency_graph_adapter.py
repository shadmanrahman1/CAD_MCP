"""Bounded GUI-thread-only active-document dependency inspection."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from opencad_protocol.dependency_graph import (
    DependencyEdge,
    DependencyGraphSummary,
    DependencyNode,
)
from opencad_protocol.inspection import (
    PageMetadata,
    TruncationMetadata,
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
    MAX_GRAPH_EDGES,
    MAX_GRAPH_NODES,
    MAX_INTERNAL_NAME_LENGTH,
    MAX_LABEL_LENGTH,
)
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.validation import ProtocolValidationError

try:
    from .dependency_cleanup import (
        CandidateReferenceLease,
        GraphPreparedStateChange,
        TargetReferenceLease,
    )
    from .document_lifecycle import (
        DocumentLifecycleError,
        DocumentLifecycleTracker,
        ObjectLifecycleHandle,
    )
    from .gui_dispatcher import PreparedDispatchResult
    from .identity_session import (
        IdentitySession,
        IdentitySessionError,
        PreparedObjectBatch,
    )
    from .response_encoding import encode_response_line
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from dependency_cleanup import (  # type: ignore
        CandidateReferenceLease,
        GraphPreparedStateChange,
        TargetReferenceLease,
    )
    from document_lifecycle import (  # type: ignore
        DocumentLifecycleError,
        DocumentLifecycleTracker,
        ObjectLifecycleHandle,
    )
    from gui_dispatcher import PreparedDispatchResult  # type: ignore
    from identity_session import (  # type: ignore
        IdentitySession,
        IdentitySessionError,
        PreparedObjectBatch,
    )
    from response_encoding import encode_response_line  # type: ignore

MAX_RELATION_REFERENCES_PER_SOURCE = 500
MAX_RELATION_REFERENCES_PER_PHASE = 4_096

_CANDIDATE_TARGET = 0
_OUTSIDE_TARGET = 1
_RelationKey = tuple[int, int]
_RelationFingerprint = tuple[tuple[_RelationKey, ...], ...]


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


@dataclass(frozen=True)
class _OutsideTarget:
    proxy: Any
    internal_name: str
    lifecycle: ObjectLifecycleHandle


@dataclass(frozen=True)
class _PreparedGraph:
    result: dict[str, Any]
    encoded_line: bytes
    conflict_result: dict[str, Any]
    conflict_encoded_line: bytes
    node_count: int


class _DependencyFailure(RuntimeError):
    def __init__(self, code: InspectionErrorCode, message_code: str) -> None:
        super().__init__(message_code)
        self.code = code
        self.message_code = message_code


class _DependencyRetry(RuntimeError):
    def __init__(self, message_code: str) -> None:
        super().__init__(message_code)
        self.message_code = message_code


def create_document_get_dependency_graph_operation(
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    modified_state_reader: Callable[[Any], bool] | None = None,
) -> Callable[[Any], dict[str, Any] | PreparedDispatchResult]:
    """Bind dependency inspection to one immutable bridge generation."""

    def operation(request: Any) -> dict[str, Any] | PreparedDispatchResult:
        return _inspect_active_document_dependencies(
            freecad_module=freecad_module,
            identity_session=identity_session,
            lifecycle_tracker=lifecycle_tracker,
            request_id=request.request_id,
            modified_state_reader=modified_state_reader,
            prepare_result=True,
        )

    return operation


def inspect_active_document_dependencies(
    *,
    freecad_module: Any,
    identity_session: IdentitySession,
    lifecycle_tracker: DocumentLifecycleTracker,
    request_id: str,
    modified_state_reader: Callable[[Any], bool] | None = None,
) -> dict[str, Any]:
    """Run the dependency adapter and synchronously commit a successful graph."""

    outcome = _inspect_active_document_dependencies(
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


def _inspect_active_document_dependencies(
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
        return _failure_payload(request_id, "object_collection_unstable")

    observed_document = False
    last_failure = "dependency_snapshot_unstable"
    for _attempt in range(2):
        candidate_lease = CandidateReferenceLease()
        target_lease = TargetReferenceLease()
        candidate_handles: tuple[ObjectLifecycleHandle, ...] = ()
        outside_targets: list[_OutsideTarget] = []
        prepared_batch: PreparedObjectBatch | None = None
        inner_change: Any | None = None
        wrapper: GraphPreparedStateChange | None = None
        batch_delegated = False
        transferred = False
        handed_off = False
        try:
            try:
                first_document = active_document()
            except Exception as exc:
                raise _DependencyRetry("object_collection_unstable") from exc
            if first_document is None:
                if observed_document:
                    raise _DependencyRetry("document_closed")
                return _error_payload(
                    request_id,
                    InspectionErrorCode.NO_ACTIVE_DOCUMENT,
                    "no_active_document",
                )
            observed_document = True

            document_lifecycle = identity_session.probe_live_document(first_document)
            base_state = lifecycle_tracker.coordinator.state
            first_document_scalars = _read_document_scalars(
                first_document,
                modified_state_reader,
            )
            first_collection = cast(Any, first_document).Objects
            first_total = _bounded_collection_length(
                first_collection,
                "object_collection_unstable",
            )
            if first_total > MAX_DOCUMENT_OBJECT_COUNT:
                raise _DependencyFailure(
                    InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
                    "document_object_count_limit_exceeded",
                )
            candidate_count = min(first_total, MAX_GRAPH_NODES)
            first_prefix = _indexed_prefix(
                first_collection,
                candidate_count,
                "object_collection_unstable",
            )
            captured_handles: list[ObjectLifecycleHandle] = []
            for object_proxy in first_prefix:
                handle = lifecycle_tracker.probe_object(
                    first_document,
                    document_lifecycle,
                    object_proxy,
                )
                candidate_lease.add(handle)
                captured_handles.append(handle)
            candidate_handles = tuple(captured_handles)
            first_scalars = tuple(_read_object_scalars(item) for item in first_prefix)
            first_relations = _capture_relations(
                document=first_document,
                document_lifecycle=document_lifecycle,
                sources=first_prefix,
                candidate_handles=candidate_handles,
                lifecycle_tracker=lifecycle_tracker,
                outside_targets=outside_targets,
                target_lease=target_lease,
                phase_two=False,
            )

            try:
                second_document = active_document()
            except Exception as exc:
                raise _DependencyRetry("object_collection_unstable") from exc
            if second_document is None:
                raise _DependencyRetry("document_closed")
            if (
                second_document is not first_document
                or document_lifecycle.document_ref() is not second_document
            ):
                raise _DependencyRetry("object_collection_unstable")

            second_document_scalars = _read_document_scalars(
                second_document,
                modified_state_reader,
            )
            second_collection = cast(Any, second_document).Objects
            second_total = _bounded_collection_length(
                second_collection,
                "object_collection_unstable",
            )
            second_prefix = _indexed_prefix(
                second_collection,
                candidate_count,
                "object_collection_unstable",
            )
            second_scalars = tuple(_read_object_scalars(item) for item in second_prefix)
            if second_document_scalars != first_document_scalars:
                raise _DependencyRetry("object_collection_unstable")
            if second_total != first_total or len(second_prefix) != len(first_prefix):
                raise _DependencyRetry("object_collection_unstable")
            if any(
                first is not second
                for first, second in zip(first_prefix, second_prefix, strict=True)
            ):
                raise _DependencyRetry("object_collection_unstable")
            if second_scalars != first_scalars:
                raise _DependencyRetry("object_summary_unstable")

            second_relations = _capture_relations(
                document=first_document,
                document_lifecycle=document_lifecycle,
                sources=second_prefix,
                candidate_handles=candidate_handles,
                lifecycle_tracker=lifecycle_tracker,
                outside_targets=outside_targets,
                target_lease=target_lease,
                phase_two=True,
            )
            if second_relations != first_relations:
                raise _DependencyRetry("dependency_snapshot_unstable")
            if not all(
                lifecycle_tracker.object_is_current(
                    first_document,
                    object_proxy,
                    handle,
                )
                for object_proxy, handle in zip(
                    first_prefix,
                    candidate_handles,
                    strict=True,
                )
            ):
                raise _DependencyFailure(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "object_lifecycle_unavailable",
                )
            _revalidate_outside_targets(
                first_document,
                outside_targets,
                lifecycle_tracker,
            )
            if lifecycle_tracker.coordinator.state is not base_state:
                raise _DependencyRetry("dependency_snapshot_unstable")

            live_documents = _read_live_documents(freecad_module)
            prepared_batch = identity_session.prepare_object_snapshot(
                first_document,
                document_lifecycle,
                tuple(
                    (object_proxy, handle, scalars.internal_name)
                    for object_proxy, handle, scalars in zip(
                        first_prefix,
                        candidate_handles,
                        first_scalars,
                        strict=True,
                    )
                ),
                live_documents,
            )
            if not candidate_lease.handoff_to_batch():
                raise _DependencyFailure(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "identity_generation_failed",
                )
            batch_delegated = True

            prepared = _prepare_largest_graph(
                request_id=request_id,
                total_object_count=first_total,
                scalars=first_scalars,
                relations=first_relations,
                identity_batch=prepared_batch,
            )
            final_failure = _revalidate_prepared_capture(
                active_document=active_document,
                document=first_document,
                document_scalars=first_document_scalars,
                total_object_count=first_total,
                object_proxies=first_prefix,
                object_handles=candidate_handles,
                object_scalars=first_scalars,
                outside_targets=outside_targets,
                lifecycle_tracker=lifecycle_tracker,
                expected_state=prepared_batch.base_state,
                modified_state_reader=modified_state_reader,
            )
            if final_failure is not None:
                raise _DependencyRetry(final_failure)

            inner_change = prepared_batch.select_prefix(prepared.node_count)
            if not candidate_lease.complete_batch_handoff():
                raise _DependencyFailure(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "identity_generation_failed",
                )
            wrapper = GraphPreparedStateChange(inner_change, target_lease)
            if not target_lease.transfer_to_graph():
                raise _DependencyFailure(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "identity_generation_failed",
                )
            transferred = True
            result = PreparedDispatchResult(
                result=prepared.result,
                encoded_line=prepared.encoded_line,
                conflict_result=prepared.conflict_result,
                conflict_encoded_line=prepared.conflict_encoded_line,
                state_change=wrapper,
            )
            handed_off = True
            if prepare_result:
                return result
            committed = wrapper.coordinator.replace_if_current(
                wrapper.base_state,
                wrapper.next_state,
            )
            if committed:
                wrapper.release_after_commit()
                return result.result
            wrapper.discard()
            return result.conflict_result
        except _DependencyRetry as exc:
            last_failure = exc.message_code
        except _DependencyFailure as exc:
            return _error_payload(request_id, exc.code, exc.message_code)
        except DocumentLifecycleError:
            return _failure_payload(request_id, "object_lifecycle_unavailable")
        except IdentitySessionError as exc:
            if exc.message_code == "document_not_live":
                last_failure = "document_closed"
            else:
                return _failure_payload(request_id, exc.message_code)
        except ProtocolValidationError:
            return _failure_payload(request_id, "schema_validation_failed")
        except Exception:
            return _failure_payload(request_id, "dependency_relation_read_failed")
        finally:
            if not handed_off:
                if transferred and wrapper is not None:
                    wrapper.discard()
                elif inner_change is not None:
                    inner_change.discard()
                elif batch_delegated and prepared_batch is not None:
                    candidate_lease.clear_if_delegated_owner()
            candidate_lease.clear_if_handles_owner()
            target_lease.clear_if_attempt_owner()

    if last_failure == "document_closed":
        return _error_payload(
            request_id,
            InspectionErrorCode.DOCUMENT_CLOSED,
            "document_closed",
        )
    return _failure_payload(request_id, last_failure)


def _capture_relations(
    *,
    document: Any,
    document_lifecycle: Any,
    sources: tuple[Any, ...],
    candidate_handles: tuple[ObjectLifecycleHandle, ...],
    lifecycle_tracker: DocumentLifecycleTracker,
    outside_targets: list[_OutsideTarget],
    target_lease: TargetReferenceLease,
    phase_two: bool,
) -> _RelationFingerprint:
    phase_reference_count = 0
    source_fingerprints: list[tuple[_RelationKey, ...]] = []
    for source_index, source in enumerate(sources):
        try:
            relation_collection = source.OutList
        except Exception as exc:
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "dependency_relation_read_failed",
            ) from exc
        if type(relation_collection) not in (list, tuple):
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "dependency_api_unavailable",
            )
        relation_count = len(relation_collection)
        if relation_count > MAX_RELATION_REFERENCES_PER_SOURCE:
            raise _DependencyFailure(
                InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
                "dependency_relation_scan_limit_exceeded",
            )
        phase_reference_count += relation_count
        if phase_reference_count > MAX_RELATION_REFERENCES_PER_PHASE:
            raise _DependencyFailure(
                InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
                "dependency_relation_scan_limit_exceeded",
            )

        keys: list[_RelationKey] = []
        for target_index in range(relation_count):
            try:
                target = relation_collection[target_index]
            except Exception as exc:
                raise _DependencyFailure(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "dependency_relation_read_failed",
                ) from exc
            key = _resolve_target_key(
                document=document,
                document_lifecycle=document_lifecycle,
                target=target,
                source_index=source_index,
                sources=sources,
                candidate_handles=candidate_handles,
                lifecycle_tracker=lifecycle_tracker,
                outside_targets=outside_targets,
                target_lease=target_lease,
                phase_two=phase_two,
            )
            if key not in keys:
                keys.append(key)
        source_fingerprints.append(tuple(sorted(keys)))
    return tuple(source_fingerprints)


def _resolve_target_key(
    *,
    document: Any,
    document_lifecycle: Any,
    target: Any,
    source_index: int,
    sources: tuple[Any, ...],
    candidate_handles: tuple[ObjectLifecycleHandle, ...],
    lifecycle_tracker: DocumentLifecycleTracker,
    outside_targets: list[_OutsideTarget],
    target_lease: TargetReferenceLease,
    phase_two: bool,
) -> _RelationKey:
    if target is None:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "dependency_target_unavailable",
        )
    try:
        if target.Document is not document:
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "dependency_target_outside_active_document",
            )
    except _DependencyFailure:
        raise
    except Exception as exc:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "dependency_target_unavailable",
        ) from exc

    candidate_index = _exact_proxy_index(sources, target)
    if candidate_index is not None:
        if candidate_index == source_index:
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "dependency_self_reference_unsupported",
            )
        if not lifecycle_tracker.object_is_current(
            document,
            target,
            candidate_handles[candidate_index],
        ):
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "object_lifecycle_unavailable",
            )
        return (_CANDIDATE_TARGET, candidate_index)

    outside_index = _outside_target_index(outside_targets, target)
    if phase_two:
        if outside_index is None:
            raise _DependencyRetry("dependency_snapshot_unstable")
        outside = outside_targets[outside_index]
        _verify_current_member(document, outside.proxy, outside.internal_name)
        if not lifecycle_tracker.object_is_current(
            document,
            outside.proxy,
            outside.lifecycle,
        ):
            raise _DependencyRetry("dependency_snapshot_unstable")
        return (_OUTSIDE_TARGET, outside_index)

    if outside_index is None:
        internal_name = _read_internal_name(target)
        _verify_current_member(document, target, internal_name)
        handle = lifecycle_tracker.probe_object(
            document,
            document_lifecycle,
            target,
        )
        target_lease.add(handle)
        outside_targets.append(
            _OutsideTarget(
                proxy=target,
                internal_name=internal_name,
                lifecycle=handle,
            )
        )
        outside_index = len(outside_targets) - 1
    return (_OUTSIDE_TARGET, outside_index)


def _prepare_largest_graph(
    *,
    request_id: str,
    total_object_count: int,
    scalars: tuple[_ObjectScalars, ...],
    relations: _RelationFingerprint,
    identity_batch: PreparedObjectBatch,
) -> _PreparedGraph:
    if total_object_count == 0:
        node_count = 0
    else:
        low = 1
        high = len(scalars)
        node_count = 0
        while low <= high:
            middle = (low + high) // 2
            graph, _capped_edges = _build_graph(
                total_object_count=total_object_count,
                node_count=middle,
                edge_count=0,
                scalars=scalars,
                relations=relations,
                identity_batch=identity_batch,
            )
            if _encoded_graph_length(request_id, graph) <= MAX_PAYLOAD_BYTES:
                node_count = middle
                low = middle + 1
            else:
                high = middle - 1
        if node_count == 0:
            raise _DependencyFailure(
                InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
                "response_size_limit_exceeded",
            )

    base_graph, capped_edges = _build_graph(
        total_object_count=total_object_count,
        node_count=node_count,
        edge_count=0,
        scalars=scalars,
        relations=relations,
        identity_batch=identity_batch,
    )
    low_edges = 0
    high_edges = len(capped_edges)
    selected_graph = base_graph
    while low_edges <= high_edges:
        middle = (low_edges + high_edges) // 2
        graph, _ = _build_graph(
            total_object_count=total_object_count,
            node_count=node_count,
            edge_count=middle,
            scalars=scalars,
            relations=relations,
            identity_batch=identity_batch,
        )
        if _encoded_graph_length(request_id, graph) <= MAX_PAYLOAD_BYTES:
            selected_graph = graph
            low_edges = middle + 1
        else:
            high_edges = middle - 1

    envelope = InspectionResultEnvelope(
        request_id=request_id,
        ok=True,
        result=selected_graph.model_dump(mode="json"),
        error=None,
    )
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
        raise ProtocolValidationError("dependency result serialization failed")
    return _PreparedGraph(
        result=result,
        encoded_line=encode_response_line(envelope),
        conflict_result=conflict_result,
        conflict_encoded_line=encode_response_line(conflict_envelope),
        node_count=node_count,
    )


def _build_graph(
    *,
    total_object_count: int,
    node_count: int,
    edge_count: int,
    scalars: tuple[_ObjectScalars, ...],
    relations: _RelationFingerprint,
    identity_batch: PreparedObjectBatch,
) -> tuple[DependencyGraphSummary, tuple[DependencyEdge, ...]]:
    selected = identity_batch.objects[:node_count]
    nodes = tuple(
        sorted(
            (
                DependencyNode(
                    object_id=identity.object_id,
                    document_id=identity_batch.document_id,
                    label=fields.label,
                    type_id=fields.type_id,
                )
                for identity, fields in zip(
                    selected,
                    scalars[:node_count],
                    strict=True,
                )
            ),
            key=lambda node: node.object_id,
        )
    )
    known_edge_count = 0
    returnable: list[DependencyEdge] = []
    for source_index in range(node_count):
        for target_kind, target_index in relations[source_index]:
            known_edge_count += 1
            if target_kind != _CANDIDATE_TARGET or target_index >= node_count:
                continue
            returnable.append(
                DependencyEdge(
                    source_object_id=selected[source_index].object_id,
                    target_object_id=selected[target_index].object_id,
                )
            )
    returnable.sort()
    capped_edges = tuple(returnable[:MAX_GRAPH_EDGES])
    returned_edges = capped_edges[:edge_count]

    omitted_nodes = total_object_count - node_count
    omitted_edges = known_edge_count - len(returned_edges)
    object_truncated = omitted_nodes > 0
    edge_truncated = omitted_edges > 0
    graph = DependencyGraphSummary(
        document_id=identity_batch.document_id,
        snapshot_id=identity_batch.snapshot_id,
        nodes=nodes,
        edges=returned_edges,
        page=PageMetadata(
            limit=MAX_GRAPH_NODES,
            returned_count=node_count,
            pagination_supported=False,
            next_cursor=None,
        ),
        truncation=TruncationMetadata(
            truncated=object_truncated or edge_truncated,
            object_limit_reached=object_truncated,
            edge_limit_reached=edge_truncated,
            omitted_node_count=omitted_nodes if object_truncated else None,
            omitted_edge_count=omitted_edges if edge_truncated else None,
        ),
    )
    return graph, capped_edges


def _encoded_graph_length(request_id: str, graph: DependencyGraphSummary) -> int:
    envelope = InspectionResultEnvelope(
        request_id=request_id,
        ok=True,
        result=graph.model_dump(mode="json"),
        error=None,
    )
    return len(encode_response_line(envelope))


def _revalidate_prepared_capture(
    *,
    active_document: Callable[[], Any],
    document: Any,
    document_scalars: _DocumentScalars,
    total_object_count: int,
    object_proxies: tuple[Any, ...],
    object_handles: tuple[ObjectLifecycleHandle, ...],
    object_scalars: tuple[_ObjectScalars, ...],
    outside_targets: list[_OutsideTarget],
    lifecycle_tracker: DocumentLifecycleTracker,
    expected_state: Any,
    modified_state_reader: Callable[[Any], bool] | None,
) -> str | None:
    if lifecycle_tracker.coordinator.state is not expected_state:
        return "dependency_snapshot_unstable"
    try:
        current_document = active_document()
    except Exception:
        return "object_collection_unstable"
    if current_document is None:
        return "document_closed"
    if current_document is not document:
        return "object_collection_unstable"
    try:
        if _read_document_scalars(document, modified_state_reader) != document_scalars:
            return "object_collection_unstable"
        current_collection = cast(Any, document).Objects
        if (
            _bounded_collection_length(current_collection, "object_collection_unstable")
            != total_object_count
        ):
            return "object_collection_unstable"
        current_prefix = _indexed_prefix(
            current_collection,
            len(object_proxies),
            "object_collection_unstable",
        )
        if any(
            current is not expected
            for current, expected in zip(current_prefix, object_proxies, strict=True)
        ):
            return "object_collection_unstable"
        if tuple(_read_object_scalars(item) for item in object_proxies) != object_scalars:
            return "object_summary_unstable"
    except _DependencyFailure as exc:
        return exc.message_code
    if not all(
        _is_current_document_member(document, object_proxy, scalars.internal_name)
        and lifecycle_tracker.object_is_current(document, object_proxy, handle)
        for object_proxy, handle, scalars in zip(
            object_proxies,
            object_handles,
            object_scalars,
            strict=True,
        )
    ):
        return "object_lifecycle_unavailable"
    try:
        _revalidate_outside_targets(document, outside_targets, lifecycle_tracker)
    except _DependencyFailure as exc:
        return exc.message_code
    if lifecycle_tracker.coordinator.state is not expected_state:
        return "dependency_snapshot_unstable"
    return None


def _revalidate_outside_targets(
    document: Any,
    outside_targets: list[_OutsideTarget],
    lifecycle_tracker: DocumentLifecycleTracker,
) -> None:
    for target in outside_targets:
        _verify_current_member(document, target.proxy, target.internal_name)
        if not lifecycle_tracker.object_is_current(
            document,
            target.proxy,
            target.lifecycle,
        ):
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "dependency_target_unavailable",
            )


def _verify_current_member(document: Any, object_proxy: Any, internal_name: str) -> None:
    try:
        if object_proxy.Document is not document:
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "dependency_target_outside_active_document",
            )
        get_object = getattr(document, "getObject", None)
        if not callable(get_object) or get_object(internal_name) is not object_proxy:
            raise _DependencyFailure(
                InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                "dependency_target_unavailable",
            )
    except _DependencyFailure:
        raise
    except Exception as exc:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "dependency_target_unavailable",
        ) from exc


def _is_current_document_member(
    document: Any,
    object_proxy: Any,
    internal_name: str,
) -> bool:
    try:
        _verify_current_member(document, object_proxy, internal_name)
    except _DependencyFailure:
        return False
    return True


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
            getter = getattr(document, "isModified", None)
            if not callable(getter):
                raise _DependencyFailure(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "object_field_read_failed",
                )
            is_modified = getter()
        else:
            is_modified = modified_state_reader(document)
    except _DependencyFailure:
        raise
    except Exception as exc:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "object_field_read_failed",
        ) from exc
    if not isinstance(is_modified, bool):
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "object_field_read_failed",
        )
    return _DocumentScalars(internal_name, label, is_modified)


def _read_object_scalars(object_proxy: Any) -> _ObjectScalars:
    try:
        return _ObjectScalars(
            internal_name=clean_bounded_text(
                object_proxy.Name,
                "internal_name",
                max_length=MAX_INTERNAL_NAME_LENGTH,
            ),
            label=clean_bounded_text(
                object_proxy.Label,
                "label",
                max_length=MAX_LABEL_LENGTH,
            ),
            type_id=clean_type_id(object_proxy.TypeId),
        )
    except Exception as exc:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "object_field_read_failed",
        ) from exc


def _read_internal_name(object_proxy: Any) -> str:
    try:
        return clean_bounded_text(
            object_proxy.Name,
            "internal_name",
            max_length=MAX_INTERNAL_NAME_LENGTH,
        )
    except Exception as exc:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "dependency_target_unavailable",
        ) from exc


def _bounded_collection_length(collection: Any, message_code: str) -> int:
    try:
        value = len(collection)
    except Exception as exc:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            message_code,
        ) from exc
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            message_code,
        )
    return value


def _indexed_prefix(collection: Any, count: int, message_code: str) -> tuple[Any, ...]:
    result: list[Any] = []
    try:
        for index in range(count):
            result.append(collection[index])
    except Exception as exc:
        raise _DependencyFailure(
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            message_code,
        ) from exc
    return tuple(result)


def _exact_proxy_index(values: tuple[Any, ...], target: Any) -> int | None:
    for index, value in enumerate(values):
        if value is target:
            return index
    return None


def _outside_target_index(values: list[_OutsideTarget], target: Any) -> int | None:
    for index, value in enumerate(values):
        if value.proxy is target:
            return index
    return None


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
        raise ProtocolValidationError("dependency error could not be serialized")
    return dumped
