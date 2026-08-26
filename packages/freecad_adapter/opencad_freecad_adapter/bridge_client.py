"""Synchronous client for the local authenticated FreeCAD bridge."""

from __future__ import annotations

import json
import socket
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from opencad_protocol.dependency_graph import DependencyGraphSummary
from opencad_protocol.dependency_inspection import DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD
from opencad_protocol.dispatcher import (
    DISPATCHER_PROBE_METHOD,
    DispatcherProbeResult,
)
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD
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
from opencad_protocol.identity import ObjectSessionId
from opencad_protocol.inspection import DocumentSummary
from opencad_protocol.inspection_errors import (
    InspectionErrorDetails,
    InspectionResultEnvelope,
)
from opencad_protocol.object_inspection import (
    OBJECT_INSPECT_METHOD,
    ObjectInspectRequest,
    TargetedObjectInspection,
)
from opencad_protocol.object_listing import DOCUMENT_LIST_OBJECTS_METHOD, ObjectSummaryCollection
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import PROTOCOL_VERSION

from opencad_freecad_adapter.exceptions import BridgeCallError
from opencad_freecad_adapter.settings import BridgeSettings


class ProtocolVersionMismatch(ValueError):
    """Raised when a bridge response uses an unsupported protocol version."""


InspectionValueT = TypeVar("InspectionValueT")


@dataclass(frozen=True)
class BridgeInspectionResult(Generic[InspectionValueT]):
    """Typed outcome of one document inspection RPC."""

    request_id: str
    value: InspectionValueT | None = None
    error: InspectionErrorDetails | None = None

    def __post_init__(self) -> None:
        if (self.value is None) == (self.error is None):
            raise ValueError("inspection result requires exactly one value or error")


_READ_ONLY_METHODS = frozenset(
    {
        "bridge.handshake",
        DISPATCHER_PROBE_METHOD,
        DOCUMENT_GET_ACTIVE_METHOD,
        DOCUMENT_LIST_OBJECTS_METHOD,
        DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
        OBJECT_INSPECT_METHOD,
    }
)


