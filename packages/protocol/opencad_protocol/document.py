"""Strict request contract for active-document inspection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from opencad_protocol.validation import ensure_mapping, reject_unknown_fields

DOCUMENT_GET_ACTIVE_METHOD = "document.get_active"


@dataclass(frozen=True)
class DocumentGetActiveRequest:
    """Empty request accepted by the internal active-document operation."""

    @classmethod
    def model_validate(cls, payload: Any) -> DocumentGetActiveRequest:
        mapping = ensure_mapping(payload, "DocumentGetActiveRequest")
        reject_unknown_fields(mapping, set(), "DocumentGetActiveRequest")
        return cls()

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {}
