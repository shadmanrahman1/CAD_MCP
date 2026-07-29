"""Validate 006E real-FreeCAD dependency evidence before milestone freeze."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, cast

from opencad_protocol.dependency_graph import DependencyGraphSummary
from opencad_protocol.inspection_errors import InspectionResultEnvelope
from opencad_protocol.validation import ProtocolValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "tests" / "evidence" / "dependency-inspection"
PENDING_MARKER = "PENDING_REAL_FREECAD_EVIDENCE"
REQUIRED_JSON_FIXTURES = {
    "environment.json": "environment",
    "api-capability-map.json": "api_capability_map",
    "no-active-document.json": "no_active_document",
    "empty-document.json": "empty_document",
    "isolated-objects.json": "isolated_objects",
    "partdesign-chain.json": "partdesign_chain",
    "group-container.json": "group_container",
    "app-link.json": "app_link",
    "identity-lifecycle-summary.json": "identity_lifecycle",
    "repeated-100-summary.json": "repeated_100",
    "concurrent-burst-summary.json": "concurrent_burst",
    "bounds-summary.json": "bounds",
    "restart-summary.json": "restart",
    "non-mutation-before.json": "non_mutation_before",
    "non-mutation-after.json": "non_mutation_after",
    "empty-graph.json": "empty_graph",
    "one-edge.json": "one_edge",
    "heterogeneous-graph.json": "heterogeneous_graph",
    "outlist-semantics.json": "outlist_semantics",
    "outside-prefix-target.json": "outside_prefix_target",
    "duplicate-dedup.json": "duplicate_dedup",
    "label-rename.json": "label_rename",
    "delete-recreate.json": "delete_recreate",
    "edge-limit-summary.json": "edge_limit",
    "response-size-boundary.json": "response_size_boundary",
    "callback-summary.json": "callback",
    "restart-identity-summary.json": "restart_identity",
}
REQUIRED_REPORT = "manual-test-report.md"
SUPPORTED_OPERATION = "document.get_dependency_graph"
SUPPORTED_PROTOCOL_VERSION = "0.1"
SUPPORTED_GRAPH_SCHEMA_VERSION = "dependency-graph/0.1"
SUPPORTED_FREECAD_VERSION = "1.1.1"
SUPPORTED_FREECAD_PYTHON_VERSION = "3.11.14"
SUPPORTED_OCCT_VERSION = "7.8.1"
SUPPORTED_PYSIDE_VERSION = "6.8.3"
SUPPORTED_QT_VERSION = "6.8.3"
MAX_RESPONSE_BYTES = 65_536
MAX_GRAPH_NODES = 500
MAX_GRAPH_EDGES = 2_000
DOCUMENT_ID_PATTERN = re.compile(r"doc_[A-Za-z0-9_-]{22}")
SNAPSHOT_ID_PATTERN = re.compile(r"snap_[A-Za-z0-9_-]{22}")
IDENTITY_ID_PATTERN = re.compile(r"ids_[A-Za-z0-9_-]{22}")
OBJECT_ID_PATTERN = re.compile(r"obj_[A-Za-z0-9_-]{22}")
OPAQUE_ID_SCAN_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_-])(?:doc|snap|ids|obj)_[A-Za-z0-9_-]{22}(?![A-Za-z0-9_-])"
)
NON_MUTATION_OBSERVATIONS = {
    "active_document",
    "document_name",
    "document_label",
    "object_count",
    "native_membership_order",
    "direct_relationship_fingerprint",
    "modified_state",
    "gui_selection",
    "active_workbench",
    "recompute_state",
    "undo_transaction_state",
}
GRAPH_FIXTURES = {
    "empty_document",
    "isolated_objects",
    "partdesign_chain",
    "group_container",
    "app_link",
    "empty_graph",
    "heterogeneous_graph",
    "one_edge",
    "outlist_semantics",
    "outside_prefix_target",
    "duplicate_dedup",
}
_MISSING = object()


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _value_at(payload: dict[str, Any], path: str) -> Any:
    value: Any = payload
    for component in path.split("."):
        if not isinstance(value, dict) or component not in value:
            return _MISSING
        value = value[component]
    return value


def _require_equal(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
    path: str,
    expected: Any,
) -> None:
    value = _value_at(payload, path)
    if value is _MISSING:
        errors.append(f"missing_field:{filename}:{path}")
    elif value != expected or type(value) is not type(expected):
        errors.append(f"invalid_field:{filename}:{path}")


def _require_id(
    errors: list[str],
    filename: str,
    value: Any,
    pattern: re.Pattern[str],
    path: str,
) -> None:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        errors.append(f"invalid_field:{filename}:{path}")


def _validate_common(
    errors: list[str],
    filename: str,
    fixture: str,
    payload: dict[str, Any],
) -> bool:
    _require_equal(errors, filename, payload, "fixture", fixture)
    _require_equal(errors, filename, payload, "operation", SUPPORTED_OPERATION)
    _require_equal(
        errors,
        filename,
        payload,
        "protocol_version",
        SUPPORTED_PROTOCOL_VERSION,
    )
    _require_equal(
        errors,
        filename,
        payload,
        "freecad_version",
        SUPPORTED_FREECAD_VERSION,
    )
    status = payload.get("status")
    if status != "pass":
        errors.append(f"invalid_status:{filename}")
        return False
    return True


def _canonical_response_line(response: dict[str, Any]) -> bytes:
    return (
        json.dumps(
            response,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
        + b"\n"
    )


def _validate_inspection_response(
    errors: list[str],
    filename: str,
    response: dict[str, Any],
) -> bool:
    try:
        InspectionResultEnvelope.model_validate(response)
    except ProtocolValidationError:
        errors.append(f"invalid_schema:{filename}:response")
        return False
    return True


def _known_relation_keys(
    errors: list[str],
    filename: str,
    capture: dict[str, Any],
    *,
    node_ids: list[str],
    total_objects: int,
) -> tuple[set[tuple[int, int]], list[tuple[str, str, str]]] | None:
    returned_ids = capture.get("returned_native_object_ids")
    relations = capture.get("known_direct_relations")
    if (
        not isinstance(returned_ids, list)
        or len(returned_ids) != len(node_ids)
        or not all(isinstance(value, str) for value in returned_ids)
        or len(returned_ids) != len(set(returned_ids))
        or set(returned_ids) != set(node_ids)
    ):
        errors.append(f"invalid_relation:{filename}:capture.returned_native_object_ids")
        return None
    if not isinstance(relations, list):
        errors.append(f"invalid_field:{filename}:capture.known_direct_relations")
        return None
    relation_keys: set[tuple[int, int]] = set()
    for index, relation in enumerate(relations):
        if not isinstance(relation, dict) or set(relation) != {
            "source_native_index",
            "target_native_index",
        }:
            errors.append(f"invalid_field:{filename}:capture.known_direct_relations.{index}")
            continue
        source = relation.get("source_native_index")
        target = relation.get("target_native_index")
        if not _is_int(source) or not _is_int(target):
            errors.append(f"invalid_relation:{filename}:capture.known_direct_relations.{index}")
            continue
        source = cast(int, source)
        target = cast(int, target)
        if not 0 <= source < len(node_ids) or not 0 <= target < total_objects or source == target:
            errors.append(f"invalid_relation:{filename}:capture.known_direct_relations.{index}")
            continue
        relation_keys.add((source, target))
    if len(relation_keys) != len(relations):
        errors.append(f"invalid_relation:{filename}:capture.known_direct_relations")
        return None
    expected_edges = sorted(
        (
            returned_ids[source],
            returned_ids[target],
            "depends_on",
        )
        for source, target in relation_keys
        if target < len(returned_ids)
    )[:MAX_GRAPH_EDGES]
    return relation_keys, expected_edges


def _validate_graph_response(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    response = payload.get("response")
    capture = payload.get("capture")
    if not isinstance(response, dict):
        errors.append(f"invalid_field:{filename}:response")
        return
    if not isinstance(capture, dict):
        errors.append(f"invalid_field:{filename}:capture")
        return
    if not _validate_inspection_response(errors, filename, response):
        return
    _require_equal(
        errors,
        filename,
        response,
        "protocol_version",
        SUPPORTED_PROTOCOL_VERSION,
    )
    _require_equal(errors, filename, response, "ok", True)
    _require_equal(errors, filename, response, "error", None)
    if not isinstance(response.get("request_id"), str) or not response["request_id"]:
        errors.append(f"invalid_field:{filename}:response.request_id")
    graph = response.get("result")
    if not isinstance(graph, dict):
        errors.append(f"invalid_field:{filename}:response.result")
        return
    try:
        DependencyGraphSummary.model_validate(graph)
    except ProtocolValidationError:
        errors.append(f"invalid_schema:{filename}:response.result")
        return
    _require_equal(
        errors,
        filename,
        graph,
        "schema_version",
        SUPPORTED_GRAPH_SCHEMA_VERSION,
    )
    _require_equal(
        errors,
        filename,
        graph,
        "edge_direction",
        "dependent_to_dependency",
    )
    _require_equal(errors, filename, graph, "ordering", "object_id_ascending")
    document_id = graph.get("document_id")
    snapshot_id = graph.get("snapshot_id")
    _require_id(errors, filename, document_id, DOCUMENT_ID_PATTERN, "result.document_id")
    _require_id(errors, filename, snapshot_id, SNAPSHOT_ID_PATTERN, "result.snapshot_id")

    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if not isinstance(nodes, list) or len(nodes) > MAX_GRAPH_NODES:
        errors.append(f"invalid_field:{filename}:result.nodes")
        return
    if not isinstance(edges, list) or len(edges) > MAX_GRAPH_EDGES:
        errors.append(f"invalid_field:{filename}:result.edges")
        return

    node_ids: list[str] = []
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"invalid_field:{filename}:result.nodes.{index}")
            continue
        object_id = node.get("object_id")
        _require_id(
            errors,
            filename,
            object_id,
            OBJECT_ID_PATTERN,
            f"result.nodes.{index}.object_id",
        )
        if isinstance(object_id, str):
            node_ids.append(object_id)
        if node.get("document_id") != document_id:
            errors.append(f"invalid_relation:{filename}:node_document_id")
        if not isinstance(node.get("label"), str) or not node["label"]:
            errors.append(f"invalid_field:{filename}:result.nodes.{index}.label")
        if not isinstance(node.get("type_id"), str) or not node["type_id"]:
            errors.append(f"invalid_field:{filename}:result.nodes.{index}.type_id")
    if node_ids != sorted(node_ids) or len(node_ids) != len(set(node_ids)):
        errors.append(f"invalid_relation:{filename}:node_order_or_uniqueness")

    edge_keys: list[tuple[str, str, str]] = []
    known_nodes = set(node_ids)
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            errors.append(f"invalid_field:{filename}:result.edges.{index}")
            continue
        source = edge.get("source_object_id")
        target = edge.get("target_object_id")
        relation = edge.get("relation")
        if relation != "depends_on":
            errors.append(f"invalid_field:{filename}:result.edges.{index}.relation")
        if not isinstance(source, str) or not isinstance(target, str):
            errors.append(f"invalid_field:{filename}:result.edges.{index}.endpoint")
            continue
        if source == target:
            errors.append(f"invalid_relation:{filename}:self_edge")
        if source not in known_nodes or target not in known_nodes:
            errors.append(f"invalid_relation:{filename}:dangling_edge")
        edge_keys.append((source, target, str(relation)))
    if edge_keys != sorted(edge_keys) or len(edge_keys) != len(set(edge_keys)):
        errors.append(f"invalid_relation:{filename}:edge_order_or_uniqueness")

    total_objects = capture.get("total_object_count")
    if not _is_int(total_objects):
        errors.append(f"invalid_field:{filename}:capture.total_object_count")
        return
    total_objects = cast(int, total_objects)
    if total_objects < len(nodes):
        errors.append(f"invalid_field:{filename}:capture.total_object_count")
        return
    relation_data = _known_relation_keys(
        errors,
        filename,
        capture,
        node_ids=node_ids,
        total_objects=total_objects,
    )
    if relation_data is None:
        return
    known_relations, expected_edges = relation_data
    if edge_keys != expected_edges:
        errors.append(f"invalid_relation:{filename}:captured_edge_fingerprint")
    known_edges = len(known_relations)
    page = graph.get("page")
    truncation = graph.get("truncation")
    if not isinstance(page, dict) or not isinstance(truncation, dict):
        errors.append(f"invalid_field:{filename}:result.metadata")
        return
    expected_omitted_nodes = total_objects - len(nodes)
    expected_omitted_edges = known_edges - len(edges)
    expected_object_truncated = expected_omitted_nodes > 0
    expected_edge_truncated = expected_omitted_edges > 0
    for path, expected in (
        ("limit", MAX_GRAPH_NODES),
        ("returned_count", len(nodes)),
        ("pagination_supported", False),
        ("next_cursor", None),
    ):
        if page.get(path, _MISSING) != expected:
            errors.append(f"invalid_field:{filename}:result.page.{path}")
    expected_truncation = {
        "truncated": expected_object_truncated or expected_edge_truncated,
        "object_limit_reached": expected_object_truncated,
        "edge_limit_reached": expected_edge_truncated,
        "omitted_node_count": (expected_omitted_nodes if expected_object_truncated else None),
        "omitted_edge_count": (expected_omitted_edges if expected_edge_truncated else None),
    }
    for field, expected in expected_truncation.items():
        if truncation.get(field, _MISSING) != expected:
            errors.append(f"invalid_relation:{filename}:truncation.{field}")

    encoded = _canonical_response_line(response)
    measured = payload.get("response_line_bytes_including_newline")
    if measured != len(encoded):
        errors.append(f"invalid_relation:{filename}:response_line_bytes")
    if len(encoded) > MAX_RESPONSE_BYTES:
        errors.append(f"response_oversize:{filename}")


def _validate_environment(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    for field, expected in (
        ("freecad_python_version", SUPPORTED_FREECAD_PYTHON_VERSION),
        ("occt_version", SUPPORTED_OCCT_VERSION),
        ("pyside_version", SUPPORTED_PYSIDE_VERSION),
        ("qt_version", SUPPORTED_QT_VERSION),
        ("architecture", "x86_64"),
        ("staged_addon_hashes_match", True),
        ("commands_registered", True),
        ("listener_count", 1),
        ("runtime_error_count", 0),
    ):
        _require_equal(errors, filename, payload, field, expected)
    operating_system = payload.get("operating_system")
    if not isinstance(operating_system, str) or "Windows 11" not in operating_system:
        errors.append(f"invalid_field:{filename}:operating_system")


def _validate_api_map(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    for field in (
        "out_list_present",
        "out_list_exact_builtin_sequence",
        "direct_non_recursive_observation",
        "reads_non_mutating",
        "callback_revision_advanced",
    ):
        _require_equal(errors, filename, payload, field, True)
    _require_equal(errors, filename, payload, "production_api", "OutList")
    _require_equal(errors, filename, payload, "in_list_read_by_production", False)
    _require_equal(errors, filename, payload, "recursive_api_read_by_production", False)


def _validate_no_active(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    response = payload.get("response")
    if not isinstance(response, dict):
        errors.append(f"invalid_field:{filename}:response")
        return
    if not _validate_inspection_response(errors, filename, response):
        return
    _require_equal(errors, filename, response, "ok", False)
    _require_equal(errors, filename, response, "result", None)
    _require_equal(errors, filename, response, "error.code", "NO_ACTIVE_DOCUMENT")
    _require_equal(errors, filename, response, "error.retryable", True)
    _require_equal(
        errors,
        filename,
        response,
        "error.message_code",
        "no_active_document",
    )
    measured = payload.get("response_line_bytes_including_newline")
    encoded = _canonical_response_line(response)
    if measured != len(encoded) or len(encoded) > MAX_RESPONSE_BYTES:
        errors.append(f"invalid_relation:{filename}:response_line_bytes")


def _validate_identity_lifecycle(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    before = payload.get("before")
    label = payload.get("after_label_change")
    recreated = payload.get("after_delete_recreate")
    if not all(isinstance(value, dict) for value in (before, label, recreated)):
        errors.append(f"invalid_field:{filename}:identity_samples")
        return
    assert isinstance(before, dict)
    assert isinstance(label, dict)
    assert isinstance(recreated, dict)
    for path, sample in (
        ("before", before),
        ("after_label_change", label),
        ("after_delete_recreate", recreated),
    ):
        _require_id(errors, filename, sample.get("document_id"), DOCUMENT_ID_PATTERN, path)
        _require_id(errors, filename, sample.get("object_id"), OBJECT_ID_PATTERN, path)
        _require_id(errors, filename, sample.get("snapshot_id"), SNAPSHOT_ID_PATTERN, path)
    if before.get("document_id") != label.get("document_id"):
        errors.append(f"invalid_relation:{filename}:label_document_id")
    if before.get("object_id") != label.get("object_id"):
        errors.append(f"invalid_relation:{filename}:label_object_id")
    if before.get("snapshot_id") == label.get("snapshot_id"):
        errors.append(f"invalid_relation:{filename}:label_snapshot_not_fresh")
    if before.get("object_id") == recreated.get("object_id"):
        errors.append(f"invalid_relation:{filename}:recreated_object_id_reused")
    _require_equal(errors, filename, payload, "graph_list_ids_aligned", True)
    _require_equal(errors, filename, payload, "name_change_invalidated_identity", True)
    _require_equal(errors, filename, payload, "callback_revision_advanced", True)


def _validate_label_rename(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    before = payload.get("before")
    after = payload.get("after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        errors.append(f"invalid_field:{filename}:identity_samples")
        return
    for path, sample in (("before", before), ("after", after)):
        _require_id(errors, filename, sample.get("object_id"), OBJECT_ID_PATTERN, path)
        _require_id(errors, filename, sample.get("snapshot_id"), SNAPSHOT_ID_PATTERN, path)
    if before.get("object_id") != after.get("object_id"):
        errors.append(f"invalid_relation:{filename}:object_id_changed")
    if before.get("snapshot_id") == after.get("snapshot_id"):
        errors.append(f"invalid_relation:{filename}:snapshot_not_fresh")
    _require_equal(errors, filename, payload, "label_changed", True)


def _validate_delete_recreate(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    before = payload.get("before")
    after = payload.get("after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        errors.append(f"invalid_field:{filename}:identity_samples")
        return
    _require_id(
        errors,
        filename,
        before.get("object_id"),
        OBJECT_ID_PATTERN,
        "before.object_id",
    )
    _require_id(
        errors,
        filename,
        after.get("object_id"),
        OBJECT_ID_PATTERN,
        "after.object_id",
    )
    if before.get("object_id") == after.get("object_id"):
        errors.append(f"invalid_relation:{filename}:object_id_reused")
    _require_equal(errors, filename, payload, "old_id_reappeared", False)
    _require_equal(errors, filename, payload, "lifecycle_epoch_changed", True)


def _validate_samples(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
    *,
    expected_count: int | None,
) -> None:
    samples = payload.get("samples")
    if not isinstance(samples, list) or not samples:
        errors.append(f"invalid_field:{filename}:samples")
        return
    request_count = payload.get("request_count")
    success_count = payload.get("success_count")
    if not _is_int(request_count) or request_count != len(samples):
        errors.append(f"invalid_relation:{filename}:request_count")
    if expected_count is not None and request_count != expected_count:
        errors.append(f"invalid_relation:{filename}:expected_request_count")
    if success_count != len(samples):
        errors.append(f"invalid_relation:{filename}:success_count")
    request_ids: list[str] = []
    snapshots: list[str] = []
    document_ids: list[str] = []
    object_sets: list[tuple[str, ...]] = []
    elapsed: list[int | float] = []
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            errors.append(f"invalid_field:{filename}:samples.{index}")
            continue
        request_id = sample.get("request_id")
        if not isinstance(request_id, str) or not request_id:
            errors.append(f"invalid_field:{filename}:samples.{index}.request_id")
        else:
            request_ids.append(request_id)
        snapshot = sample.get("snapshot_id")
        document = sample.get("document_id")
        objects = sample.get("object_ids")
        duration = sample.get("elapsed_ms")
        _require_id(
            errors,
            filename,
            snapshot,
            SNAPSHOT_ID_PATTERN,
            f"samples.{index}.snapshot_id",
        )
        _require_id(
            errors,
            filename,
            document,
            DOCUMENT_ID_PATTERN,
            f"samples.{index}.document_id",
        )
        if isinstance(snapshot, str):
            snapshots.append(snapshot)
        if isinstance(document, str):
            document_ids.append(document)
        if (
            not isinstance(objects, list)
            or any(
                not isinstance(value, str) or OBJECT_ID_PATTERN.fullmatch(value) is None
                for value in objects
            )
            or objects != sorted(objects)
        ):
            errors.append(f"invalid_field:{filename}:samples.{index}.object_ids")
        else:
            object_sets.append(tuple(objects))
        if not _is_number(duration):
            errors.append(f"invalid_field:{filename}:samples.{index}.elapsed_ms")
        else:
            duration = cast(int | float, duration)
            if duration < 0:
                errors.append(f"invalid_field:{filename}:samples.{index}.elapsed_ms")
            else:
                elapsed.append(duration)
    if len(request_ids) != len(set(request_ids)):
        errors.append(f"invalid_relation:{filename}:request_correlation")
    if len(snapshots) != len(set(snapshots)):
        errors.append(f"invalid_relation:{filename}:snapshot_freshness")
    if len(set(document_ids)) != 1 or len(set(object_sets)) != 1:
        errors.append(f"invalid_relation:{filename}:identity_stability")
    total_elapsed = payload.get("total_elapsed_ms")
    maximum_elapsed = payload.get("maximum_elapsed_ms")
    if elapsed and total_elapsed != sum(elapsed):
        errors.append(f"invalid_relation:{filename}:total_elapsed_ms")
    if elapsed and maximum_elapsed != max(elapsed):
        errors.append(f"invalid_relation:{filename}:maximum_elapsed_ms")
    _require_equal(errors, filename, payload, "deadlock_detected", False)


def _validate_bounds(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    high_node = payload.get("high_node")
    high_edge = payload.get("high_edge")
    byte_boundary = payload.get("byte_boundary")
    if not all(isinstance(value, dict) for value in (high_node, high_edge, byte_boundary)):
        errors.append(f"invalid_field:{filename}:bounds_sections")
        return
    assert isinstance(high_node, dict)
    assert isinstance(high_edge, dict)
    assert isinstance(byte_boundary, dict)
    if high_node.get("status") != "reproduced":
        errors.append(f"invalid_field:{filename}:high_node.status")
    returned_nodes = high_node.get("returned_node_count")
    total_nodes = high_node.get("total_object_count")
    if not _is_int(returned_nodes) or not _is_int(total_nodes):
        errors.append(f"invalid_relation:{filename}:high_node_counts")
    else:
        returned_nodes = cast(int, returned_nodes)
        total_nodes = cast(int, total_nodes)
        if returned_nodes != MAX_GRAPH_NODES or total_nodes != MAX_GRAPH_NODES + 1:
            errors.append(f"invalid_relation:{filename}:high_node_counts")
    _validate_graph_response(errors, filename, high_node)
    high_node_result = _value_at(high_node, "response.result.nodes")
    high_node_total = _value_at(high_node, "capture.total_object_count")
    if (
        not isinstance(high_node_result, list)
        or len(high_node_result) != MAX_GRAPH_NODES
        or high_node_total != MAX_GRAPH_NODES + 1
    ):
        errors.append(f"invalid_relation:{filename}:high_node_evidence")
    high_edge_status = high_edge.get("status")
    if high_edge_status == "reproduced":
        returned_edges = high_edge.get("returned_edge_count")
        known_edges = high_edge.get("known_edge_count")
        omitted_edges = high_edge.get("omitted_edge_count")
        if not _is_int(returned_edges) or not _is_int(known_edges) or not _is_int(omitted_edges):
            errors.append(f"invalid_relation:{filename}:high_edge_counts")
        else:
            returned_edges = cast(int, returned_edges)
            known_edges = cast(int, known_edges)
            omitted_edges = cast(int, omitted_edges)
            if (
                returned_edges != MAX_GRAPH_EDGES
                or known_edges != MAX_GRAPH_EDGES + 1
                or omitted_edges != 1
            ):
                errors.append(f"invalid_relation:{filename}:high_edge_counts")
        _validate_dense_relation_fingerprint(errors, filename, high_edge)
    elif high_edge_status == "not_reproduced":
        reason = high_edge.get("reason_code")
        automated_tests = high_edge.get("automated_boundary_tests")
        if (
            not isinstance(reason, str)
            or not reason
            or not isinstance(automated_tests, list)
            or not automated_tests
            or not all(isinstance(item, str) and item for item in automated_tests)
        ):
            errors.append(f"invalid_field:{filename}:high_edge_not_reproduced")
    else:
        errors.append(f"invalid_field:{filename}:high_edge.status")
    _validate_boundary_pair(errors, filename, byte_boundary, "byte_boundary")
    _require_equal(errors, filename, payload, "relation_source_limit", 500)
    _require_equal(errors, filename, payload, "relation_phase_limit", 4_096)


def _validate_edge_limit(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    high_edge = payload.get("high_edge")
    if not isinstance(high_edge, dict):
        errors.append(f"invalid_field:{filename}:high_edge")
        return
    status = high_edge.get("status")
    if status == "reproduced":
        returned = high_edge.get("returned_edge_count")
        known = high_edge.get("known_edge_count")
        omitted = high_edge.get("omitted_edge_count")
        if not _is_int(returned) or not _is_int(known) or not _is_int(omitted):
            errors.append(f"invalid_relation:{filename}:high_edge_counts")
            return
        returned = cast(int, returned)
        known = cast(int, known)
        omitted = cast(int, omitted)
        if returned != MAX_GRAPH_EDGES or known != MAX_GRAPH_EDGES + 1 or omitted != 1:
            errors.append(f"invalid_relation:{filename}:high_edge_counts")
        _validate_dense_relation_fingerprint(errors, filename, high_edge)
    elif status == "not_reproduced":
        reason = high_edge.get("reason_code")
        tests = high_edge.get("automated_boundary_tests")
        if (
            not isinstance(reason, str)
            or not reason
            or not isinstance(tests, list)
            or not tests
            or not all(isinstance(item, str) and item for item in tests)
        ):
            errors.append(f"invalid_field:{filename}:high_edge_not_reproduced")
    else:
        errors.append(f"invalid_field:{filename}:high_edge.status")


def _validate_dense_relation_fingerprint(
    errors: list[str],
    filename: str,
    section: dict[str, Any],
) -> None:
    relations = section.get("known_direct_relations")
    if not isinstance(relations, list):
        errors.append(f"invalid_field:{filename}:high_edge.known_direct_relations")
        return
    keys: set[tuple[int, int]] = set()
    for index, relation in enumerate(relations):
        if not isinstance(relation, dict) or set(relation) != {
            "source_native_index",
            "target_native_index",
        }:
            errors.append(f"invalid_field:{filename}:high_edge.known_direct_relations.{index}")
            continue
        source = relation.get("source_native_index")
        target = relation.get("target_native_index")
        if not _is_int(source) or not _is_int(target):
            errors.append(f"invalid_relation:{filename}:high_edge.known_direct_relations.{index}")
            continue
        source = cast(int, source)
        target = cast(int, target)
        if (
            not 0 <= source < MAX_GRAPH_NODES
            or not 0 <= target < MAX_GRAPH_NODES
            or source == target
        ):
            errors.append(f"invalid_relation:{filename}:high_edge.known_direct_relations.{index}")
            continue
        keys.add((source, target))
    if len(keys) != MAX_GRAPH_EDGES + 1 or len(keys) != len(relations):
        errors.append(f"invalid_relation:{filename}:high_edge.known_direct_relations")


def _validate_boundary_pair(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
    path: str,
) -> None:
    accepted_response = payload.get("accepted_response")
    next_response = payload.get("next_candidate_response")
    if not isinstance(accepted_response, dict) or not isinstance(next_response, dict):
        errors.append(f"invalid_field:{filename}:{path}.responses")
        return
    try:
        accepted_envelope = InspectionResultEnvelope.model_validate(accepted_response)
        next_envelope = InspectionResultEnvelope.model_validate(next_response)
        accepted_graph = DependencyGraphSummary.model_validate(accepted_envelope.result)
        next_graph = DependencyGraphSummary.model_validate(next_envelope.result)
    except ProtocolValidationError:
        errors.append(f"invalid_schema:{filename}:{path}.responses")
        return
    accepted = payload.get("accepted_line_bytes_including_newline")
    rejected = payload.get("next_line_bytes_including_newline")
    if not _is_int(accepted) or not _is_int(rejected):
        errors.append(f"invalid_relation:{filename}:{path}.bytes")
        return
    accepted = cast(int, accepted)
    rejected = cast(int, rejected)
    if (
        accepted != len(_canonical_response_line(accepted_response))
        or rejected != len(_canonical_response_line(next_response))
        or not 0 < accepted <= MAX_RESPONSE_BYTES < rejected
    ):
        errors.append(f"invalid_relation:{filename}:{path}.bytes")
    if (
        accepted_envelope.request_id != next_envelope.request_id
        or accepted_graph.document_id != next_graph.document_id
        or accepted_graph.snapshot_id != next_graph.snapshot_id
    ):
        errors.append(f"invalid_relation:{filename}:{path}.identity")
    accepted_node_ids = [str(node.object_id) for node in accepted_graph.nodes]
    next_node_ids = [str(node.object_id) for node in next_graph.nodes]
    accepted_edges = [edge.model_dump(mode="json") for edge in accepted_graph.edges]
    next_edges = [edge.model_dump(mode="json") for edge in next_graph.edges]
    adjacent_node_prefix = (
        len(next_node_ids) == len(accepted_node_ids) + 1
        and set(accepted_node_ids).issubset(next_node_ids)
        and set(
            json.dumps(edge, sort_keys=True, separators=(",", ":")) for edge in accepted_edges
        ).issubset(json.dumps(edge, sort_keys=True, separators=(",", ":")) for edge in next_edges)
    )
    adjacent_edge_prefix = (
        next_node_ids == accepted_node_ids
        and len(next_edges) == len(accepted_edges) + 1
        and set(
            json.dumps(edge, sort_keys=True, separators=(",", ":")) for edge in accepted_edges
        ).issubset(json.dumps(edge, sort_keys=True, separators=(",", ":")) for edge in next_edges)
    )
    if not adjacent_node_prefix and not adjacent_edge_prefix:
        errors.append(f"invalid_relation:{filename}:{path}.adjacency")


def _validate_response_boundary(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    _validate_boundary_pair(errors, filename, payload, "response_boundary")
    _require_equal(errors, filename, payload, "single_write_count", 1)
    _require_equal(errors, filename, payload, "oversize_write_count", 0)


def _validate_callback(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    for field in (
        "binding_attached",
        "callback_on_gui_thread",
        "revision_advanced",
        "label_preserved_object_id",
        "name_invalidated_object_id",
        "stop_detached_binding",
        "old_generation_isolated",
    ):
        _require_equal(errors, filename, payload, field, True)


def _validate_restart(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
) -> None:
    before = payload.get("before")
    after = payload.get("after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        errors.append(f"invalid_field:{filename}:restart_samples")
        return
    for field, pattern in (
        ("identity_session_id", IDENTITY_ID_PATTERN),
        ("document_id", DOCUMENT_ID_PATTERN),
        ("object_id", OBJECT_ID_PATTERN),
    ):
        _require_id(errors, filename, before.get(field), pattern, f"before.{field}")
        _require_id(errors, filename, after.get(field), pattern, f"after.{field}")
        if before.get(field) == after.get(field):
            errors.append(f"invalid_relation:{filename}:{field}_not_fresh")
    for field in (
        "coordinator_changed",
        "observer_changed",
        "dispatcher_changed",
        "server_changed",
    ):
        _require_equal(errors, filename, payload, field, True)
    for field, expected in (
        ("old_generation_result_delivered", False),
        ("listener_count_after_stop", 0),
        ("observer_detached", True),
        ("process_cleanup_complete", True),
    ):
        _require_equal(errors, filename, payload, field, expected)


def _validate_non_mutation(
    errors: list[str],
    filename: str,
    payload: dict[str, Any],
    *,
    after: bool,
) -> None:
    comparison_id = payload.get("comparison_id")
    observations = payload.get("observations")
    if not isinstance(comparison_id, str) or not comparison_id:
        errors.append(f"invalid_field:{filename}:comparison_id")
    if not isinstance(observations, dict):
        errors.append(f"invalid_field:{filename}:observations")
        return
    if set(observations) != NON_MUTATION_OBSERVATIONS:
        errors.append(f"invalid_relation:{filename}:observation_inventory")
    if any(value is None for value in observations.values()):
        errors.append(f"invalid_field:{filename}:observations")
    if after:
        _require_equal(errors, filename, payload, "mutation_detected", False)
        _require_equal(errors, filename, payload, "observable_differences", [])


def _validate_cross_file(
    errors: list[str],
    payloads: dict[str, dict[str, Any]],
) -> None:
    before = payloads.get("non-mutation-before.json")
    after = payloads.get("non-mutation-after.json")
    if before is None or after is None:
        return
    if before.get("comparison_id") != after.get("comparison_id"):
        errors.append("comparison_mismatch:non-mutation")
    if before.get("observations") != after.get("observations"):
        errors.append("observation_mismatch:non-mutation")


def _scan_sensitive_artifacts(evidence_dir: Path) -> list[str]:
    findings: list[str] = []
    marker_words = (
        "OPENCAD_BRIDGE_" + "TOKEN",
        "to" + "ken",
        "author" + "ization",
        "bear" + "er",
        "trace" + "back",
    )
    patterns = [
        ("sensitive_marker", re.compile("|".join(re.escape(item) for item in marker_words), re.I)),
        (
            "local_path",
            re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]|/home/", re.I),
        ),
        ("memory_address", re.compile(r"0x[0-9a-f]+", re.I)),
        ("hex_secret", re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", re.I)),
        (
            "long_secret_like",
            re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43,}(?![A-Za-z0-9_-])"),
        ),
    ]
    for path in sorted(item for item in evidence_dir.rglob("*") if item.is_file()):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            findings.append(f"unreadable_artifact:{path.name}")
            continue
        searchable_text = OPAQUE_ID_SCAN_PATTERN.sub(
            "opaque_id",
            text.replace("\\\\", "\\"),
        )
        for label, pattern in patterns:
            if pattern.search(searchable_text):
                findings.append(f"sanitation:{path.name}:{label}")
    return findings


def _validate_report(errors: list[str], evidence_dir: Path, allow_pending: bool) -> None:
    path = evidence_dir / REQUIRED_REPORT
    if not path.is_file():
        errors.append(f"missing:{REQUIRED_REPORT}")
        return
    text = path.read_text(encoding="utf-8")
    if PENDING_MARKER in text:
        if not allow_pending:
            errors.append(f"pending:{REQUIRED_REPORT}")
        return
    for heading in (
        "## API capability map",
        "## Fixture results",
        "## Before and after comparison",
        "## Bounds and latency",
        "## Cleanup",
        "## Evidence scan",
        "## Final result",
    ):
        if heading not in text:
            errors.append(f"missing_report_section:{heading}")
    expected_values = {
        "Final result": "PASS",
        "Evidence scan result": "PASS",
        "Listener cleanup": "PASS",
        "Observer detach": "PASS",
        "Process cleanup": "PASS",
        "Runtime errors": "NONE",
    }
    for label, expected in expected_values.items():
        values = re.findall(
            rf"^{re.escape(label)}:\s*(.*?)\s*$",
            text,
            flags=re.MULTILINE,
        )
        if values != [expected]:
            errors.append(f"invalid_report_result:{label.lower().replace(' ', '_')}")
    commands = re.findall(
        r"^Evidence scan command:\s*(.*?)\s*$",
        text,
        flags=re.MULTILINE,
    )
    if len(commands) != 1 or not commands[0].strip():
        errors.append("missing_report_value:evidence_scan_command")


def validate_evidence(
    evidence_dir: Path = DEFAULT_EVIDENCE_DIR,
    *,
    allow_pending: bool = False,
) -> list[str]:
    errors: list[str] = []
    payloads: dict[str, dict[str, Any]] = {}
    for filename, fixture in REQUIRED_JSON_FIXTURES.items():
        path = evidence_dir / filename
        if not path.is_file():
            errors.append(f"missing:{filename}")
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            errors.append(f"invalid_json:{filename}")
            continue
        if not isinstance(payload, dict):
            errors.append(f"not_object:{filename}")
            continue
        if payload.get("status") == PENDING_MARKER:
            if not allow_pending:
                errors.append(f"pending:{filename}")
            continue
        if not _validate_common(errors, filename, fixture, payload):
            continue
        if fixture == "environment":
            _validate_environment(errors, filename, payload)
        elif fixture == "api_capability_map":
            _validate_api_map(errors, filename, payload)
        elif fixture == "no_active_document":
            _validate_no_active(errors, filename, payload)
        elif fixture in GRAPH_FIXTURES:
            _validate_graph_response(errors, filename, payload)
            if fixture == "empty_graph":
                _require_equal(
                    errors,
                    filename,
                    payload,
                    "capture.total_object_count",
                    0,
                )
            elif fixture == "one_edge":
                result = _value_at(payload, "response.result.edges")
                if not isinstance(result, list) or len(result) != 1:
                    errors.append(f"invalid_relation:{filename}:one_edge_count")
            elif fixture == "heterogeneous_graph":
                result = _value_at(payload, "response.result.nodes")
                if not isinstance(result, list) or len(result) < 2:
                    errors.append(f"invalid_relation:{filename}:heterogeneous_nodes")
            elif fixture == "outlist_semantics":
                _require_equal(
                    errors,
                    filename,
                    payload,
                    "semantic_scope",
                    "default_direct_outlist_only",
                )
                _require_equal(errors, filename, payload, "transitive_read", False)
            elif fixture == "outside_prefix_target":
                omitted = _value_at(
                    payload,
                    "response.result.truncation.omitted_edge_count",
                )
                if not _is_int(omitted) or omitted <= 0:
                    errors.append(f"invalid_relation:{filename}:outside_omission")
                _require_equal(errors, filename, payload, "outside_target_id_issued", False)
            elif fixture == "duplicate_dedup":
                raw_count = payload.get("raw_relation_count")
                known_relations = _value_at(payload, "capture.known_direct_relations")
                if not _is_int(raw_count) or not isinstance(known_relations, list):
                    errors.append(f"invalid_relation:{filename}:deduplication")
                elif cast(int, raw_count) <= len(known_relations):
                    errors.append(f"invalid_relation:{filename}:deduplication")
        elif fixture == "identity_lifecycle":
            _validate_identity_lifecycle(errors, filename, payload)
        elif fixture == "repeated_100":
            _validate_samples(errors, filename, payload, expected_count=100)
        elif fixture == "concurrent_burst":
            _validate_samples(errors, filename, payload, expected_count=None)
        elif fixture == "bounds":
            _validate_bounds(errors, filename, payload)
        elif fixture == "restart":
            _validate_restart(errors, filename, payload)
        elif fixture == "label_rename":
            _validate_label_rename(errors, filename, payload)
        elif fixture == "delete_recreate":
            _validate_delete_recreate(errors, filename, payload)
        elif fixture == "edge_limit":
            _validate_edge_limit(errors, filename, payload)
        elif fixture == "response_size_boundary":
            _validate_response_boundary(errors, filename, payload)
        elif fixture == "callback":
            _validate_callback(errors, filename, payload)
        elif fixture == "restart_identity":
            _validate_restart(errors, filename, payload)
        elif fixture == "non_mutation_before":
            _validate_non_mutation(errors, filename, payload, after=False)
        elif fixture == "non_mutation_after":
            _validate_non_mutation(errors, filename, payload, after=True)
        payloads[filename] = payload
    _validate_cross_file(errors, payloads)
    _validate_report(errors, evidence_dir, allow_pending)
    errors.extend(_scan_sensitive_artifacts(evidence_dir))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument("--allow-pending", action="store_true")
    args = parser.parse_args()
    errors = validate_evidence(args.evidence_dir, allow_pending=args.allow_pending)
    if errors:
        for error in errors:
            print(error)
        return 1
    print("006E dependency evidence validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