class BridgeClient:
    """Typed client for the exact authenticated read-only bridge allowlist."""

    def __init__(self, settings: BridgeSettings) -> None:
        self._settings = settings

    def get_connection_status(self, *, request_id: str | None = None) -> ConnectionStatus:
        correlation_id = request_id or str(uuid.uuid4())
        envelope = self._request_envelope("bridge.handshake", correlation_id)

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
        except BridgeCallError as exc:
            return DisconnectedConnectionStatus(
                error=exc.error,
                bridge_reachable=True,
                freecad_ready=False,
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

    def probe_dispatcher(self, *, request_id: str) -> DispatcherProbeResult:
        return self._call_response(
            method=DISPATCHER_PROBE_METHOD,
            request_id=request_id,
            response_model=DispatcherProbeResult,
        )

    def get_active_document(
        self,
        *,
        request_id: str,
    ) -> BridgeInspectionResult[DocumentSummary]:
        return self._call_inspection(
            method=DOCUMENT_GET_ACTIVE_METHOD,
            request_id=request_id,
            response_model=DocumentSummary,
        )

    def list_objects(
        self,
        *,
        request_id: str,
    ) -> BridgeInspectionResult[ObjectSummaryCollection]:
        return self._call_inspection(
            method=DOCUMENT_LIST_OBJECTS_METHOD,
            request_id=request_id,
            response_model=ObjectSummaryCollection,
        )

    def get_dependency_graph(
        self,
        *,
        request_id: str,
    ) -> BridgeInspectionResult[DependencyGraphSummary]:
        return self._call_inspection(
            method=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
            request_id=request_id,
            response_model=DependencyGraphSummary,
        )

    def get_dependency_graph(
        self,
        *,
        request_id: str | None = None,
    ) -> Any:
        return self._call_inspection(
            "document.get_dependency_graph",
            request_id=request_id or "hierarchy",
        )

    def get_hierarchy(
        self,
        *,
        request_id: str | None = None,
    ) -> Any:
        return self._call_inspection(
            "document.hierarchy",
            request_id=request_id or "hierarchy",
        )

    def inspect_object(
        self,
        *,
        object_id: ObjectSessionId,
        request_id: str,
    ) -> BridgeInspectionResult[TargetedObjectInspection]:
        request = ObjectInspectRequest.model_validate({"object_id": object_id})
        return self._call_inspection(
            method=OBJECT_INSPECT_METHOD,
            request_id=request_id,
            response_model=TargetedObjectInspection,
            params=request.model_dump(mode="json"),
        )

    def _call_response(
        self,
        *,
        method: str,
        request_id: str,
        response_model: type[InspectionValueT],
    ) -> InspectionValueT:
        envelope = self._request_envelope(method, request_id)
        response = self._response_envelope(self._send_mapping(envelope), request_id)
        if not response.ok:
            raise BridgeCallError(response.error or bridge_unavailable_error())
        try:
            return response_model.model_validate(response.result)  # type: ignore[attr-defined,no-any-return]
        except (ProtocolValidationError, ValueError, TypeError) as exc:
            raise ProtocolValidationError("bridge response result is invalid") from exc

    def _call_inspection(
        self,
        *,
        method: str,
        request_id: str,
        response_model: type[InspectionValueT],
        params: Mapping[str, Any] | None = None,
    ) -> BridgeInspectionResult[InspectionValueT]:
        envelope = self._request_envelope(method, request_id, params=params)
        payload = self._send_mapping(envelope)
        try:
            response = InspectionResultEnvelope.model_validate(payload)
        except ProtocolValidationError as inspection_error:
            try:
                generic = ResponseEnvelope.model_validate(payload)
                self._check_request_id(generic.request_id, request_id)
            except (ProtocolValidationError, BridgeCallError) as generic_error:
                raise ProtocolValidationError(
                    "bridge inspection response is invalid"
                ) from generic_error
            if not generic.ok:
                raise BridgeCallError(
                    generic.error or bridge_unavailable_error()
                ) from inspection_error
            raise ProtocolValidationError(
                "bridge inspection response is invalid"
            ) from inspection_error
        self._check_request_id(response.request_id, request_id)
        if response.error is not None:
            return BridgeInspectionResult(request_id=request_id, error=response.error)
        try:
            value = response_model.model_validate(response.result)  # type: ignore[attr-defined]
        except (ProtocolValidationError, ValueError, TypeError) as exc:
            raise ProtocolValidationError("bridge inspection result is invalid") from exc
        return BridgeInspectionResult(request_id=request_id, value=value)

    def _request_envelope(
        self,
        method: str,
        request_id: str,
        *,
        params: Mapping[str, Any] | None = None,
    ) -> RequestEnvelope:
        if method not in _READ_ONLY_METHODS:
            raise ValueError("bridge method is outside the typed read-only allowlist")
        return RequestEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id=request_id,
            session_token=self._settings.session_token,
            method=method,
            params=dict(params or {}),
        )

    def _send(self, envelope: RequestEnvelope) -> ResponseEnvelope:
        return self._response_envelope(self._send_mapping(envelope), envelope.request_id)

    def _send_mapping(self, envelope: RequestEnvelope) -> Mapping[str, Any]:
        deadline = time.monotonic() + self._settings.timeout_seconds
        payload = envelope.model_dump_json().encode("utf-8") + b"\n"
        if len(payload) > MAX_PAYLOAD_BYTES:
            raise BridgeCallError(_payload_too_large_error())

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
        response_payload = json.loads(
            response_bytes.decode("utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
        )
        if not isinstance(response_payload, Mapping):
            raise ProtocolValidationError("bridge response must be an object")
        if response_payload.get("protocol_version") != PROTOCOL_VERSION:
            raise ProtocolVersionMismatch
        return response_payload

    def _response_envelope(
        self,
        payload: Mapping[str, Any],
        request_id: str,
    ) -> ResponseEnvelope:
        response = ResponseEnvelope.model_validate(payload)
        self._check_request_id(response.request_id, request_id)
        if not response.ok:
            raise BridgeCallError(response.error or bridge_unavailable_error())
        return response

    @staticmethod
    def _check_request_id(actual: str, expected: str) -> None:
        if actual != expected:
            raise BridgeCallError(
                ErrorDetails(
                    code=BridgeErrorCode.REQUEST_ID_MISMATCH,
                    retryable=True,
                    message="The local FreeCAD bridge returned a mismatched request ID.",
                )
            )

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
                raise BridgeCallError(_payload_too_large_error())
            if b"\n" in chunk:
                data = b"".join(chunks)
                line, _separator, rest = data.partition(b"\n")
                if rest.strip():
                    raise ProtocolValidationError("bridge returned more than one response")
                return line

    def _remaining(self, deadline: float) -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("bridge operation exceeded total deadline")
        return remaining


def status_to_payload(status: ConnectionStatus) -> dict[str, Any]:
    return status.model_dump(mode="json")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolValidationError("bridge response contains duplicate fields")
        result[key] = value
    return result


def _payload_too_large_error() -> ErrorDetails:
    return ErrorDetails(
        code=BridgeErrorCode.PAYLOAD_TOO_LARGE,
        retryable=False,
        message="The local FreeCAD bridge payload exceeded the configured byte limit.",
    )
