"""Immutable read-only document and object snapshot schemas."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any

from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.limits import (
    DOCUMENT_SUMMARY_SCHEMA_VERSION,
    MAX_CHILD_IDS,
    MAX_CURSOR_LENGTH,
    MAX_DEPENDENCY_IDS,
    MAX_DEPENDENT_IDS,
    MAX_DOCUMENT_OBJECT_COUNT,
    MAX_INTERNAL_NAME_LENGTH,
    MAX_LABEL_LENGTH,
    MAX_OBJECTS_PER_RESPONSE,
    MAX_PARENT_IDS,
    MAX_PROPERTY_CATEGORIES,
    MAX_PROPERTY_CATEGORY_LENGTH,
    MAX_RECOMPUTE_OBJECT_IDS,
    MAX_STATUS_CODE_LENGTH,
    MAX_TYPE_ID_LENGTH,
    OBJECT_SUMMARY_SCHEMA_VERSION,
)
from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_bool,
    require_nonnegative_int,
    require_string,
)

_LOCAL_PATH_PATTERN = re.compile(
    r"(?:(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s]+|\\\\[^\s\\/]+[\\/][^\s]+|"
    r"(?:^|[^A-Za-z0-9/])/(?!/)[^\s/]+(?:/[^\s/]+)*)"
)
_MEMORY_ADDRESS_PATTERN = re.compile(r"0x[0-9A-Fa-f]{4,}")
_REPR_PATTERN = re.compile(r"^<.* at 0x[0-9A-Fa-f]+>$")
_STABLE_CODE_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
_TYPE_ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_:.\-+]{0,255}$")
_SENSITIVE_TEXT_PATTERN = re.compile(
    r"traceback|(?:runtime|value|type|key|index|attribute|import|os)error(?:\s*:|_)|"
    r"exception|authorization\s*:|bearer(?:\s+|_)|"
    r"opencad[_-]?bridge[_-]?token|session[_-]?token|bridge[_-]?token|"
    r"(?:^|[^A-Za-z0-9])token(?:[^A-Za-z0-9]|$)|_token_|token_|"
    r"api[_-]?key|apikey|secret|password|"
    r"[A-Z][A-Z0-9_]*(?:TOKEN|KEY|SECRET|PASSWORD|AUTH)[A-Z0-9_]*\s*=",
    re.IGNORECASE,
)
_BIDI_CONTROL_RANGES = (
    (0x200E, 0x200F),
    (0x202A, 0x202E),
    (0x2066, 0x2069),
)

ALLOWED_PROPERTY_CATEGORIES = ("Data", "View")


class RecomputeStatus(str, Enum):
    CLEAN = "clean"
    PENDING = "pending"
    FAILED = "failed"
    UNKNOWN = "unknown"


class ObjectStatus(str, Enum):
    OK = "ok"
    TOUCHED = "touched"
    INVALID = "invalid"
    ERROR = "error"
    UNKNOWN = "unknown"


class VisibilityStatus(str, Enum):
    VISIBLE = "visible"
    HIDDEN = "hidden"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class RecomputeSummary:
    status: RecomputeStatus
    failed_object_ids: tuple[ObjectSessionId, ...] = ()
    pending_object_ids: tuple[ObjectSessionId, ...] = ()
    message_code: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", _clean_enum(self.status, RecomputeStatus, "status"))
        object.__setattr__(
            self,
            "failed_object_ids",
            _clean_object_id_tuple(
                self.failed_object_ids,
                "failed_object_ids",
                max_count=MAX_RECOMPUTE_OBJECT_IDS,
            ),
        )
        object.__setattr__(
            self,
            "pending_object_ids",
            _clean_object_id_tuple(
                self.pending_object_ids,
                "pending_object_ids",
                max_count=MAX_RECOMPUTE_OBJECT_IDS,
            ),
        )
        if self.message_code is not None:
            object.__setattr__(
                self,
                "message_code",
                _clean_message_code(self.message_code, "message_code"),
            )
        if self.failed_object_ids and self.status != RecomputeStatus.FAILED:
            raise ProtocolValidationError("failed_object_ids require failed status")
        if self.pending_object_ids and self.status not in {
            RecomputeStatus.PENDING,
            RecomputeStatus.FAILED,
        }:
            raise ProtocolValidationError("pending_object_ids require pending or failed status")

    @classmethod
    def model_validate(cls, payload: Any) -> RecomputeSummary:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "RecomputeSummary")
        reject_unknown_fields(
            mapping,
            {"status", "failed_object_ids", "pending_object_ids", "message_code"},
            "RecomputeSummary",
        )
        message_code = mapping.get("message_code")
        if message_code is not None and not isinstance(message_code, str):
            raise ProtocolValidationError("message_code must be a string or null")
        return cls(
            status=_clean_enum(require_string(mapping, "status"), RecomputeStatus, "status"),
            failed_object_ids=_object_ids_from_mapping(mapping, "failed_object_ids"),
            pending_object_ids=_object_ids_from_mapping(mapping, "pending_object_ids"),
            message_code=message_code,
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "failed_object_ids": [str(item) for item in self.failed_object_ids],
            "pending_object_ids": [str(item) for item in self.pending_object_ids],
            "message_code": self.message_code,
        }


@dataclass(frozen=True)
class PageMetadata:
    limit: int
    returned_count: int
    pagination_supported: bool = False
    next_cursor: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.limit, int) or isinstance(self.limit, bool):
            raise ProtocolValidationError("limit must be an integer")
        if not (0 < self.limit <= MAX_OBJECTS_PER_RESPONSE):
            raise ProtocolValidationError("limit is out of bounds")
        if not isinstance(self.returned_count, int) or isinstance(self.returned_count, bool):
            raise ProtocolValidationError("returned_count must be an integer")
        if not (0 <= self.returned_count <= self.limit):
            raise ProtocolValidationError("returned_count must be between 0 and limit")
        if self.pagination_supported is not False:
            raise ProtocolValidationError("pagination_supported must be false in this schema")
        if self.next_cursor is not None:
            raise ProtocolValidationError("next_cursor must be null when pagination is unsupported")

    @classmethod
    def model_validate(cls, payload: Any) -> PageMetadata:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "PageMetadata")
        reject_unknown_fields(
            mapping,
            {"limit", "returned_count", "pagination_supported", "next_cursor"},
            "PageMetadata",
        )
        next_cursor = mapping.get("next_cursor")
        if next_cursor is not None:
            require_string(mapping, "next_cursor", max_length=MAX_CURSOR_LENGTH)
        return cls(
            limit=require_nonnegative_int(mapping, "limit"),
            returned_count=require_nonnegative_int(mapping, "returned_count"),
            pagination_supported=require_bool(mapping, "pagination_supported"),
            next_cursor=next_cursor,
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "limit": self.limit,
            "returned_count": self.returned_count,
            "pagination_supported": self.pagination_supported,
            "next_cursor": self.next_cursor,
        }


@dataclass(frozen=True)
class TruncationMetadata:
    truncated: bool
    object_limit_reached: bool = False
    edge_limit_reached: bool = False
    omitted_node_count: int | None = None
    omitted_edge_count: int | None = None

    def __post_init__(self) -> None:
        for field_name in ("truncated", "object_limit_reached", "edge_limit_reached"):
            if not isinstance(getattr(self, field_name), bool):
                raise ProtocolValidationError(f"{field_name} must be a boolean")
        _validate_optional_count(self.omitted_node_count, "omitted_node_count")
        _validate_optional_count(self.omitted_edge_count, "omitted_edge_count")
        if not self.truncated:
            if self.object_limit_reached or self.edge_limit_reached:
                raise ProtocolValidationError("limit flags require truncated=true")
            if self.omitted_node_count is not None or self.omitted_edge_count is not None:
                raise ProtocolValidationError("omitted counts require truncated=true")
        if self.truncated and not (
            self.object_limit_reached
            or self.edge_limit_reached
            or (self.omitted_node_count is not None and self.omitted_node_count > 0)
            or (self.omitted_edge_count is not None and self.omitted_edge_count > 0)
        ):
            raise ProtocolValidationError("truncated=true requires truncation details")
        if self.omitted_node_count and not self.object_limit_reached:
            raise ProtocolValidationError("omitted_node_count requires object_limit_reached")
        if self.omitted_edge_count and not self.edge_limit_reached:
            raise ProtocolValidationError("omitted_edge_count requires edge_limit_reached")

    @classmethod
    def model_validate(cls, payload: Any) -> TruncationMetadata:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "TruncationMetadata")
        reject_unknown_fields(
            mapping,
            {
                "truncated",
                "object_limit_reached",
                "edge_limit_reached",
                "omitted_node_count",
                "omitted_edge_count",
            },
            "TruncationMetadata",
        )
        return cls(
            truncated=require_bool(mapping, "truncated"),
            object_limit_reached=require_bool(mapping, "object_limit_reached"),
            edge_limit_reached=require_bool(mapping, "edge_limit_reached"),
            omitted_node_count=_optional_nonnegative_int(mapping, "omitted_node_count"),
            omitted_edge_count=_optional_nonnegative_int(mapping, "omitted_edge_count"),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "truncated": self.truncated,
            "object_limit_reached": self.object_limit_reached,
            "edge_limit_reached": self.edge_limit_reached,
            "omitted_node_count": self.omitted_node_count,
            "omitted_edge_count": self.omitted_edge_count,
        }


@dataclass(frozen=True)
class DocumentSummary:
    document_id: DocumentSessionId
    snapshot_id: InspectionSnapshotId
    identity_session_id: IdentitySessionId
    internal_name: str
    label: str
    is_active: bool
    object_count: int
    is_modified: bool
    recompute_status: RecomputeSummary
    schema_version: str = DOCUMENT_SUMMARY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != DOCUMENT_SUMMARY_SCHEMA_VERSION:
            raise ProtocolValidationError("unsupported document summary schema version")
        object.__setattr__(self, "document_id", DocumentSessionId.model_validate(self.document_id))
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
        object.__setattr__(
            self,
            "internal_name",
            clean_bounded_text(
                self.internal_name,
                "internal_name",
                max_length=MAX_INTERNAL_NAME_LENGTH,
            ),
        )
        object.__setattr__(
            self,
            "label",
            clean_bounded_text(self.label, "label", max_length=MAX_LABEL_LENGTH),
        )
        if not isinstance(self.is_active, bool):
            raise ProtocolValidationError("is_active must be a boolean")
        if not isinstance(self.is_modified, bool):
            raise ProtocolValidationError("is_modified must be a boolean")
        if not isinstance(self.object_count, int) or isinstance(self.object_count, bool):
            raise ProtocolValidationError("object_count must be an integer")
        if not (0 <= self.object_count <= MAX_DOCUMENT_OBJECT_COUNT):
            raise ProtocolValidationError("object_count is out of bounds")
        object.__setattr__(
            self,
            "recompute_status",
            RecomputeSummary.model_validate(self.recompute_status),
        )

    @classmethod
    def model_validate(cls, payload: Any) -> DocumentSummary:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "DocumentSummary")
        reject_unknown_fields(
            mapping,
            {
                "schema_version",
                "document_id",
                "snapshot_id",
                "identity_session_id",
                "internal_name",
                "label",
                "is_active",
                "object_count",
                "is_modified",
                "recompute_status",
            },
            "DocumentSummary",
        )
        return cls(
            schema_version=require_string(mapping, "schema_version"),
            document_id=DocumentSessionId.model_validate(mapping.get("document_id")),
            snapshot_id=InspectionSnapshotId.model_validate(mapping.get("snapshot_id")),
            identity_session_id=IdentitySessionId.model_validate(
                mapping.get("identity_session_id")
            ),
            internal_name=require_string(
                mapping,
                "internal_name",
                max_length=MAX_INTERNAL_NAME_LENGTH,
            ),
            label=require_string(mapping, "label", max_length=MAX_LABEL_LENGTH),
            is_active=require_bool(mapping, "is_active"),
            object_count=require_nonnegative_int(mapping, "object_count"),
            is_modified=require_bool(mapping, "is_modified"),
            recompute_status=RecomputeSummary.model_validate(mapping.get("recompute_status")),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "document_id": str(self.document_id),
            "snapshot_id": str(self.snapshot_id),
            "identity_session_id": str(self.identity_session_id),
            "internal_name": self.internal_name,
            "label": self.label,
            "is_active": self.is_active,
            "object_count": self.object_count,
            "is_modified": self.is_modified,
            "recompute_status": self.recompute_status.model_dump(mode=mode),
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))


@dataclass(frozen=True)
class ObjectSummary:
    object_id: ObjectSessionId
    document_id: DocumentSessionId
    snapshot_id: InspectionSnapshotId
    internal_name: str
    label: str
    type_id: str
    visibility: VisibilityStatus
    has_shape: bool | None
    status: ObjectStatus
    parent_ids: tuple[ObjectSessionId, ...] = ()
    child_ids: tuple[ObjectSessionId, ...] = ()
    dependency_ids: tuple[ObjectSessionId, ...] = ()
    dependent_ids: tuple[ObjectSessionId, ...] = ()
    property_categories: tuple[str, ...] = ()
    schema_version: str = OBJECT_SUMMARY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != OBJECT_SUMMARY_SCHEMA_VERSION:
            raise ProtocolValidationError("unsupported object summary schema version")
        object.__setattr__(self, "object_id", ObjectSessionId.model_validate(self.object_id))
        object.__setattr__(self, "document_id", DocumentSessionId.model_validate(self.document_id))
        object.__setattr__(
            self,
            "snapshot_id",
            InspectionSnapshotId.model_validate(self.snapshot_id),
        )
        object.__setattr__(
            self,
            "internal_name",
            clean_bounded_text(
                self.internal_name,
                "internal_name",
                max_length=MAX_INTERNAL_NAME_LENGTH,
            ),
        )
        object.__setattr__(
            self,
            "label",
            clean_bounded_text(self.label, "label", max_length=MAX_LABEL_LENGTH),
        )
        object.__setattr__(self, "type_id", clean_type_id(self.type_id))
        object.__setattr__(
            self,
            "visibility",
            _clean_enum(self.visibility, VisibilityStatus, "visibility"),
        )
        if self.has_shape is not None and not isinstance(self.has_shape, bool):
            raise ProtocolValidationError("has_shape must be a boolean or null")
        object.__setattr__(self, "status", _clean_enum(self.status, ObjectStatus, "status"))
        object.__setattr__(
            self,
            "parent_ids",
            _clean_object_id_tuple(self.parent_ids, "parent_ids", max_count=MAX_PARENT_IDS),
        )
        object.__setattr__(
            self,
            "child_ids",
            _clean_object_id_tuple(self.child_ids, "child_ids", max_count=MAX_CHILD_IDS),
        )
        object.__setattr__(
            self,
            "dependency_ids",
            _clean_object_id_tuple(
                self.dependency_ids,
                "dependency_ids",
                max_count=MAX_DEPENDENCY_IDS,
            ),
        )
        object.__setattr__(
            self,
            "dependent_ids",
            _clean_object_id_tuple(
                self.dependent_ids,
                "dependent_ids",
                max_count=MAX_DEPENDENT_IDS,
            ),
        )
        object.__setattr__(
            self,
            "property_categories",
            _clean_property_categories(self.property_categories),
        )
        for field_name in ("parent_ids", "child_ids", "dependency_ids", "dependent_ids"):
            if self.object_id in getattr(self, field_name):
                raise ProtocolValidationError(f"{field_name} must not contain object_id")

    @classmethod
    def model_validate(cls, payload: Any) -> ObjectSummary:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "ObjectSummary")
        reject_unknown_fields(
            mapping,
            {
                "schema_version",
                "object_id",
                "document_id",
                "snapshot_id",
                "internal_name",
                "label",
                "type_id",
                "visibility",
                "has_shape",
                "status",
                "parent_ids",
                "child_ids",
                "dependency_ids",
                "dependent_ids",
                "property_categories",
            },
            "ObjectSummary",
        )
        has_shape = mapping.get("has_shape")
        if has_shape is not None and not isinstance(has_shape, bool):
            raise ProtocolValidationError("has_shape must be a boolean or null")
        return cls(
            schema_version=require_string(mapping, "schema_version"),
            object_id=ObjectSessionId.model_validate(mapping.get("object_id")),
            document_id=DocumentSessionId.model_validate(mapping.get("document_id")),
            snapshot_id=InspectionSnapshotId.model_validate(mapping.get("snapshot_id")),
            internal_name=require_string(
                mapping,
                "internal_name",
                max_length=MAX_INTERNAL_NAME_LENGTH,
            ),
            label=require_string(mapping, "label", max_length=MAX_LABEL_LENGTH),
            type_id=require_string(mapping, "type_id", max_length=MAX_TYPE_ID_LENGTH),
            visibility=_clean_enum(
                require_string(mapping, "visibility"),
                VisibilityStatus,
                "visibility",
            ),
            has_shape=has_shape,
            status=_clean_enum(require_string(mapping, "status"), ObjectStatus, "status"),
            parent_ids=_object_ids_from_mapping(mapping, "parent_ids"),
            child_ids=_object_ids_from_mapping(mapping, "child_ids"),
            dependency_ids=_object_ids_from_mapping(mapping, "dependency_ids"),
            dependent_ids=_object_ids_from_mapping(mapping, "dependent_ids"),
            property_categories=_string_tuple_from_mapping(mapping, "property_categories"),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "object_id": str(self.object_id),
            "document_id": str(self.document_id),
            "snapshot_id": str(self.snapshot_id),
            "internal_name": self.internal_name,
            "label": self.label,
            "type_id": self.type_id,
            "visibility": self.visibility.value,
            "has_shape": self.has_shape,
            "status": self.status.value,
            "parent_ids": [str(item) for item in self.parent_ids],
            "child_ids": [str(item) for item in self.child_ids],
            "dependency_ids": [str(item) for item in self.dependency_ids],
            "dependent_ids": [str(item) for item in self.dependent_ids],
            "property_categories": list(self.property_categories),
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))


def clean_bounded_text(value: str, key: str, *, max_length: int) -> str:
    if not isinstance(value, str):
        raise ProtocolValidationError(f"{key} must be a string")
    if value != value.strip() or not value.strip():
        raise ProtocolValidationError(f"{key} must be nonblank and trimmed")
    if len(value) > max_length:
        raise ProtocolValidationError(f"{key} is too long")
    if _has_disallowed_codepoint(value):
        raise ProtocolValidationError(f"{key} must not contain control or bidi characters")
    if _LOCAL_PATH_PATTERN.search(value):
        raise ProtocolValidationError(f"{key} must not expose a local path")
    if _MEMORY_ADDRESS_PATTERN.search(value) or _REPR_PATTERN.fullmatch(value):
        raise ProtocolValidationError(f"{key} must not contain a Python repr or memory address")
    reject_sensitive_text(value, key)
    return value


def reject_sensitive_text(value: str, key: str) -> None:
    if _SENSITIVE_TEXT_PATTERN.search(value):
        raise ProtocolValidationError(
            f"{key} must not contain traceback, exception, token, auth, or secret text"
        )


def clean_type_id(value: str) -> str:
    cleaned = clean_bounded_text(value, "type_id", max_length=MAX_TYPE_ID_LENGTH)
    if not _TYPE_ID_PATTERN.fullmatch(cleaned):
        raise ProtocolValidationError("type_id contains unsupported characters")
    return cleaned


def _has_disallowed_codepoint(value: str) -> bool:
    for character in value:
        codepoint = ord(character)
        if codepoint < 0x20 or 0x7F <= codepoint <= 0x9F:
            return True
        if 0xD800 <= codepoint <= 0xDFFF:
            return True
        if any(start <= codepoint <= end for start, end in _BIDI_CONTROL_RANGES):
            return True
    return False


def _clean_message_code(value: str, key: str) -> str:
    cleaned = clean_bounded_text(value, key, max_length=MAX_STATUS_CODE_LENGTH)
    if not _STABLE_CODE_PATTERN.fullmatch(cleaned):
        raise ProtocolValidationError(f"{key} must be a stable code")
    return cleaned


def _clean_enum(value: Any, enum_type: type[Enum], key: str) -> Any:
    if isinstance(value, enum_type):
        return value
    if not isinstance(value, str):
        raise ProtocolValidationError(f"{key} must be a string")
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ProtocolValidationError(f"{key} has an invalid value") from exc


def _object_ids_from_mapping(mapping: Mapping[str, Any], key: str) -> tuple[ObjectSessionId, ...]:
    return _clean_object_id_tuple(mapping.get(key, ()), key, max_count=_max_for_id_collection(key))


def _string_tuple_from_mapping(mapping: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = mapping.get(key, ())
    if not isinstance(value, list | tuple):
        raise ProtocolValidationError(f"{key} must be a list of strings")
    return tuple(value)


def _clean_object_id_tuple(
    values: Iterable[Any],
    key: str,
    *,
    max_count: int,
) -> tuple[ObjectSessionId, ...]:
    if not isinstance(values, list | tuple):
        raise ProtocolValidationError(f"{key} must be a list")
    if len(values) > max_count:
        raise ProtocolValidationError(f"{key} exceeds the configured limit")
    cleaned = tuple(ObjectSessionId.model_validate(value) for value in values)
    if len(set(cleaned)) != len(cleaned):
        raise ProtocolValidationError(f"{key} must not contain duplicates")
    if cleaned != tuple(sorted(cleaned)):
        raise ProtocolValidationError(f"{key} must be lexicographically sorted")
    return cleaned


def _clean_property_categories(values: Iterable[Any]) -> tuple[str, ...]:
    if not isinstance(values, list | tuple):
        raise ProtocolValidationError("property_categories must be a list")
    if len(values) > MAX_PROPERTY_CATEGORIES:
        raise ProtocolValidationError("property_categories exceeds the configured limit")
    cleaned: list[str] = []
    for item in values:
        value = clean_bounded_text(
            item,
            "property_category",
            max_length=MAX_PROPERTY_CATEGORY_LENGTH,
        )
        if value not in ALLOWED_PROPERTY_CATEGORIES:
            raise ProtocolValidationError("property_category is not allowlisted")
        cleaned.append(value)
    result = tuple(cleaned)
    if len(set(result)) != len(result):
        raise ProtocolValidationError("property_categories must not contain duplicates")
    if result != tuple(sorted(result)):
        raise ProtocolValidationError("property_categories must be lexicographically sorted")
    return result


def _max_for_id_collection(key: str) -> int:
    return {
        "parent_ids": MAX_PARENT_IDS,
        "child_ids": MAX_CHILD_IDS,
        "dependency_ids": MAX_DEPENDENCY_IDS,
        "dependent_ids": MAX_DEPENDENT_IDS,
        "failed_object_ids": MAX_RECOMPUTE_OBJECT_IDS,
        "pending_object_ids": MAX_RECOMPUTE_OBJECT_IDS,
    }.get(key, MAX_OBJECTS_PER_RESPONSE)


def _optional_nonnegative_int(mapping: Mapping[str, Any], key: str) -> int | None:
    value = mapping.get(key)
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProtocolValidationError(f"{key} must be a non-negative integer or null")
    return value


def _validate_optional_count(value: int | None, key: str) -> None:
    if value is None:
        return
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProtocolValidationError(f"{key} must be a non-negative integer or null")
