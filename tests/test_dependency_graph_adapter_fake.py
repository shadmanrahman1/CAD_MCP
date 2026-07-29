from __future__ import annotations

from typing import Any

import pytest
from opencad_protocol.dependency_graph import DependencyGraphSummary
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionErrorDetails,
)
from OpenCADBridge import dependency_cleanup as cleanup_module
from OpenCADBridge import dependency_graph_adapter as adapter_module
from OpenCADBridge.dependency_graph_adapter import (
    inspect_active_document_dependencies,
)
from OpenCADBridge.document_lifecycle import (
    DocumentLifecycleError,
    DocumentLifecycleTracker,
)
from OpenCADBridge.identity_session import (
    IdentitySession,
    IdentitySessionError,
    PreparedObjectBatch,
)


class _ByteSource:
    def __init__(self) -> None:
        self.value = 1

    def __call__(self, size: int) -> bytes:
        value = self.value
        self.value += 1
        return value.to_bytes(size, "big")


class _RelationListSubclass(list[Any]):
    def __len__(self) -> int:
        raise AssertionError("untrusted OutList hooks must not be invoked")

    def __iter__(self) -> Any:
        raise AssertionError("untrusted OutList hooks must not be invoked")


class _Object:
    def __init__(
        self,
        document: _Document,
        name: str,
        *,
        label: str | None = None,
        type_id: str = "Part::Feature",
    ) -> None:
        self.Document = document
        self.Name = name
        self.Label = label or name
        self.TypeId = type_id
        self._out_lists: list[Any] = [[]]
        self.out_list_reads = 0

    @property
    def OutList(self) -> Any:  # noqa: N802
        index = min(self.out_list_reads, len(self._out_lists) - 1)
        self.out_list_reads += 1
        return self._out_lists[index]

    def set_out_lists(self, *values: Any) -> None:
        self._out_lists = list(values)
        self.out_list_reads = 0

    @property
    def InList(self) -> Any:  # noqa: N802
        raise AssertionError("InList must not be read")

    @property
    def Shape(self) -> Any:  # noqa: N802
        raise AssertionError("Shape must not be read")

    @property
    def PropertiesList(self) -> Any:  # noqa: N802
        raise AssertionError("PropertiesList must not be read")

    def getOutList(self, *args: Any) -> Any:  # noqa: N802
        raise AssertionError("getOutList must not be called")


class _NonWeakObject:
    __slots__ = ("Document", "Label", "Name", "OutList", "TypeId")

    def __init__(self, document: _Document, name: str) -> None:
        self.Document = document
        self.Name = name
        self.Label = name
        self.TypeId = "Part::Feature"
        self.OutList: list[_NonWeakObject] = []


class _IndexedCollection:
    def __init__(self, values: list[_Object]) -> None:
        self.values = values
        self.indexes: list[int] = []

    def __len__(self) -> int:
        return len(self.values)

    def __getitem__(self, index: int) -> _Object:
        self.indexes.append(index)
        return self.values[index]

    def __iter__(self) -> Any:
        raise AssertionError("document Objects must not be iterated")


class _Document:
    def __init__(self, name: str = "Unnamed") -> None:
        self.Name = name
        self.Label = "Dependency fixture"
        self._modified = False
        self._collections: list[_IndexedCollection] = []
        self._all_objects: list[_Object] = []
        self.objects_accesses = 0

    @property
    def Objects(self) -> _IndexedCollection:  # noqa: N802
        index = min(self.objects_accesses, len(self._collections) - 1)
        self.objects_accesses += 1
        return self._collections[index]

    def getObject(self, name: str) -> _Object | None:  # noqa: N802
        return next((item for item in self._all_objects if item.Name == name), None)

    def isModified(self) -> bool:  # noqa: N802
        return self._modified

    def set_sequences(self, *values: list[_Object]) -> None:
        self._collections = [_IndexedCollection(items) for items in values]
        self._all_objects = list(dict.fromkeys(item for items in values for item in items))
        self.objects_accesses = 0


