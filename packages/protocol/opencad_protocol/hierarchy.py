"""Native FreeCAD document hierarchy and semantic structure schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

HIERARCHY_SCHEMA_VERSION = "cadforge.hierarchy/0.1"
MAX_HIERARCHY_DEPTH = 8
MAX_HIERARCHY_NODES = 200
MAX_HIERARCHY_EDGES = 500


class HierarchyNode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    object_id: str = Field(min_length=1)
    internal_name: str = Field(min_length=1)
    type_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    children: list[str] = Field(default_factory=list)


class HierarchyEdges(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nodes: list[HierarchyNode] = Field(default_factory=list)
    root_ids: list[str] = Field(default_factory=list)
    total_objects: int = 0
    truncated: bool = False


class HierarchyResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = HIERARCHY_SCHEMA_VERSION
    document_ref: str = ""
    edges: HierarchyEdges = Field(default_factory=HierarchyEdges)

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "document_ref": self.document_ref,
            "nodes": [
                {
                    "object_id": n.object_id,
                    "internal_name": n.internal_name,
                    "type_id": n.type_id,
                    "role": n.role,
                    "children": n.children,
                }
                for n in self.edges.nodes
            ],
            "root_ids": self.edges.root_ids,
            "total_objects": self.edges.total_objects,
            "truncated": self.edges.truncated,
        }
