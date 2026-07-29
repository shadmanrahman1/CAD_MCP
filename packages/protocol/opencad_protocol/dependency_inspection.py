"""Strict request contract for active-document dependency inspection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from opencad_protocol.validation import ensure_mapping, reject_unknown_fields

DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD = "document.get_dependency_graph"


@dataclass(frozen=True)
class DocumentGetDependencyGraphRequest:
    """Fieldless request for the internal active-document dependency graph."""

    @classmethod
    def model_validate(cls, payload: Any) -> DocumentGetDependencyGraphRequest:
        mapping = ensure_mapping(payload, "DocumentGetDependencyGraphRequest")
        reject_unknown_fields(mapping, set(), "DocumentGetDependencyGraphRequest")
        return cls()

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {}