class _FreeCAD:
    def __init__(self, document: _Document | None) -> None:
        self.document = document

    def activeDocument(self) -> _Document | None:  # noqa: N802
        return self.document

    def listDocuments(self) -> dict[str, _Document]:  # noqa: N802
        return {self.document.Name: self.document} if self.document is not None else {}


class _SequencedFreeCAD:
    def __init__(self, *values: _Document | BaseException | None) -> None:
        self.values = list(values)
        self.index = 0
        self.current: _Document | None = None

    def activeDocument(self) -> _Document | None:  # noqa: N802
        index = min(self.index, len(self.values) - 1)
        self.index += 1
        value = self.values[index]
        if isinstance(value, BaseException):
            raise value
        self.current = value
        return value

    def listDocuments(self) -> dict[str, _Document]:  # noqa: N802
        return {self.current.Name: self.current} if self.current is not None else {}


def _runtime() -> tuple[DocumentLifecycleTracker, IdentitySession]:
    tracker = DocumentLifecycleTracker()
    tracker.activate(object_backed=True)
    return tracker, IdentitySession(
        lifecycle_tracker=tracker,
        random_bytes=_ByteSource(),
    )


def _inspect(
    freecad: Any,
    tracker: DocumentLifecycleTracker,
    session: IdentitySession,
    request_id: str = "dependency-1",
) -> dict[str, Any]:
    return inspect_active_document_dependencies(
        freecad_module=freecad,
        identity_session=session,
        lifecycle_tracker=tracker,
        request_id=request_id,
    )


def _stable_document(count: int) -> tuple[_Document, list[_Object]]:
    document = _Document()
    objects = [_Object(document, f"Object{index}") for index in range(count)]
    document.set_sequences(objects)
    return document, objects


def _set_relation_count(objects: list[_Object], relation_count: int) -> None:
    remaining = relation_count
    for source in objects:
        available_targets = [target for target in objects if target is not source]
        selected = available_targets[: min(len(available_targets), remaining)]
        source.set_out_lists(selected)
        remaining -= len(selected)
    assert remaining == 0


