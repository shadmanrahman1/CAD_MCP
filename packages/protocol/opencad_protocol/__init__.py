"""Versioned OpenCAD Forge bridge protocol schemas."""

from opencad_protocol.dispatcher import (
    DISPATCHER_PROBE_METHOD,
    DISPATCHER_PROTOCOL_VERSION,
    DispatcherProbeRequest,
    DispatcherProbeResult,
)
from opencad_protocol.errors import BridgeErrorCode, ErrorDetails
from opencad_protocol.handshake import (
    BridgeHandshakeResult,
    ConnectedConnectionStatus,
    DisconnectedConnectionStatus,
)
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION

__all__ = [
    "BRIDGE_VERSION",
    "DISPATCHER_PROBE_METHOD",
    "DISPATCHER_PROTOCOL_VERSION",
    "PROTOCOL_VERSION",
    "BridgeErrorCode",
    "BridgeHandshakeResult",
    "ConnectedConnectionStatus",
    "DisconnectedConnectionStatus",
    "DispatcherProbeRequest",
    "DispatcherProbeResult",
    "ErrorDetails",
    "ProtocolValidationError",
]
