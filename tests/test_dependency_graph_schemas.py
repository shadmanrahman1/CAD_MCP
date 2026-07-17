from __future__ import annotations

import json

import pytest
from opencad_protocol.dependency_graph import (
    DEPENDENCY_RELATION,
    EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY,
    GRAPH_ORDERING_OBJECT_ID_ASCENDING,
    DependencyEdge,
    DependencyGraphSummary,
    DependencyNode,
)
from opencad_protocol.identity import DocumentSessionId, InspectionSnapshotId, ObjectSessionId
from opencad_protocol.inspection import PageMetadata, TruncationMetadata
from opencad_protocol.limits import MAX_GRAPH_EDGES, MAX_GRAPH_NODES
from opencad_protocol.validation import ProtocolValidationError


def _document_id(index: int) -> str:
    return f"doc_{index:022d}"


def _snapshot_id(index: int) -> str:
    return f"snap_{index:022d}"


def _object_id(index: int) -> str:
    return f"obj_{index:022d}"


DOC_ID = DocumentSessionId(_document_id(1))
OTHER_DOC_ID = DocumentSessionId(_document_id(2))
SNAP_ID = InspectionSnapshotId(_snapshot_id(1))
BODY_ID = _object_id(1)
SKETCH_ID = _object_id(2)
PAD_ID = _object_id(3)


def node(
    object_id: str,
    label: str = "Node",
    document_id: DocumentSessionId = DOC_ID,
) -> dict[str, str]:
    return {
        "object_id": object_id,
        "document_id": str(document_id),
        "label": label,
        "type_id": "Part::Feature",
    }


def edge(source: str, target: str) -> dict[str, str]:
    return {
        "source_object_id": source,
        "target_object_id": target,
        "relation": DEPENDENCY_RELATION,
    }


def graph_payload() -> dict[str, object]:
    return {
        "schema_version": "dependency-graph/0.1",
        "document_id": str(DOC_ID),
        "snapshot_id": str(SNAP_ID),
        "edge_direction": EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY,
        "ordering": GRAPH_ORDERING_OBJECT_ID_ASCENDING,
        "nodes": [
            node(BODY_ID, "Body"),
            node(SKETCH_ID, "Sketch"),
            node(PAD_ID, "Pad"),
        ],
        "edges": [
            edge(PAD_ID, SKETCH_ID),
        ],
        "page": {
            "limit": 10,
            "returned_count": 3,
            "pagination_supported": False,
            "next_cursor": None,
        },
        "truncation": {
            "truncated": False,
            "object_limit_reached": False,
            "edge_limit_reached": False,
            "omitted_node_count": None,
            "omitted_edge_count": None,
        },
    }


def test_valid_body_sketch_pad_graph_freezes_edge_direction() -> None:
    graph = DependencyGraphSummary.model_validate(graph_payload())

    assert graph.edge_direction == EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY
    assert list(graph.model_dump(mode="json")) == [
        "schema_version",
        "document_id",
        "snapshot_id",
        "edge_direction",
        "nodes",
        "edges",
        "page",
        "truncation",
        "ordering",
    ]
    assert graph.edges == (
        DependencyEdge(
            source_object_id=ObjectSessionId(PAD_ID),
            target_object_id=ObjectSessionId(SKETCH_ID),
            relation=DEPENDENCY_RELATION,
        ),
    )
    assert graph.model_dump(mode="json") == graph_payload()


def test_graph_serialization_is_stable() -> None:
    first = DependencyGraphSummary.model_validate(graph_payload()).model_dump(mode="json")
    second = DependencyGraphSummary.model_validate(first).model_dump(mode="json")

    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_graph_rejects_unknown_fields_and_invalid_direction_or_ordering() -> None:
    payload = graph_payload()
    payload["unexpected"] = True
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    payload = graph_payload()
    payload["edges"] = [
        {
            "from_object_id": PAD_ID,
            "to_object_id": SKETCH_ID,
            "kind": DEPENDENCY_RELATION,
        }
    ]
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    payload = graph_payload()
    payload["edge_direction"] = "dependency_to_dependent"
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    payload = graph_payload()
    payload["ordering"] = "insertion_order"
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)


