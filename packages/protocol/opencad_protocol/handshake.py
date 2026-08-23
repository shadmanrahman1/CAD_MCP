"""Handshake result and user-facing connection status models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from opencad_protocol.errors import ErrorDetails
from opencad_protocol.validation import (
    ProtocolValidationError,
    clean_capabilities,
    clean_required_string,
    clean_version_string,
    ensure_mapping,
    reject_unknown_fields,
    require_string,
)
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION


@dataclass(frozen=True)
class BridgeHandshakeResult:
    freecad_version: str
    python_version: str
    occt_version: str
    session_id: str
    protocol_version: str = PROTOCOL_VERSION
    bridge_version: str = BRIDGE_VERSION
    capabilities: tuple[str, ...] = (
        "health",
        "document_read",
        "targeted_object_inspection",
    )

    def __post_init__(self) -> None:
        if self.protocol_version != PROTOCOL_VERSION:
            raise ProtocolValidationError("unsupported protocol version")
        object.__setattr__(
            self, "bridge_version", clean_version_string(self.bridge_version, "bridge_version")
        )
        object.__setattr__(
            self, "freecad_version", clean_version_string(self.freecad_version, "freecad_version")
        )
        object.__setattr__(
            self, "python_version", clean_version_string(self.python_version, "python_version")
        )
        object.__setattr__(
            self, "occt_version", clean_version_string(self.occt_version, "occt_version")
        )
        object.__setattr__(self, "session_id", clean_required_string(self.session_id, "session_id"))
        object.__setattr__(self, "capabilities", clean_capabilities(self.capabilities))

    @classmethod
    def model_validate(cls, payload: Any) -> BridgeHandshakeResult:
        mapping = ensure_mapping(payload, "BridgeHandshakeResult")
        reject_unknown_fields(
            mapping,
            {
                "protocol_version",
                "bridge_version",
                "freecad_version",
                "python_version",
                "occt_version",
                "session_id",
                "capabilities",
            },
            "BridgeHandshakeResult",
        )
        return cls(
            protocol_version=require_string(mapping, "protocol_version"),
            bridge_version=require_string(mapping, "bridge_version"),
            freecad_version=require_string(mapping, "freecad_version"),
            python_version=require_string(mapping, "python_version"),
            occt_version=require_string(mapping, "occt_version"),
            session_id=require_string(mapping, "session_id"),
            capabilities=clean_capabilities(mapping.get("capabilities")),
        )

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "bridge_version": self.bridge_version,
            "freecad_version": self.freecad_version,
            "python_version": self.python_version,
            "occt_version": self.occt_version,
            "session_id": self.session_id,
            "capabilities": list(self.capabilities) if mode == "json" else self.capabilities,
        }


@dataclass(frozen=True)
class ConnectedConnectionStatus:
    bridge_version: str
    freecad_version: str
    python_version: str
    occt_version: str
    session_id: str
    capabilities: tuple[str, ...]
    latency_ms: int
    status: Literal["connected"] = "connected"
    protocol_version: str = PROTOCOL_VERSION
    bridge_reachable: bool = True
    freecad_ready: bool = True

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "status": self.status,
            "protocol_version": self.protocol_version,
            "bridge_version": self.bridge_version,
            "freecad_version": self.freecad_version,
            "python_version": self.python_version,
            "occt_version": self.occt_version,
            "session_id": self.session_id,
            "capabilities": list(self.capabilities) if mode == "json" else self.capabilities,
            "latency_ms": self.latency_ms,
            "bridge_reachable": self.bridge_reachable,
            "freecad_ready": self.freecad_ready,
        }


@dataclass(frozen=True)
class DisconnectedConnectionStatus:
    error: ErrorDetails
    status: Literal["disconnected"] = "disconnected"
    bridge_reachable: bool = False
    freecad_ready: bool = False

    def model_dump(self, mode: str | None = None) -> dict[str, Any]:
        return {
            "status": self.status,
            "bridge_reachable": self.bridge_reachable,
            "freecad_ready": self.freecad_ready,
            "error": self.error.model_dump(mode=mode),
        }


ConnectionStatus = ConnectedConnectionStatus | DisconnectedConnectionStatus
