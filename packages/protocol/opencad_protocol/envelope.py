"""Strict request and response envelope models for bridge RPC."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from opencad_protocol.errors import ErrorDetails
from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    optional_dict,
    reject_unknown_fields,
    require_bool,
    require_string,
)
from opencad_protocol.version import PROTOCOL_VERSION


@dataclass(frozen=True)
class RequestEnvelope:
    protocol_version: str
    request_id: str
    session_token: str
    method: str
    params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.protocol_version != PROTOCOL_VERSION:
            raise ProtocolValidationError("unsupported protocol version")
        require_string(self.model_dump(), "request_id", max_length=128)
        require_string(self.model_dump(), "session_token", max_length=4096)
        require_string(self.model_dump(), "method", max_length=128)
        if not isinstance(self.params, dict):
            raise ProtocolValidationError("params must be an object")

    @classmethod
    def model_validate(cls, payload: Any) -> RequestEnvelope:
        mapping = ensure_mapping(payload, "RequestEnvelope")
        reject_unknown_fields(
            mapping,
            {"protocol_version", "request_id", "session_token", "method", "params"},
            "RequestEnvelope",
        )
        params = mapping.get("params", {})
        if not isinstance(params, dict):
            raise ProtocolValidationError("params must be an object")
        return cls(
            protocol_version=require_string(mapping, "protocol_version"),
            request_id=require_string(mapping, "request_id", max_length=128),
            session_token=require_string(mapping, "session_token", max_length=4096),
            method=require_string(mapping, "method", max_length=128),
            params=params,
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "request_id": self.request_id,
            "session_token": self.session_token,
            "method": self.method,
            "params": self.params,
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))


@dataclass(frozen=True)
class ResponseEnvelope:
    protocol_version: str
    request_id: str
    ok: bool
    result: dict[str, Any] | None = None
    error: ErrorDetails | None = None

    def __post_init__(self) -> None:
        if self.protocol_version != PROTOCOL_VERSION:
            raise ProtocolValidationError("unsupported protocol version")
        require_string(self.model_dump(), "request_id", max_length=128)
        if not isinstance(self.ok, bool):
            raise ProtocolValidationError("ok must be a boolean")
        if self.ok and self.result is None:
            raise ProtocolValidationError("successful responses must include result")
        if self.ok and self.error is not None:
            raise ProtocolValidationError("successful responses must not include error")
        if not self.ok and self.error is None:
            raise ProtocolValidationError("failed responses must include error")
        if not self.ok and self.result is not None:
            raise ProtocolValidationError("failed responses must not include result")
        if self.result is not None and not isinstance(self.result, dict):
            raise ProtocolValidationError("result must be an object or null")

    @classmethod
    def model_validate(cls, payload: Any) -> ResponseEnvelope:
        mapping = ensure_mapping(payload, "ResponseEnvelope")
        reject_unknown_fields(
            mapping,
            {"protocol_version", "request_id", "ok", "result", "error"},
            "ResponseEnvelope",
        )
        error_payload = optional_dict(mapping, "error")
        error = ErrorDetails.model_validate(error_payload) if error_payload is not None else None
        return cls(
            protocol_version=require_string(mapping, "protocol_version"),
            request_id=require_string(mapping, "request_id", max_length=128),
            ok=require_bool(mapping, "ok"),
            result=optional_dict(mapping, "result"),
            error=error,
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "request_id": self.request_id,
            "ok": self.ok,
            "result": self.result,
            "error": self.error.model_dump(mode=mode) if self.error else None,
        }

    def model_dump_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":"))