def test_graph_rejects_duplicate_and_noncanonical_nodes() -> None:
    payload = graph_payload()
    payload["nodes"] = [node(BODY_ID), node(BODY_ID), node(PAD_ID)]
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    payload = graph_payload()
    payload["nodes"] = [node(PAD_ID), node(SKETCH_ID), node(BODY_ID)]
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)


def test_graph_rejects_duplicate_noncanonical_dangling_and_self_edges() -> None:
    payload = graph_payload()
    payload["edges"] = [edge(PAD_ID, SKETCH_ID), edge(PAD_ID, SKETCH_ID)]
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    payload = graph_payload()
    payload["edges"] = [edge(PAD_ID, SKETCH_ID), edge(SKETCH_ID, BODY_ID)]
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    payload = graph_payload()
    payload["edges"] = [edge(PAD_ID, _object_id(99999999))]
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    with pytest.raises(ProtocolValidationError):
        DependencyEdge.model_validate(edge(PAD_ID, PAD_ID))


def test_graph_rejects_nodes_from_another_document() -> None:
    payload = graph_payload()
    payload["nodes"] = [
        node(BODY_ID, "Body"),
        node(SKETCH_ID, "Sketch"),
        node(PAD_ID, "Pad", document_id=OTHER_DOC_ID),
    ]

    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)


def test_graph_rejects_oversized_nodes_and_edges() -> None:
    payload = graph_payload()
    payload["nodes"] = [node(_object_id(index)) for index in range(MAX_GRAPH_NODES + 1)]
    payload["edges"] = []
    payload["page"] = {
        "limit": MAX_GRAPH_NODES,
        "returned_count": MAX_GRAPH_NODES,
        "pagination_supported": False,
        "next_cursor": None,
    }
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    object_ids = [_object_id(index) for index in range(50)]
    edges = sorted(
        (
            edge(source, target)
            for source in object_ids
            for target in object_ids
            if source != target
        ),
        key=lambda item: (item["source_object_id"], item["target_object_id"], item["relation"]),
    )[: MAX_GRAPH_EDGES + 1]
    payload = graph_payload()
    payload["nodes"] = [node(object_id) for object_id in object_ids]
    payload["edges"] = edges
    payload["page"] = {
        "limit": 50,
        "returned_count": 50,
        "pagination_supported": False,
        "next_cursor": None,
    }
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)


def test_graph_validates_page_and_truncation_metadata() -> None:
    payload = graph_payload()
    payload["page"] = PageMetadata(
        limit=10,
        returned_count=2,
        pagination_supported=False,
        next_cursor=None,
    ).model_dump(mode="json")
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)

    payload = graph_payload()
    payload["truncation"] = TruncationMetadata(
        truncated=True,
        object_limit_reached=True,
        omitted_node_count=25,
    ).model_dump(mode="json")
    graph = DependencyGraphSummary.model_validate(payload)
    assert graph.truncation.truncated is True

    payload = graph_payload()
    payload["page"] = {
        "limit": 10,
        "returned_count": 3,
        "pagination_supported": False,
        "next_cursor": "cursor-1",
    }
    with pytest.raises(ProtocolValidationError):
        DependencyGraphSummary.model_validate(payload)


def test_dependency_node_rejects_repr_values() -> None:
    for field, value in (
        ("label", "<Part::Feature object at 0x12345678>"),
        ("label", "Traceback (most recent call last): RuntimeError: boom"),
        ("label", "OPENCAD_BRIDGE_TOKEN=abc123"),
        ("label", "Authorization: Bearer abc123"),
        ("label", "Imported from /tmp"),
        ("type_id", "Part Design Pad"),
    ):
        payload = {
            "object_id": BODY_ID,
            "document_id": str(DOC_ID),
            "label": "Body",
            "type_id": "Part::Feature",
        }
        payload[field] = value
        with pytest.raises(ProtocolValidationError):
            DependencyNode.model_validate(payload)