def test_no_active_document_returns_domain_error_without_ids() -> None:
    tracker, session = _runtime()
    before = session.issued_id_count

    outcome = _inspect(_FreeCAD(None), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT
    assert session.issued_id_count == before


def test_active_document_switch_retries_once_and_returns_stable_second_document() -> None:
    first_document, _first_objects = _stable_document(1)
    second_document, _second_objects = _stable_document(2)
    freecad = _SequencedFreeCAD(
        first_document,
        second_document,
        second_document,
        second_document,
        second_document,
    )
    tracker, session = _runtime()

    result = _inspect(freecad, tracker, session)

    graph = DependencyGraphSummary.model_validate(result)
    assert len(graph.nodes) == 2
    assert session.document_entry_count == 1


def test_repeated_active_document_switch_uses_approved_instability_code() -> None:
    first_document, _first_objects = _stable_document(1)
    second_document, _second_objects = _stable_document(1)
    freecad = _SequencedFreeCAD(
        first_document,
        second_document,
        first_document,
        second_document,
    )
    tracker, session = _runtime()

    result = _inspect(freecad, tracker, session)

    error = InspectionErrorDetails.model_validate(result)
    assert error.message_code == "object_collection_unstable"
    assert session.issued_id_count == 1


def test_active_document_getter_failure_uses_approved_instability_code() -> None:
    tracker, session = _runtime()
    freecad = _SequencedFreeCAD(
        RuntimeError("private first failure"),
        RuntimeError("private second failure"),
    )

    result = _inspect(freecad, tracker, session)

    error = InspectionErrorDetails.model_validate(result)
    assert error.message_code == "object_collection_unstable"
    assert "private" not in str(result)


def test_stable_graph_is_direct_deduplicated_and_canonically_ordered() -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(3)
    first, second, third = objects
    first.set_out_lists([third, second, second], [second, third])
    second.set_out_lists([third], [third])
    third.set_out_lists([], [])

    graph = DependencyGraphSummary.model_validate(_inspect(_FreeCAD(document), tracker, session))

    ids = {item.label: item.object_id for item in graph.nodes}
    assert graph.edge_direction == "dependent_to_dependency"
    assert {
        (edge.source_object_id, edge.target_object_id, edge.relation) for edge in graph.edges
    } == {
        (ids["Object0"], ids["Object1"], "depends_on"),
        (ids["Object0"], ids["Object2"], "depends_on"),
        (ids["Object1"], ids["Object2"], "depends_on"),
    }
    assert graph.edges == tuple(sorted(graph.edges))
    assert all(item.out_list_reads == 2 for item in objects)
    assert document.objects_accesses == 3


def test_first_unstable_relation_capture_retries_without_committing_ids() -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(2)
    first, second = objects
    first.set_out_lists([second], [], [second], [second])
    second.set_out_lists([], [], [], [])
    before = session.issued_id_count

    graph = DependencyGraphSummary.model_validate(_inspect(_FreeCAD(document), tracker, session))

    assert len(graph.edges) == 1
    assert first.out_list_reads == 4
    assert session.issued_id_count == before + 4
    assert session.object_entry_count == 2


def test_partial_candidate_probe_failure_clears_each_acquired_reference_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker = DocumentLifecycleTracker()
    tracker.activate(observer_backed=True, object_backed=True)
    session = IdentitySession(
        lifecycle_tracker=tracker,
        random_bytes=_ByteSource(),
    )
    document = _Document()
    first = _NonWeakObject(document, "First")
    second = _NonWeakObject(document, "Second")
    document.set_sequences([first, second])  # type: ignore[list-item]
    original_probe = tracker.probe_object
    captured_references: list[Any] = []
    probe_count = 0

    def fail_second_probe(*args: Any, **kwargs: Any) -> Any:
        nonlocal probe_count
        probe_count += 1
        if probe_count == 2:
            raise DocumentLifecycleError("object_lifecycle_unavailable")
        handle = original_probe(*args, **kwargs)
        captured_references.append(handle.object_ref)
        return handle

    cleared: list[Any] = []
    original_clear = cleanup_module.clear_references

    def record_clear(references: Any) -> None:
        cleared.extend(references)
        original_clear(references)

    monkeypatch.setattr(tracker, "probe_object", fail_second_probe)
    monkeypatch.setattr(cleanup_module, "clear_references", record_clear)
    before = session.issued_id_count

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.message_code == "object_lifecycle_unavailable"
    assert probe_count == 2
    assert cleared == captured_references
    assert len(cleared) == 1
    assert captured_references[0]() is None
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_two_unstable_relation_captures_fail_without_committed_ids() -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(2)
    first, second = objects
    first.set_out_lists([second], [], [second], [])
    second.set_out_lists([], [], [], [])
    before = session.issued_id_count

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == "dependency_snapshot_unstable"
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_rejected_candidate_handoff_discards_uncommitted_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker, session = _runtime()
    document, _objects = _stable_document(1)
    before = session.issued_id_count
    monkeypatch.setattr(
        cleanup_module.CandidateReferenceLease,
        "handoff_to_batch",
        lambda _self: False,
    )

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.message_code == "identity_generation_failed"
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_identity_preparation_failure_keeps_candidate_cleanup_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker, session = _runtime()
    document, _objects = _stable_document(1)
    before = session.issued_id_count

    def fail_preparation(*_args: Any, **_kwargs: Any) -> Any:
        raise IdentitySessionError("identity_generation_failed")

    monkeypatch.setattr(session, "prepare_object_snapshot", fail_preparation)

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.message_code == "identity_generation_failed"
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_selected_batch_construction_failure_reclaims_delegated_candidates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker, session = _runtime()
    document, _objects = _stable_document(1)
    before = session.issued_id_count
    selection_count = 0

    def fail_selection(_self: Any, _count: int) -> Any:
        nonlocal selection_count
        selection_count += 1
        raise IdentitySessionError("identity_generation_failed")

    monkeypatch.setattr(PreparedObjectBatch, "select_prefix", fail_selection)

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.message_code == "identity_generation_failed"
    assert selection_count == 1
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_rejected_target_transfer_discards_graph_and_outside_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(adapter_module, "MAX_GRAPH_NODES", 1)
    tracker, session = _runtime()
    document, objects = _stable_document(2)
    objects[0].set_out_lists([objects[1]])
    before = session.issued_id_count
    monkeypatch.setattr(
        cleanup_module.TargetReferenceLease,
        "transfer_to_graph",
        lambda _self: False,
    )

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.message_code == "identity_generation_failed"
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


@pytest.mark.parametrize("failure_point", ["wrapper", "result"])
def test_result_construction_failures_discard_prepared_graph(
    monkeypatch: pytest.MonkeyPatch,
    failure_point: str,
) -> None:
    tracker, session = _runtime()
    document, _objects = _stable_document(1)
    before = session.issued_id_count

    def fail_construction(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("private construction failure")

    if failure_point == "wrapper":
        monkeypatch.setattr(adapter_module, "GraphPreparedStateChange", fail_construction)
    else:
        original_result = adapter_module.PreparedDispatchResult

        class _FailingPreparedDispatchResult(original_result):
            def __init__(self, *_args: Any, **_kwargs: Any) -> None:
                fail_construction()

        monkeypatch.setattr(
            adapter_module,
            "PreparedDispatchResult",
            _FailingPreparedDispatchResult,
        )

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.message_code == "dependency_relation_read_failed"
    assert "private" not in str(outcome)
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_terminal_final_revalidation_failure_discards_both_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker, session = _runtime()
    document, _objects = _stable_document(1)
    before = session.issued_id_count
    monkeypatch.setattr(
        adapter_module,
        "_revalidate_prepared_capture",
        lambda **_kwargs: "dependency_snapshot_unstable",
    )

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.message_code == "dependency_snapshot_unstable"
    assert session.issued_id_count == before
    assert session.object_entry_count == 0


def test_outside_prefix_target_counts_as_known_omission_without_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(adapter_module, "MAX_GRAPH_NODES", 1)
    tracker, session = _runtime()
    document, objects = _stable_document(2)
    source, outside = objects
    source.set_out_lists([outside], [outside])

    graph = DependencyGraphSummary.model_validate(_inspect(_FreeCAD(document), tracker, session))

    assert len(graph.nodes) == 1
    assert graph.edges == ()
    assert graph.truncation.object_limit_reached
    assert graph.truncation.omitted_node_count == 1
    assert graph.truncation.edge_limit_reached
    assert graph.truncation.omitted_edge_count == 1
    assert session.object_entry_count == 1
    assert source.out_list_reads == 2
    assert outside.out_list_reads == 0


@pytest.mark.parametrize(
    ("relations", "message_code"),
    [
        (_RelationListSubclass(), "dependency_api_unavailable"),
        ((item for item in ()), "dependency_api_unavailable"),
    ],
)
def test_untrusted_relation_collections_are_rejected_before_iteration(
    relations: Any,
    message_code: str,
) -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(1)
    objects[0].set_out_lists(relations)

    outcome = _inspect(_FreeCAD(document), tracker, session)

    error = InspectionErrorDetails.model_validate(outcome)
    assert error.code == InspectionErrorCode.FREECAD_INSPECTION_FAILED
    assert error.message_code == message_code


def test_relation_bounds_fail_closed_at_source_and_phase_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(3)
    first, second, third = objects
    monkeypatch.setattr(adapter_module, "MAX_RELATION_REFERENCES_PER_SOURCE", 1)
    first.set_out_lists([second, third])

    source_error = InspectionErrorDetails.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert source_error.code == InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED
    assert source_error.message_code == "dependency_relation_scan_limit_exceeded"

    monkeypatch.setattr(adapter_module, "MAX_RELATION_REFERENCES_PER_SOURCE", 500)
    monkeypatch.setattr(adapter_module, "MAX_RELATION_REFERENCES_PER_PHASE", 1)
    first.set_out_lists([second])
    second.set_out_lists([third])
    phase_error = InspectionErrorDetails.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )
    assert phase_error.code == InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED
    assert phase_error.message_code == "dependency_relation_scan_limit_exceeded"


def test_exact_500_and_501_node_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 1_000_000)
    tracker, session = _runtime()
    exact_document, _exact_objects = _stable_document(500)
    over_document, _over_objects = _stable_document(501)

    exact = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(exact_document), tracker, session, "nodes-500")
    )
    over = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(over_document), tracker, session, "nodes-501")
    )

    assert len(exact.nodes) == 500
    assert not exact.truncation.object_limit_reached
    assert len(over.nodes) == 500
    assert over.truncation.object_limit_reached
    assert over.truncation.omitted_node_count == 1


