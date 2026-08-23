"""Stable read-only inspection error schemas."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Any

from opencad_protocol.dependency_graph import DependencyGraphSummary
from opencad_protocol.inspection import DocumentSummary, ObjectSummary, reject_sensitive_text
from opencad_protocol.limits import (
    DEPENDENCY_GRAPH_SCHEMA_VERSION,
    DOCUMENT_SUMMARY_SCHEMA_VERSION,
    INSPECTION_ERROR_SCHEMA_VERSION,
    MAX_ERROR_MESSAGE_LENGTH,
    OBJECT_SUMMARY_COLLECTION_SCHEMA_VERSION,
    OBJECT_SUMMARY_SCHEMA_VERSION,
)
from opencad_protocol.object_inspection import TargetedObjectInspection
from opencad_protocol.object_listing import ObjectSummaryCollection
from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_bool,
    require_string,
)
from opencad_protocol.version import PROTOCOL_VERSION

_PATH_LIKE_PATTERN = re.compile(
    r"(?:(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s]+|\\\\[^\s\\/]+[\\/][^\s]+|"
    r"(?:^|[^A-Za-z0-9/])/(?!/)[^\s/]+(?:/[^\s/]+)*)"
)
_MEMORY_ADDRESS_PATTERN = re.compile(r"0x[0-9A-Fa-f]{4,}")
_MESSAGE_CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_REPR_PATTERN = re.compile(r"^<.* at 0x[0-9A-Fa-f]+>$")
_BIDI_CONTROL_RANGES = (
    (0x200E, 0x200F),
    (0x202A, 0x202E),
    (0x2066, 0x2069),
)


class InspectionErrorCode(str, Enum):
    NO_ACTIVE_DOCUMENT = "NO_ACTIVE_DOCUMENT"
    DOCUMENT_NOT_FOUND = "DOCUMENT_NOT_FOUND"
    DOCUMENT_CLOSED = "DOCUMENT_CLOSED"
    OBJECT_NOT_FOUND = "OBJECT_NOT_FOUND"
    STALE_DOCUMENT_ID = "STALE_DOCUMENT_ID"
    STALE_OBJECT_ID = "STALE_OBJECT_ID"
    STALE_SNAPSHOT_ID = "STALE_SNAPSHOT_ID"
    INSPECTION_LIMIT_EXCEEDED = "INSPECTION_LIMIT_EXCEEDED"
    FREECAD_INSPECTION_FAILED = "FREECAD_INSPECTION_FAILED"


ERROR_RETRYABILITY: dict[InspectionErrorCode, bool] = {
    InspectionErrorCode.NO_ACTIVE_DOCUMENT: True,
    InspectionErrorCode.DOCUMENT_NOT_FOUND: False,
    InspectionErrorCode.DOCUMENT_CLOSED: False,
    InspectionErrorCode.OBJECT_NOT_FOUND: False,
    InspectionErrorCode.STALE_DOCUMENT_ID: False,
    InspectionErrorCode.STALE_OBJECT_ID: False,
    InspectionErrorCode.STALE_SNAPSHOT_ID: False,
    InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED: False,
    InspectionErrorCode.FREECAD_INSPECTION_FAILED: False,
}


@dataclass(frozen=True)
class InspectionErrorDetails:
    code: InspectionErrorCode
    retryable: bool
    message_code: str
    schema_version: str = INSPECTION_ERROR_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != INSPECTION_ERROR_SCHEMA_VERSION:
            raise ProtocolValidationError("unsupported inspection error schema version")
        if not isinstance(self.code, InspectionErrorCode):
            object.__setattr__(self, "code", InspectionErrorCode(self.code))
        if not isinstance(self.retryable, bool):
            raise ProtocolValidationError("retryable must be a boolean")
        expected_retryable = ERROR_RETRYABILITY[self.code]
        if self.retryable != expected_retryable:
            raise ProtocolValidationError("retryable does not match inspection error code")
        object.__setattr__(self, "message_code", _clean_message_code(self.message_code))

    @classmethod
    def model_validate(cls, payload: Any) -> InspectionErrorDetails:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "InspectionErrorDetails")
        reject_unknown_fields(
            mapping,
            {"schema_version", "code", "retryable", "message_code"},
            "InspectionErrorDetails",
        )
        try:
            code = InspectionErrorCode(require_string(mapping, "code"))
        except ValueError as exc:
            raise ProtocolValidationError("unknown inspection error code") from exc
        return cls(
            schema_version=require_string(mapping, "schema_version"),
            code=code,
            retryable=require_bool(mapping, "retryable"),
            message_code=require_string(
                mapping,
                "message_code",
                max_length=MAX_ERROR_MESSAGE_LENGTH,
            ),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "code": self.code.value,
            "retryable": self.retryable,
            "message_code": self.message_code,
        }


@dataclass(frozen=True)
class InspectionResultEnvelope:
    request_id: str
    ok: bool
    result: Mapping[str, Any] | None = None
    error: InspectionErrorDetails | None = None
    protocol_version: str = PROTOCOL_VERSION

    def __post_init__(self) -> None:
        if self.protocol_version != PROTOCOL_VERSION:
            raise ProtocolValidationError("unsupported protocol version")
        require_string(self.model_dump(), "request_id", max_length=128)
        if not isinstance(self.ok, bool):
            raise ProtocolValidationError("ok must be a boolean")
        if self.ok:
            if self.result is None:
                raise ProtocolValidationError("successful inspection responses require result")
            if self.error is not None:
                raise ProtocolValidationError(
                    "successful inspection responses must not include error"
                )
        else:
            if self.result is not None:
                raise ProtocolValidationError("failed inspection responses must not include result")
            if self.error is None:
                raise ProtocolValidationError("failed inspection responses require error")
            object.__setattr__(self, "error", InspectionErrorDetails.model_validate(self.error))
        if self.result is not None and not isinstance(self.result, Mapping):
            raise ProtocolValidationError("result must be an object or null")
        if self.result is not None:
            object.__setattr__(
                self,
                "result",
                _freeze_json_value(_canonical_inspection_result(self.result)),
            )

    @classmethod
    def model_validate(cls, payload: Any) -> InspectionResultEnvelope:
        if isinstance(payload, cls):
            return payload
        mapping = ensure_mapping(payload, "InspectionResultEnvelope")
        reject_unknown_fields(
            mapping,
            {"protocol_version", "request_id", "ok", "result", "error"},
            "InspectionResultEnvelope",
        )
        error_payload = mapping.get("error")
        if error_payload is not None:
            error = InspectionErrorDetails.model_validate(error_payload)
        else:
            error = None
        result = mapping.get("result")
        if result is not None and not isinstance(result, dict):
            raise ProtocolValidationError("result must be an object or null")
        return cls(
            protocol_version=require_string(mapping, "protocol_version"),
            request_id=require_string(mapping, "request_id", max_length=128),
            ok=require_bool(mapping, "ok"),
            result=result,
            error=error,
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "request_id": self.request_id,
            "ok": self.ok,
            "result": _thaw_json_value(self.result) if self.result is not None else None,
            "error": self.error.model_dump(mode=mode) if self.error else None,
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))


def inspection_error(
    code: InspectionErrorCode,
    message_code: str | None = None,
) -> InspectionErrorDetails:
    return InspectionErrorDetails(
        code=code,
        retryable=ERROR_RETRYABILITY[code],
        message_code=message_code or code.value.lower(),
    )


def _clean_message_code(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProtocolValidationError("message_code must be a nonblank string")
    if len(value) > MAX_ERROR_MESSAGE_LENGTH:
        raise ProtocolValidationError("message_code is too long")
    if value != value.strip():
        raise ProtocolValidationError("message_code must be trimmed")
    if _has_disallowed_codepoint(value):
        raise ProtocolValidationError("message_code must not contain control or bidi characters")
    if _PATH_LIKE_PATTERN.search(value):
        raise ProtocolValidationError("message_code must not contain local paths")
    if _MEMORY_ADDRESS_PATTERN.search(value) or _REPR_PATTERN.fullmatch(value):
        raise ProtocolValidationError("message_code must not contain repr or memory addresses")
    reject_sensitive_text(value, "message_code")
    if not _MESSAGE_CODE_PATTERN.fullmatch(value):
        raise ProtocolValidationError("message_code must be a stable lower_snake_case code")
    return value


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


def _freeze_json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        frozen = {str(key): _freeze_json_value(item) for key, item in value.items()}
        return MappingProxyType(frozen)
    if isinstance(value, list | tuple):
        return tuple(_freeze_json_value(item) for item in value)
    return value


def _thaw_json_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _thaw_json_value(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json_value(item) for item in value]
    return value


def _canonical_inspection_result(value: Mapping[str, Any]) -> dict[str, Any]:
    schema_version = value.get("schema_version")
    if schema_version == DOCUMENT_SUMMARY_SCHEMA_VERSION:
        return DocumentSummary.model_validate(value).model_dump(mode="json")
    if schema_version == OBJECT_SUMMARY_SCHEMA_VERSION:
        return ObjectSummary.model_validate(value).model_dump(mode="json")
    if schema_version == OBJECT_SUMMARY_COLLECTION_SCHEMA_VERSION:
        return ObjectSummaryCollection.model_validate(value).model_dump(mode="json")
    if schema_version == DEPENDENCY_GRAPH_SCHEMA_VERSION:
        return DependencyGraphSummary.model_validate(value).model_dump(mode="json")
    if schema_version == "targeted-object-inspection/0.1":
        return TargetedObjectInspection.model_validate(value).model_dump(mode="json")
    raise ProtocolValidationError("result must be a known inspection schema result")
