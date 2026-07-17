"""Bounded dependency graph schemas for read-only document inspection."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal, cast

from opencad_protocol.identity import DocumentSessionId, InspectionSnapshotId, ObjectSessionId
from opencad_protocol.inspection import (
    PageMetadata,
    TruncationMetadata,
    clean_bounded_text,
    clean_type_id,
)
from opencad_protocol.limits import (
    DEPENDENCY_GRAPH_SCHEMA_VERSION,
    MAX_GRAPH_EDGES,
    MAX_GRAPH_NODES,
    MAX_LABEL_LENGTH,
    MAX_TYPE_ID_LENGTH,
)
from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_string,
)

EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY = "dependent_to_dependency"
DEPENDENCY_RELATION = "depends_on"
GRAPH_ORDERING_OBJECT_ID_ASCENDING = "object_id_ascending"


@dataclass(frozen=True)
class DependencyNode:
    object_id: ObjectSessionId
    document_id: DocumentSessionId
    label: str
    type_id: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "object_id", ObjectSessionId.model_validate(self.object_id))
        object.__setattr__(self, "document_id", DocumentSessionId.model_validate(self.document_id))
        object.__setattr__(
            self,
            "label",
            clean_bounded_text(self.label, "label", max_length=MAX_LABEL_LENGTH),
        )
        object.__setattr__(
            self,
            "type_id",
            clean_type_id(self.type_id),
        )

    @classmethod
    def model_validate(cls, payload: Any) -> DependencyNode:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "DependencyNode")
        reject_unknown_fields(
            mapping,
            {"object_id", "document_id", "label", "type_id"},
            "DependencyNode",
        )
        return cls(
            object_id=ObjectSessionId.model_validate(mapping.get("object_id")),
            document_id=DocumentSessionId.model_validate(mapping.get("document_id")),
            label=require_string(mapping, "label", max_length=MAX_LABEL_LENGTH),
            type_id=require_string(mapping, "type_id", max_length=MAX_TYPE_ID_LENGTH),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "object_id": str(self.object_id),
            "document_id": str(self.document_id),
            "label": self.label,
            "type_id": self.type_id,
        }


@dataclass(frozen=True, order=True)
class DependencyEdge:
    """Dependency edge where source is the dependent object and target is dependency."""

    source_object_id: ObjectSessionId
    target_object_id: ObjectSessionId
    relation: Literal["depends_on"] = DEPENDENCY_RELATION

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "source_object_id",
            ObjectSessionId.model_validate(self.source_object_id),
        )
        object.__setattr__(
            self,
            "target_object_id",
            ObjectSessionId.model_validate(self.target_object_id),
        )
        if self.relation != DEPENDENCY_RELATION:
            raise ProtocolValidationError("relation must be depends_on")
        if self.source_object_id == self.target_object_id:
            raise ProtocolValidationError("dependency graph self-edges are not allowed")

    @classmethod
    def model_validate(cls, payload: Any) -> DependencyEdge:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "DependencyEdge")
        reject_unknown_fields(
            mapping,
            {"source_object_id", "target_object_id", "relation"},
            "DependencyEdge",
        )
        return cls(
            source_object_id=ObjectSessionId.model_validate(mapping.get("source_object_id")),
            target_object_id=ObjectSessionId.model_validate(mapping.get("target_object_id")),
            relation=cast(
                Literal["depends_on"],
                require_string(mapping, "relation"),
            ),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "source_object_id": str(self.source_object_id),
            "target_object_id": str(self.target_object_id),
            "relation": self.relation,
        }


@dataclass(frozen=True)
class DependencyGraphSummary:
    document_id: DocumentSessionId
    snapshot_id: InspectionSnapshotId
    nodes: tuple[DependencyNode, ...]
    edges: tuple[DependencyEdge, ...]
    page: PageMetadata
    truncation: TruncationMetadata
    ordering: Literal["object_id_ascending"] = GRAPH_ORDERING_OBJECT_ID_ASCENDING
    edge_direction: Literal["dependent_to_dependency"] = EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY
    schema_version: str = DEPENDENCY_GRAPH_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != DEPENDENCY_GRAPH_SCHEMA_VERSION:
            raise ProtocolValidationError("unsupported dependency graph schema version")
        if self.edge_direction != EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY:
            raise ProtocolValidationError("edge_direction must be dependent_to_dependency")
        if self.ordering != GRAPH_ORDERING_OBJECT_ID_ASCENDING:
            raise ProtocolValidationError("ordering must be object_id_ascending")
        object.__setattr__(self, "document_id", DocumentSessionId.model_validate(self.document_id))
        object.__setattr__(
            self,
            "snapshot_id",
            InspectionSnapshotId.model_validate(self.snapshot_id),
        )
        nodes = _clean_nodes(self.nodes, self.document_id)
        edges = _clean_edges(self.edges, nodes)
        object.__setattr__(self, "nodes", nodes)
        object.__setattr__(self, "edges", edges)
        object.__setattr__(self, "page", PageMetadata.model_validate(self.page))
        object.__setattr__(
            self,
            "truncation",
            TruncationMetadata.model_validate(self.truncation),
        )
        if self.page.returned_count != len(self.nodes):
            raise ProtocolValidationError("page returned_count must equal node count")

    @classmethod
    def model_validate(cls, payload: Any) -> DependencyGraphSummary:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "DependencyGraphSummary")
        reject_unknown_fields(
            mapping,
            {
                "schema_version",
                "document_id",
                "snapshot_id",
                "nodes",
                "edges",
                "page",
                "truncation",
                "ordering",
                "edge_direction",
            },
            "DependencyGraphSummary",
        )
        nodes_payload = mapping.get("nodes")
        edges_payload = mapping.get("edges")
        if not isinstance(nodes_payload, list | tuple):
            raise ProtocolValidationError("nodes must be a list")
        if not isinstance(edges_payload, list | tuple):
            raise ProtocolValidationError("edges must be a list")
        return cls(
            schema_version=require_string(mapping, "schema_version"),
            document_id=DocumentSessionId.model_validate(mapping.get("document_id")),
            snapshot_id=InspectionSnapshotId.model_validate(mapping.get("snapshot_id")),
            nodes=tuple(DependencyNode.model_validate(item) for item in nodes_payload),
            edges=tuple(DependencyEdge.model_validate(item) for item in edges_payload),
            page=PageMetadata.model_validate(mapping.get("page")),
            truncation=TruncationMetadata.model_validate(mapping.get("truncation")),
            ordering=cast(
                Literal["object_id_ascending"],
                require_string(mapping, "ordering"),
            ),
            edge_direction=cast(
                Literal["dependent_to_dependency"],
                require_string(mapping, "edge_direction"),
            ),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "document_id": str(self.document_id),
            "snapshot_id": str(self.snapshot_id),
            "edge_direction": self.edge_direction,
            "nodes": [node.model_dump(mode=mode) for node in self.nodes],
            "edges": [edge.model_dump(mode=mode) for edge in self.edges],
            "page": self.page.model_dump(mode=mode),
            "truncation": self.truncation.model_dump(mode=mode),
            "ordering": self.ordering,
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))


def _clean_nodes(
    values: tuple[DependencyNode, ...],
    document_id: DocumentSessionId,
) -> tuple[DependencyNode, ...]:
    if not isinstance(values, list | tuple):
        raise ProtocolValidationError("nodes must be a list")
    if len(values) > MAX_GRAPH_NODES:
        raise ProtocolValidationError("nodes exceeds the configured limit")
    nodes = tuple(DependencyNode.model_validate(value) for value in values)
    node_ids = tuple(node.object_id for node in nodes)
    if len(set(node_ids)) != len(node_ids):
        raise ProtocolValidationError("nodes must not contain duplicate object IDs")
    if node_ids != tuple(sorted(node_ids)):
        raise ProtocolValidationError("nodes must be sorted by object_id")
    for node in nodes:
        if node.document_id != document_id:
            raise ProtocolValidationError("nodes must belong to the graph document")
    return nodes


def _clean_edges(
    values: tuple[DependencyEdge, ...],
    nodes: tuple[DependencyNode, ...],
) -> tuple[DependencyEdge, ...]:
    if not isinstance(values, list | tuple):
        raise ProtocolValidationError("edges must be a list")
    if len(values) > MAX_GRAPH_EDGES:
        raise ProtocolValidationError("edges exceeds the configured limit")
    edges = tuple(DependencyEdge.model_validate(value) for value in values)
    if len(set(edges)) != len(edges):
        raise ProtocolValidationError("edges must not contain duplicates")
    if edges != tuple(sorted(edges)):
        raise ProtocolValidationError("edges must be sorted by source, target, relation")
    node_ids = {node.object_id for node in nodes}
    for edge in edges:
        if edge.source_object_id not in node_ids or edge.target_object_id not in node_ids:
            raise ProtocolValidationError("edges must not dangle")
    return edges
