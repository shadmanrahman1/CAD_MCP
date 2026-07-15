"""Synchronous client for the local authenticated FreeCAD bridge."""

from __future__ import annotations

import json
import socket
import time
import uuid
from collections.abc import Mapping
from typing import Any

from opencad_protocol.envelope import RequestEnvelope, ResponseEnvelope
from opencad_protocol.errors import (
    BridgeErrorCode,
    ErrorDetails,
    bridge_unavailable_error,
    timeout_error,
)
from opencad_protocol.handshake import (
    BridgeHandshakeResult,
    ConnectedConnectionStatus,
    ConnectionStatus,
    DisconnectedConnectionStatus,
)
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import PROTOCOL_VERSION

from opencad_freecad_adapter.settings import BridgeSettings


class ProtocolVersionMismatch(ValueError):
    """Raised when a bridge response uses an unsupported protocol version."""


class BridgeClient:
    """Small client that only performs the bridge handshake."""

    def __init__(self, settings: BridgeSettings) -> None:
        self._settings = settings

    def get_connection_status(self) -> ConnectionStatus:
        request_id = str(uuid.uuid4())
        envelope = RequestEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id=request_id,
            session_token=self._settings.session_token,
            method="bridge.handshake",
            params={},
        )

        started_at = time.perf_counter()
        try:
            response = self._send(envelope)
        except TimeoutError:
            return DisconnectedConnectionStatus(error=timeout_error())
        except OSError:
            return DisconnectedConnectionStatus(error=bridge_unavailable_error())
        except ProtocolVersionMismatch:
            return DisconnectedConnectionStatus(
                error=ErrorDetails(
                    code=BridgeErrorCode.INVALID_PROTOCOL_VERSION,
                    retryable=False,
                    message="The local FreeCAD bridge used an unsupported protocol version.",
                )
            )
        except (json.JSONDecodeError, UnicodeDecodeError, ProtocolValidationError, ValueError):
            return DisconnectedConnectionStatus(
                error=ErrorDetails(
                    code=BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE,
                    retryable=True,
                    message="The local FreeCAD bridge returned an invalid response.",
                )
            )

        latency_ms = max(0, round((time.perf_counter() - started_at) * 1000))

        if not response.ok:
            return DisconnectedConnectionStatus(
                error=response.error or bridge_unavailable_error(),
                bridge_reachable=True,
                freecad_ready=False,
            )

        if response.request_id != request_id:
            return DisconnectedConnectionStatus(
                error=ErrorDetails(
                    code=BridgeErrorCode.REQUEST_ID_MISMATCH,
                    retryable=True,
                    message="The local FreeCAD bridge returned a mismatched request ID.",
                )
            )

        try:
            handshake = BridgeHandshakeResult.model_validate(response.result)
        except ProtocolValidationError:
            return DisconnectedConnectionStatus(
                error=ErrorDetails(
                    code=BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE,
                    retryable=True,
                    message="The local FreeCAD bridge returned malformed handshake metadata.",
                )
            )

        return ConnectedConnectionStatus(
            bridge_version=handshake.bridge_version,
            freecad_version=handshake.freecad_version,
            python_version=handshake.python_version,
            occt_version=handshake.occt_version,
            session_id=handshake.session_id,
            capabilities=handshake.capabilities,
            latency_ms=latency_ms,
        )

    def _send(self, envelope: RequestEnvelope) -> ResponseEnvelope:
        deadline = time.monotonic() + self._settings.timeout_seconds
        payload = envelope.model_dump_json().encode("utf-8") + b"\n"
        if len(payload) > MAX_PAYLOAD_BYTES:
            raise ValueError("request payload exceeds bridge limit")

        try:
            sock = socket.create_connection(
                (self._settings.host, self._settings.port),
                timeout=self._remaining(deadline),
            )
        except TimeoutError as exc:
            raise OSError("bridge connection timed out") from exc

        with sock:
            sock.settimeout(self._remaining(deadline))
            sock.sendall(payload)
            response_bytes = self._read_line(sock, deadline)

        self._remaining(deadline)
        response_payload = json.loads(response_bytes.decode("utf-8"))
        if not isinstance(response_payload, Mapping):
            raise ProtocolValidationError("bridge response must be an object")
        if response_payload.get("protocol_version") != PROTOCOL_VERSION:
            raise ProtocolVersionMismatch
        return ResponseEnvelope.model_validate(response_payload)

    def _read_line(self, sock: socket.socket, deadline: float) -> bytes:
        chunks: list[bytes] = []
        total = 0

        while True:
            sock.settimeout(self._remaining(deadline))
            chunk = sock.recv(4096)
            if not chunk:
                raise OSError("bridge closed connection")
            chunks.append(chunk)
            total += len(chunk)
            if total > MAX_PAYLOAD_BYTES:
                raise ValueError("response payload exceeds bridge limit")
            if b"\n" in chunk:
                data = b"".join(chunks)
                line, _separator, _rest = data.partition(b"\n")
                return line

    def _remaining(self, deadline: float) -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("bridge operation exceeded total deadline")
        return remaining


def status_to_payload(status: ConnectionStatus) -> dict[str, Any]:
    return status.model_dump(mode="json")
