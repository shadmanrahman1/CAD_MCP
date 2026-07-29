from __future__ import annotations

import json

import pytest
from opencad_protocol import (
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
    DependencyEdge,
    DependencyGraphSummary,
    DependencyNode,
    DocumentGetDependencyGraphRequest,
)
from opencad_protocol.identity import (
    DocumentSessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.inspection import PageMetadata, TruncationMetadata
from opencad_protocol.inspection_errors import InspectionResultEnvelope
from opencad_protocol.limits import MAX_GRAPH_NODES
from opencad_protocol.validation import ProtocolValidationError


def _id(prefix: str, value: int) -> str:
    return f"{prefix}{value:022d}"


@pytest.mark.parametrize(
    "payload",
    [None, [], "", "dependency", 0, 1, False, True, {"limit": 1}],
)
def test_dependency_request_rejects_nonempty_or_nonobject_params(payload: object) -> None:
    with pytest.raises(ProtocolValidationError):
        DocumentGetDependencyGraphRequest.model_validate(payload)


def test_dependency_request_accepts_only_exact_empty_object() -> None:
    request = DocumentGetDependencyGraphRequest.model_validate({})

    assert DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD == "document.get_dependency_graph"
    assert request.model_dump(mode="json") == {}


def test_frozen_dependency_graph_has_exact_canonical_wire_shape() -> None:
    document_id = DocumentSessionId(_id("doc_", 1))
    source_id = ObjectSessionId(_id("obj_", 1))
    target_id = ObjectSessionId(_id("obj_", 2))
    graph = DependencyGraphSummary(
        document_id=document_id,
        snapshot_id=InspectionSnapshotId(_id("snap_", 1)),
        nodes=(
            DependencyNode(
                object_id=source_id,
                document_id=document_id,
                label="Pad",
                type_id="PartDesign::Feature",
            ),
            DependencyNode(
                object_id=target_id,
                document_id=document_id,
                label="Sketch",
                type_id="Sketcher::SketchObject",
            ),
        ),
        edges=(
            DependencyEdge(
                source_object_id=source_id,
                target_object_id=target_id,
            ),
        ),
        page=PageMetadata(
            limit=MAX_GRAPH_NODES,
            returned_count=2,
            pagination_supported=False,
            next_cursor=None,
        ),
        truncation=TruncationMetadata(
            truncated=False,
            object_limit_reached=False,
            edge_limit_reached=False,
            omitted_node_count=None,
            omitted_edge_count=None,
        ),
    )
    envelope = InspectionResultEnvelope(
        request_id="dependency-wire",
        ok=True,
        result=graph.model_dump(mode="json"),
        error=None,
    )

    wire = json.loads(envelope.model_dump_json())
    assert list(wire["result"]) == [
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
    assert wire["result"]["edge_direction"] == "dependent_to_dependency"
    assert wire["result"]["edges"] == [
        {
            "source_object_id": str(source_id),
            "target_object_id": str(target_id),
            "relation": "depends_on",
        }
    ]
    assert DependencyGraphSummary.model_validate(wire["result"]) == graph
