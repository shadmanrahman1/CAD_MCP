"""Structured bridge protocol errors."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_bool,
    require_string,
)


class BridgeErrorCode(str, Enum):
    FREECAD_BRIDGE_UNAVAILABLE = "FREECAD_BRIDGE_UNAVAILABLE"
    FREECAD_BRIDGE_TIMEOUT = "FREECAD_BRIDGE_TIMEOUT"
    FREECAD_BRIDGE_MALFORMED_RESPONSE = "FREECAD_BRIDGE_MALFORMED_RESPONSE"
    FREECAD_RUNTIME_UNAVAILABLE = "FREECAD_RUNTIME_UNAVAILABLE"
    DISPATCHER_UNAVAILABLE = "DISPATCHER_UNAVAILABLE"
    INVALID_DISPATCH_PARAMS = "INVALID_DISPATCH_PARAMS"
    DISPATCHER_QUEUE_FULL = "DISPATCHER_QUEUE_FULL"
    DISPATCHER_TIMEOUT = "DISPATCHER_TIMEOUT"
    DISPATCHER_CANCELLED = "DISPATCHER_CANCELLED"
    DISPATCHER_RESULT_ABANDONED = "DISPATCHER_RESULT_ABANDONED"
    FREECAD_SHUTTING_DOWN = "FREECAD_SHUTTING_DOWN"
    UNKNOWN_DISPATCH_OPERATION = "UNKNOWN_DISPATCH_OPERATION"
    GUI_THREAD_EXECUTION_FAILED = "GUI_THREAD_EXECUTION_FAILED"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    INVALID_PROTOCOL_VERSION = "INVALID_PROTOCOL_VERSION"
    INVALID_REQUEST = "INVALID_REQUEST"
    METHOD_NOT_FOUND = "METHOD_NOT_FOUND"
    FORBIDDEN_METHOD = "FORBIDDEN_METHOD"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    REQUEST_ID_MISMATCH = "REQUEST_ID_MISMATCH"
    BRIDGE_BUSY = "BRIDGE_BUSY"
    INTERNAL_ERROR = "INTERNAL_ERROR"


@dataclass(frozen=True)
class ErrorDetails:
    code: BridgeErrorCode
    retryable: bool
    message: str

    def __post_init__(self) -> None:
        if not isinstance(self.code, BridgeErrorCode):
            object.__setattr__(self, "code", BridgeErrorCode(self.code))
        if not isinstance(self.retryable, bool):
            raise ProtocolValidationError("retryable must be a boolean")
        if not isinstance(self.message, str) or not self.message:
            raise ProtocolValidationError("message must be a nonblank string")
        if len(self.message) > 500:
            raise ProtocolValidationError("message is too long")

    @classmethod
    def model_validate(cls, payload: Any) -> ErrorDetails:
        mapping = ensure_mapping(payload, "ErrorDetails")
        reject_unknown_fields(mapping, {"code", "retryable", "message"}, "ErrorDetails")
        try:
            code = BridgeErrorCode(require_string(mapping, "code"))
        except ValueError as exc:
            raise ProtocolValidationError("unknown error code") from exc
        return cls(
            code=code,
            retryable=require_bool(mapping, "retryable"),
            message=require_string(mapping, "message", max_length=500),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "code": self.code.value,
            "retryable": self.retryable,
            "message": self.message,
        }


def bridge_unavailable_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.FREECAD_BRIDGE_UNAVAILABLE,
        retryable=True,
        message="The local FreeCAD bridge is not reachable.",
    )


def timeout_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.FREECAD_BRIDGE_TIMEOUT,
        retryable=True,
        message="The local FreeCAD bridge did not respond before the timeout.",
    )


def runtime_unavailable_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.FREECAD_RUNTIME_UNAVAILABLE,
        retryable=False,
        message="The bridge is reachable but a valid FreeCAD runtime was not confirmed.",
    )
