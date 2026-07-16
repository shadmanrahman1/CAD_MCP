"""Strict dispatcher probe protocol models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, cast

from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_bool,
    require_string,
)

DISPATCHER_PROTOCOL_VERSION = "dispatcher/0.1"
DISPATCHER_PROBE_METHOD = "dispatcher.probe"


@dataclass(frozen=True)
class DispatcherProbeRequest:
    """Empty typed request for the internal dispatcher probe operation."""

    @classmethod
    def model_validate(cls, payload: Any) -> DispatcherProbeRequest:
        mapping = ensure_mapping(payload, "DispatcherProbeRequest")
        reject_unknown_fields(mapping, set(), "DispatcherProbeRequest")
        return cls()

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {}


@dataclass(frozen=True)
class DispatcherProbeResult:
    request_id: str
    dispatcher_status: Literal["ready"]
    executed_on_gui_thread: bool
    caller_was_gui_thread: bool
    dispatcher_protocol_version: str
    freecad_version: str
    python_version: str
    pyside_version: str
    qt_version: str

    def __post_init__(self) -> None:
        require_string(self.model_dump(), "request_id", max_length=128)
        if self.dispatcher_status != "ready":
            raise ProtocolValidationError("dispatcher_status must be ready")
        if not isinstance(self.executed_on_gui_thread, bool):
            raise ProtocolValidationError("executed_on_gui_thread must be a boolean")
        if not isinstance(self.caller_was_gui_thread, bool):
            raise ProtocolValidationError("caller_was_gui_thread must be a boolean")
        if self.dispatcher_protocol_version != DISPATCHER_PROTOCOL_VERSION:
            raise ProtocolValidationError("unsupported dispatcher protocol version")
        require_string(self.model_dump(), "freecad_version", max_length=64)
        require_string(self.model_dump(), "python_version", max_length=64)
        require_string(self.model_dump(), "pyside_version", max_length=64)
        require_string(self.model_dump(), "qt_version", max_length=64)

    @classmethod
    def model_validate(cls, payload: Any) -> DispatcherProbeResult:
        mapping = ensure_mapping(payload, "DispatcherProbeResult")
        reject_unknown_fields(
            mapping,
            {
                "request_id",
                "dispatcher_status",
                "executed_on_gui_thread",
                "caller_was_gui_thread",
                "dispatcher_protocol_version",
                "freecad_version",
                "python_version",
                "pyside_version",
                "qt_version",
            },
            "DispatcherProbeResult",
        )
        return cls(
            request_id=require_string(mapping, "request_id", max_length=128),
            dispatcher_status=cast(
                Literal["ready"],
                require_string(mapping, "dispatcher_status", max_length=16),
            ),
            executed_on_gui_thread=require_bool(mapping, "executed_on_gui_thread"),
            caller_was_gui_thread=require_bool(mapping, "caller_was_gui_thread"),
            dispatcher_protocol_version=require_string(
                mapping, "dispatcher_protocol_version", max_length=64
            ),
            freecad_version=require_string(mapping, "freecad_version", max_length=64),
            python_version=require_string(mapping, "python_version", max_length=64),
            pyside_version=require_string(mapping, "pyside_version", max_length=64),
            qt_version=require_string(mapping, "qt_version", max_length=64),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "dispatcher_status": self.dispatcher_status,
            "executed_on_gui_thread": self.executed_on_gui_thread,
            "caller_was_gui_thread": self.caller_was_gui_thread,
            "dispatcher_protocol_version": self.dispatcher_protocol_version,
            "freecad_version": self.freecad_version,
            "python_version": self.python_version,
            "pyside_version": self.pyside_version,
            "qt_version": self.qt_version,
        }