def test_exact_500_and_501_per_source_relation_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 1_000_000)
    tracker, session = _runtime()
    exact_document, exact_objects = _stable_document(501)
    exact_objects[0].set_out_lists(exact_objects[1:])

    exact = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(exact_document), tracker, session, "source-500")
    )

    assert len(exact.edges) == 499
    assert exact.truncation.omitted_edge_count == 1
    assert exact_objects[0].out_list_reads == 2

    over_document, over_objects = _stable_document(502)
    over_objects[0].set_out_lists(over_objects[1:])
    outcome = _inspect(_FreeCAD(over_document), tracker, session, "source-501")
    error = InspectionErrorDetails.model_validate(outcome)

    assert error.code == InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED
    assert error.message_code == "dependency_relation_scan_limit_exceeded"
    assert over_objects[0].out_list_reads == 1


def test_exact_4096_and_4097_relation_phase_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 1_000_000)
    tracker, session = _runtime()
    exact_document, exact_objects = _stable_document(500)
    _set_relation_count(exact_objects, 4_096)

    exact = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(exact_document), tracker, session, "phase-4096")
    )

    assert len(exact.edges) == 2_000
    assert exact.truncation.omitted_edge_count == 2_096
    assert sum(item.out_list_reads for item in exact_objects) == 1_000

    over_document, over_objects = _stable_document(500)
    _set_relation_count(over_objects, 4_097)
    outcome = _inspect(_FreeCAD(over_document), tracker, session, "phase-4097")
    error = InspectionErrorDetails.model_validate(outcome)

    assert error.code == InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED
    assert error.message_code == "dependency_relation_scan_limit_exceeded"
    assert sum(item.out_list_reads for item in over_objects) == 9


