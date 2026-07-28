"""Strict request and collection contracts for active-document object listing."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
)
from opencad_protocol.inspection import (
    ObjectStatus,
    ObjectSummary,
    PageMetadata,
    TruncationMetadata,
)
from opencad_protocol.limits import (
    MAX_DOCUMENT_OBJECT_COUNT,
    MAX_OBJECTS_PER_RESPONSE,
    OBJECT_SUMMARY_COLLECTION_SCHEMA_VERSION,
)
from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_nonnegative_int,
    require_string,
)

DOCUMENT_LIST_OBJECTS_METHOD = "document.list_objects"
OBJECT_LISTING_ORDERING = "document_native"
OBJECT_LISTING_RELATIONSHIP_SCOPE = "not_inspected"


@dataclass(frozen=True)
class DocumentListObjectsRequest:
    """Fieldless request for the internal active-document object listing."""

    @classmethod
    def model_validate(cls, payload: Any) -> DocumentListObjectsRequest:
        mapping = ensure_mapping(payload, "DocumentListObjectsRequest")
        reject_unknown_fields(mapping, set(), "DocumentListObjectsRequest")
        return cls()

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {}


@dataclass(frozen=True)
class ObjectSummaryCollection:
    """One bounded document-native prefix of canonical object summaries."""

    document_id: DocumentSessionId
    snapshot_id: InspectionSnapshotId
    identity_session_id: IdentitySessionId
    total_object_count: int
    objects: tuple[ObjectSummary, ...]
    page: PageMetadata
    truncation: TruncationMetadata
    ordering: str = OBJECT_LISTING_ORDERING
    relationship_scope: str = OBJECT_LISTING_RELATIONSHIP_SCOPE
    schema_version: str = OBJECT_SUMMARY_COLLECTION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != OBJECT_SUMMARY_COLLECTION_SCHEMA_VERSION:
            raise ProtocolValidationError("unsupported object summary collection schema version")
        object.__setattr__(
            self,
            "document_id",
            DocumentSessionId.model_validate(self.document_id),
        )
        object.__setattr__(
            self,
            "snapshot_id",
            InspectionSnapshotId.model_validate(self.snapshot_id),
        )
        object.__setattr__(
            self,
            "identity_session_id",
            IdentitySessionId.model_validate(self.identity_session_id),
        )
        if (
            not isinstance(self.total_object_count, int)
            or isinstance(self.total_object_count, bool)
            or not (0 <= self.total_object_count <= MAX_DOCUMENT_OBJECT_COUNT)
        ):
            raise ProtocolValidationError("total_object_count is out of bounds")
        if not isinstance(self.objects, tuple | list):
            raise ProtocolValidationError("objects must be a list")
        summaries = tuple(ObjectSummary.model_validate(item) for item in self.objects)
        if len(summaries) > MAX_OBJECTS_PER_RESPONSE:
            raise ProtocolValidationError("objects exceeds the response object limit")
        object.__setattr__(self, "objects", summaries)
        object.__setattr__(self, "page", PageMetadata.model_validate(self.page))
        object.__setattr__(
            self,
            "truncation",
            TruncationMetadata.model_validate(self.truncation),
        )
        if self.ordering != OBJECT_LISTING_ORDERING:
            raise ProtocolValidationError("ordering must be document_native")
        if self.relationship_scope != OBJECT_LISTING_RELATIONSHIP_SCOPE:
            raise ProtocolValidationError("relationship_scope must be not_inspected")
        self._validate_cross_fields()

    def _validate_cross_fields(self) -> None:
        returned_count = len(self.objects)
        if returned_count > self.total_object_count:
            raise ProtocolValidationError("returned objects exceed total_object_count")
        if self.page.limit != MAX_OBJECTS_PER_RESPONSE:
            raise ProtocolValidationError("page limit must equal the object response limit")
        if self.page.returned_count != returned_count:
            raise ProtocolValidationError("page returned_count must match objects")
        if self.page.pagination_supported or self.page.next_cursor is not None:
            raise ProtocolValidationError("object listing does not support pagination")

        object_ids = set()
        for summary in self.objects:
            if summary.document_id != self.document_id:
                raise ProtocolValidationError("nested document_id must match collection")
            if summary.snapshot_id != self.snapshot_id:
                raise ProtocolValidationError("nested snapshot_id must match collection")
            if summary.object_id in object_ids:
                raise ProtocolValidationError("nested object_id values must be unique")
            object_ids.add(summary.object_id)
            if summary.has_shape is not None:
                raise ProtocolValidationError("collection object has_shape must be null")
            if summary.status != ObjectStatus.UNKNOWN:
                raise ProtocolValidationError("collection object status must be unknown")
            if summary.property_categories:
                raise ProtocolValidationError("collection object property_categories must be empty")
            if (
                summary.parent_ids
                or summary.child_ids
                or summary.dependency_ids
                or summary.dependent_ids
            ):
                raise ProtocolValidationError("collection object relationship arrays must be empty")

        if self.total_object_count == 0:
            if returned_count != 0 or self.truncation.truncated:
                raise ProtocolValidationError("empty documents cannot be truncated")
        elif returned_count == 0:
            raise ProtocolValidationError(
                "non-empty successful listings require at least one object"
            )

        omitted = self.total_object_count - returned_count
        if omitted == 0:
            if self.truncation.truncated:
                raise ProtocolValidationError("complete listings must not be truncated")
            if (
                self.truncation.object_limit_reached
                or self.truncation.edge_limit_reached
                or self.truncation.omitted_node_count is not None
                or self.truncation.omitted_edge_count is not None
            ):
                raise ProtocolValidationError(
                    "complete listings must not contain truncation details"
                )
        else:
            if not self.truncation.truncated:
                raise ProtocolValidationError("partial listings must be truncated")
            if not self.truncation.object_limit_reached:
                raise ProtocolValidationError("partial listings must report the object limit")
            if self.truncation.omitted_node_count != omitted:
                raise ProtocolValidationError("omitted_node_count must be exact")
            if self.truncation.edge_limit_reached or self.truncation.omitted_edge_count is not None:
                raise ProtocolValidationError("object listings must not report edge truncation")

    @classmethod
    def model_validate(cls, payload: Any) -> ObjectSummaryCollection:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "ObjectSummaryCollection")
        reject_unknown_fields(
            mapping,
            {
                "schema_version",
                "document_id",
                "snapshot_id",
                "identity_session_id",
                "total_object_count",
                "objects",
                "page",
                "truncation",
                "ordering",
                "relationship_scope",
            },
            "ObjectSummaryCollection",
        )
        objects = mapping.get("objects")
        if not isinstance(objects, list | tuple):
            raise ProtocolValidationError("objects must be a list")
        return cls(
            schema_version=require_string(mapping, "schema_version"),
            document_id=DocumentSessionId.model_validate(mapping.get("document_id")),
            snapshot_id=InspectionSnapshotId.model_validate(mapping.get("snapshot_id")),
            identity_session_id=IdentitySessionId.model_validate(
                mapping.get("identity_session_id")
            ),
            total_object_count=require_nonnegative_int(mapping, "total_object_count"),
            objects=tuple(ObjectSummary.model_validate(item) for item in objects),
            page=PageMetadata.model_validate(mapping.get("page")),
            truncation=TruncationMetadata.model_validate(mapping.get("truncation")),
            ordering=require_string(mapping, "ordering"),
            relationship_scope=require_string(mapping, "relationship_scope"),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "document_id": str(self.document_id),
            "snapshot_id": str(self.snapshot_id),
            "identity_session_id": str(self.identity_session_id),
            "total_object_count": self.total_object_count,
            "objects": [summary.model_dump(mode=mode) for summary in self.objects],
            "page": self.page.model_dump(mode=mode),
            "truncation": self.truncation.model_dump(mode=mode),
            "ordering": self.ordering,
            "relationship_scope": self.relationship_scope,
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))