def test_two_attempt_relation_acquisition_is_bounded_at_16384(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 1_000_000)
    tracker, session = _runtime()
    document, objects = _stable_document(500)
    _set_relation_count(objects, 4_096)
    original_revalidate = adapter_module._revalidate_prepared_capture
    revalidation_count = 0

    def retry_once(**kwargs: Any) -> str | None:
        nonlocal revalidation_count
        revalidation_count += 1
        if revalidation_count == 1:
            return "dependency_snapshot_unstable"
        return original_revalidate(**kwargs)

    monkeypatch.setattr(adapter_module, "_revalidate_prepared_capture", retry_once)

    graph = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "attempt-bound")
    )

    assert len(graph.edges) == 2_000
    assert revalidation_count == 2
    assert sum(item.out_list_reads for item in objects) == 2_000
    assert sum(len(item._out_lists[0]) * item.out_list_reads for item in objects) == 16_384


def test_exact_2000_and_2001_edge_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 1_000_000)
    tracker, session = _runtime()
    exact_document, exact_objects = _stable_document(64)
    _set_relation_count(exact_objects, 2_000)

    exact = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(exact_document), tracker, session, "edges-2000")
    )

    assert len(exact.edges) == 2_000
    assert not exact.truncation.edge_limit_reached

    over_document, over_objects = _stable_document(64)
    _set_relation_count(over_objects, 2_001)
    over = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(over_document), tracker, session, "edges-2001")
    )

    assert len(over.edges) == 2_000
    assert over.truncation.edge_limit_reached
    assert over.truncation.omitted_edge_count == 1


def test_combined_outside_edge_and_byte_omissions_use_one_known_relation_universe() -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(501)
    for item in objects:
        item.Label = "N"
        item.TypeId = "X"
    _set_relation_count(objects[:500], 2_000)
    first_relations = list(objects[0].OutList)
    objects[0].set_out_lists([*first_relations, objects[500]])

    graph = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "combined-omissions")
    )

    assert len(graph.nodes) == 500
    assert graph.truncation.object_limit_reached
    assert graph.truncation.omitted_node_count == 1
    assert graph.truncation.edge_limit_reached
    assert graph.truncation.omitted_edge_count == 2_001 - len(graph.edges)
    assert adapter_module._encoded_graph_length("combined-omissions", graph) <= 65_536


def test_self_and_cross_document_targets_fail_closed() -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(1)
    item = objects[0]
    item.set_out_lists([item])

    self_error = InspectionErrorDetails.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )

    assert self_error.message_code == "dependency_self_reference_unsupported"

    other_document, other_objects = _stable_document(1)
    item.set_out_lists([other_objects[0]])
    cross_error = InspectionErrorDetails.model_validate(
        _inspect(_FreeCAD(document), tracker, session)
    )
    assert cross_error.message_code == "dependency_target_outside_active_document"
    assert other_document is other_objects[0].Document


def test_byte_limit_reduces_edges_after_maximizing_node_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(5)
    for source_index, source in enumerate(objects):
        relations = objects[:source_index]
        source.set_out_lists(relations, relations)

    monkeypatch.setattr(adapter_module, "MAX_PAYLOAD_BYTES", 1_500)
    graph = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, request_id="R" * 128)
    )

    assert len(graph.nodes) == 5
    assert len(graph.edges) < 10
    assert graph.truncation.edge_limit_reached
    assert graph.truncation.omitted_edge_count == 10 - len(graph.edges)


def test_callbacks_advance_revision_while_only_name_rotates_identity() -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(1)
    first = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "first")
    )
    revision = tracker.coordinator.state.revision
    objects[0].Label = "Renamed"
    tracker.mark_object_changed(
        objects[0],
        "Label",
        current_membership_proven=True,
    )
    assert tracker.coordinator.state.revision == revision + 1

    second = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "second")
    )
    revision = tracker.coordinator.state.revision
    tracker.mark_object_changed(
        objects[0],
        "Placement",
        current_membership_proven=True,
    )
    assert tracker.coordinator.state.revision == revision + 1
    third = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "third")
    )
    revision = tracker.coordinator.state.revision
    objects[0].Name = "RenamedInternal"
    tracker.mark_object_changed(
        objects[0],
        "Name",
        current_membership_proven=True,
    )
    assert tracker.coordinator.state.revision == revision + 1
    fourth = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "fourth")
    )

    assert first.nodes[0].object_id == second.nodes[0].object_id
    assert second.nodes[0].object_id == third.nodes[0].object_id
    assert third.nodes[0].object_id != fourth.nodes[0].object_id
    assert first.snapshot_id != second.snapshot_id
    assert second.nodes[0].label == "Renamed"


def test_repeated_100_calls_keep_ids_and_mint_unique_snapshots() -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(2)
    objects[0].set_out_lists([objects[1]])
    node_sets = set()
    snapshot_ids = set()

    for index in range(100):
        graph = DependencyGraphSummary.model_validate(
            _inspect(_FreeCAD(document), tracker, session, f"repeat-{index}")
        )
        node_sets.add(tuple(node.object_id for node in graph.nodes))
        snapshot_ids.add(graph.snapshot_id)

    assert len(node_sets) == 1
    assert len(snapshot_ids) == 100
    assert session.object_entry_count == 2


def test_post_preparation_callback_conflict_retries_without_leaking_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tracker, session = _runtime()
    document, objects = _stable_document(1)
    DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "establish-identity")
    )
    original = adapter_module._prepare_largest_graph
    preparation_count = 0

    def change_after_preparation(**kwargs: Any) -> Any:
        nonlocal preparation_count
        prepared = original(**kwargs)
        preparation_count += 1
        if preparation_count == 1:
            tracker.mark_object_changed(
                objects[0],
                "Label",
                current_membership_proven=True,
            )
        return prepared

    monkeypatch.setattr(adapter_module, "_prepare_largest_graph", change_after_preparation)
    before = session.issued_id_count

    graph = DependencyGraphSummary.model_validate(
        _inspect(_FreeCAD(document), tracker, session, "conflict")
    )

    assert len(graph.nodes) == 1
    assert preparation_count == 2
    assert session.issued_id_count == before + 1
