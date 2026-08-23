"""Loopback-only authenticated bridge server skeleton for FreeCAD."""

from __future__ import annotations

import contextlib
import hmac
import json
import platform
import socket
import socketserver
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from opencad_protocol.dependency_graph import DependencyGraphSummary
from opencad_protocol.dependency_inspection import (
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
    DocumentGetDependencyGraphRequest,
)
from opencad_protocol.dispatcher import (
    DISPATCHER_PROBE_METHOD,
    DispatcherProbeRequest,
    DispatcherProbeResult,
)
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD, DocumentGetActiveRequest
from opencad_protocol.envelope import RequestEnvelope, ResponseEnvelope
from opencad_protocol.errors import (
    BridgeErrorCode,
    ErrorDetails,
    runtime_unavailable_error,
    timeout_error,
)
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.inspection import DocumentSummary
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionErrorDetails,
    InspectionResultEnvelope,
    inspection_error,
)
from opencad_protocol.object_inspection import (
    OBJECT_INSPECT_METHOD,
    ObjectInspectRequest,
    TargetedObjectInspection,
)
from opencad_protocol.object_listing import (
    DOCUMENT_LIST_OBJECTS_METHOD,
    DocumentListObjectsRequest,
    ObjectSummaryCollection,
)
from opencad_protocol.security import MAX_PAYLOAD_BYTES, is_forbidden_method
from opencad_protocol.validation import ProtocolValidationError, require_string
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION

try:
    from .gui_dispatcher import DispatcherSubmissionError, MainThreadDispatcher
    from .response_encoding import encode_response_line
except ImportError:  # Staged FreeCAD add-on imports modules from its root directory.
    from gui_dispatcher import DispatcherSubmissionError, MainThreadDispatcher  # type: ignore
    from response_encoding import encode_response_line  # type: ignore

DEFAULT_BRIDGE_HOST = "127.0.0.1"
DEFAULT_BRIDGE_PORT = 9787
DEFAULT_REQUEST_TIMEOUT_SECONDS = 2.0
DEFAULT_MAX_CONCURRENT_CLIENTS = 8
DEFAULT_LISTEN_BACKLOG = 8
_DISPATCHED_METHODS = {
    DISPATCHER_PROBE_METHOD,
    DOCUMENT_GET_ACTIVE_METHOD,
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
    DOCUMENT_LIST_OBJECTS_METHOD,
    OBJECT_INSPECT_METHOD,
}
_DOCUMENT_GET_ACTIVE_ERRORS = {
    InspectionErrorCode.NO_ACTIVE_DOCUMENT,
    InspectionErrorCode.DOCUMENT_CLOSED,
    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
}
_DOCUMENT_LIST_OBJECTS_ERRORS = {
    InspectionErrorCode.NO_ACTIVE_DOCUMENT,
    InspectionErrorCode.DOCUMENT_CLOSED,
    InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
}
_DOCUMENT_DEPENDENCY_GRAPH_ERRORS = _DOCUMENT_LIST_OBJECTS_ERRORS
_OBJECT_INSPECT_ERRORS = {
    InspectionErrorCode.NO_ACTIVE_DOCUMENT,
    InspectionErrorCode.STALE_OBJECT_ID,
    InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED,
    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
}
_DOCUMENT_REQUEST_MODELS = {
    DOCUMENT_GET_ACTIVE_METHOD: DocumentGetActiveRequest,
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD: DocumentGetDependencyGraphRequest,
    DOCUMENT_LIST_OBJECTS_METHOD: DocumentListObjectsRequest,
    OBJECT_INSPECT_METHOD: ObjectInspectRequest,
}


def _dispatched_params_are_valid(method: str, payload: object) -> bool:
    if not isinstance(payload, dict):
        return False
    try:
        if method in _DOCUMENT_REQUEST_MODELS:
            if "params" not in payload:
                return False
            _DOCUMENT_REQUEST_MODELS[method].model_validate(payload["params"])
        elif method == DISPATCHER_PROBE_METHOD:
            DispatcherProbeRequest.model_validate(payload.get("params", {}))
    except ProtocolValidationError:
        return False
    return True


def ensure_loopback_host(host: str) -> None:
    if host != DEFAULT_BRIDGE_HOST:
        raise ValueError("OpenCAD bridge must bind only to 127.0.0.1")


@dataclass(frozen=True)
class BridgeServerConfig:
    host: str = DEFAULT_BRIDGE_HOST
    port: int = DEFAULT_BRIDGE_PORT
    session_token: str = ""
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    request_timeout_seconds: float = DEFAULT_REQUEST_TIMEOUT_SECONDS
    max_concurrent_clients: int = DEFAULT_MAX_CONCURRENT_CLIENTS
    listen_backlog: int = DEFAULT_LISTEN_BACKLOG

    def __post_init__(self) -> None:
        ensure_loopback_host(self.host)
        if not self.session_token.strip():
            raise ValueError("session token is required")
        if not (0 <= self.port <= 65535):
            raise ValueError("port must be between 0 and 65535")
        if self.request_timeout_seconds <= 0:
            raise ValueError("request timeout must be positive")
        if self.max_concurrent_clients <= 0:
            raise ValueError("max concurrent clients must be positive")
        if self.listen_backlog <= 0:
            raise ValueError("listen backlog must be positive")


class _ThreadingBridgeServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    block_on_close = False

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[socketserver.BaseRequestHandler],
        config: BridgeServerConfig,
        metadata_provider: Callable[[], BridgeHandshakeResult | None],
        dispatcher: MainThreadDispatcher | None = None,
    ) -> None:
        self.config = config
        self.metadata_provider = metadata_provider
        self.dispatcher = dispatcher
        self.request_queue_size = config.listen_backlog
        self._client_slots = threading.BoundedSemaphore(config.max_concurrent_clients)
        self._active_lock = threading.Lock()
        self._active_requests: set[socket.socket] = set()
        super().__init__(server_address, handler_cls)

    def process_request(
        self,
        request: Any,
        client_address: Any,
    ) -> None:
        if not self._client_slots.acquire(blocking=False):
            self._write_pre_handler_response(request)
            self.close_request(request)
            return
        with self._active_lock:
            self._active_requests.add(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            with self._active_lock:
                self._active_requests.discard(request)
            self._client_slots.release()
            raise

    def process_request_thread(
        self,
        request: Any,
        client_address: Any,
    ) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._active_lock:
                self._active_requests.discard(request)
            self._client_slots.release()

    def close_active_requests(self) -> None:
        with self._active_lock:
            active_requests = tuple(self._active_requests)
        for request in active_requests:
            with contextlib.suppress(OSError):
                request.shutdown(socket.SHUT_RDWR)
            with contextlib.suppress(OSError):
                request.close()

    def _write_pre_handler_response(self, request: socket.socket) -> None:
        request_id, error = self._classify_pre_handler_request(request)
        response = ResponseEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id=request_id,
            ok=False,
            result=None,
            error=error,
        )
        with contextlib.suppress(OSError):
            request.settimeout(min(0.2, self.config.request_timeout_seconds))
            request.sendall(encode_response_line(response))

    def _classify_pre_handler_request(self, request: socket.socket) -> tuple[str, ErrorDetails]:
        busy_error = ErrorDetails(
            code=BridgeErrorCode.BRIDGE_BUSY,
            retryable=True,
            message="The local FreeCAD bridge is busy.",
        )
        request_id = "unknown"
        try:
            request.settimeout(min(0.2, self.config.request_timeout_seconds))
            raw = b""
            while b"\n" not in raw and len(raw) <= MAX_PAYLOAD_BYTES:
                chunk = request.recv(min(4096, MAX_PAYLOAD_BYTES + 1 - len(raw)))
                if not chunk:
                    break
                raw += chunk
            if b"\n" not in raw:
                return request_id, busy_error
            line = raw.partition(b"\n")[0]
            if len(line) > MAX_PAYLOAD_BYTES:
                return request_id, ErrorDetails(
                    code=BridgeErrorCode.PAYLOAD_TOO_LARGE,
                    retryable=False,
                    message="Bridge request payload exceeds the configured limit.",
                )
            payload = json.loads(line.decode("utf-8"))
            if not isinstance(payload, dict):
                return request_id, ErrorDetails(
                    code=BridgeErrorCode.INVALID_REQUEST,
                    retryable=False,
                    message="Bridge request is not a valid protocol envelope.",
                )
            request_id = safe_request_id(payload)
            protocol_version = payload.get("protocol_version")
            if protocol_version != PROTOCOL_VERSION:
                return request_id, ErrorDetails(
                    code=BridgeErrorCode.INVALID_PROTOCOL_VERSION,
                    retryable=False,
                    message="Unsupported bridge protocol version.",
                )
            raw_method = payload.get("method")
            if isinstance(raw_method, str) and raw_method in _DISPATCHED_METHODS:
                generic_payload = dict(payload)
                generic_payload["params"] = {}
                parsed = RequestEnvelope.model_validate(generic_payload)
            else:
                parsed = RequestEnvelope.model_validate(payload)
            request_id = parsed.request_id
            if not hmac.compare_digest(parsed.session_token, self.config.session_token):
                return request_id, ErrorDetails(
                    code=BridgeErrorCode.AUTHENTICATION_FAILED,
                    retryable=False,
                    message="The bridge session token was rejected.",
                )
            if is_forbidden_method(parsed.method):
                return request_id, ErrorDetails(
                    code=BridgeErrorCode.FORBIDDEN_METHOD,
                    retryable=False,
                    message="The requested bridge method is outside the handshake scope.",
                )
            if parsed.method not in {"bridge.handshake", *_DISPATCHED_METHODS}:
                return request_id, ErrorDetails(
                    code=BridgeErrorCode.METHOD_NOT_FOUND,
                    retryable=False,
                    message="Unknown bridge RPC method.",
                )
            if parsed.method in _DISPATCHED_METHODS and not _dispatched_params_are_valid(
                parsed.method, payload
            ):
                return request_id, ErrorDetails(
                    code=BridgeErrorCode.INVALID_DISPATCH_PARAMS,
                    retryable=False,
                    message="Dispatcher request parameters are invalid.",
                )
            return request_id, busy_error
        except (
            OSError,
            TimeoutError,
            json.JSONDecodeError,
            UnicodeDecodeError,
            ProtocolValidationError,
        ):
            return request_id, busy_error


class _BridgeRequestHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        started_at = time.monotonic()
        server = self.server
        if not isinstance(server, _ThreadingBridgeServer):
            return

        self.request.settimeout(server.config.request_timeout_seconds)
        raw, trailing = self._read_limited_line()
        if raw is None:
            self._write_error(
                request_id="unknown",
                error=trailing
                if isinstance(trailing, ErrorDetails)
                else ErrorDetails(
                    code=BridgeErrorCode.PAYLOAD_TOO_LARGE,
                    retryable=False,
                    message="Bridge request payload exceeds the configured limit.",
                ),
            )
            return
        if trailing:
            self._write_error(
                request_id="unknown",
                error=ErrorDetails(
                    code=BridgeErrorCode.INVALID_REQUEST,
                    retryable=False,
                    message="One request per bridge connection is supported.",
                ),
            )
            return

        try:
            payload = json.loads(raw.decode("utf-8"))
            protocol_version = (
                payload.get("protocol_version") if isinstance(payload, dict) else None
            )
            request_id = safe_request_id(payload) if isinstance(payload, dict) else "unknown"
            if protocol_version is not None and protocol_version != PROTOCOL_VERSION:
                self._write_error(
                    request_id=str(request_id or "unknown"),
                    error=ErrorDetails(
                        code=BridgeErrorCode.INVALID_PROTOCOL_VERSION,
                        retryable=False,
                        message="Unsupported bridge protocol version.",
                    ),
                )
                return
            raw_method = payload.get("method") if isinstance(payload, dict) else None
            if isinstance(raw_method, str) and raw_method in _DISPATCHED_METHODS:
                generic_payload = dict(payload)
                generic_payload["params"] = {}
                request = RequestEnvelope.model_validate(generic_payload)
            else:
                request = RequestEnvelope.model_validate(payload)
        except (json.JSONDecodeError, UnicodeDecodeError, ProtocolValidationError):
            self._write_error(
                request_id="unknown",
                error=ErrorDetails(
                    code=BridgeErrorCode.INVALID_REQUEST,
                    retryable=False,
                    message="Bridge request is not a valid protocol envelope.",
                ),
            )
            return

        if not hmac.compare_digest(request.session_token, server.config.session_token):
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.AUTHENTICATION_FAILED,
                    retryable=False,
                    message="The bridge session token was rejected.",
                ),
            )
            return

        if is_forbidden_method(request.method):
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.FORBIDDEN_METHOD,
                    retryable=False,
                    message="The requested bridge method is outside the handshake scope.",
                ),
            )
            return

        if request.method in _DISPATCHED_METHODS:
            if not _dispatched_params_are_valid(request.method, payload):
                self._write_invalid_dispatch_params(request.request_id)
                return
            request = RequestEnvelope.model_validate(payload)

        if request.method == DISPATCHER_PROBE_METHOD:
            self._handle_dispatcher_probe(server, request, started_at)
            return

        if request.method == DOCUMENT_GET_ACTIVE_METHOD:
            self._handle_document_get_active(server, request, started_at)
            return

        if request.method == DOCUMENT_LIST_OBJECTS_METHOD:
            self._handle_document_list_objects(server, request, started_at)
            return

        if request.method == DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD:
            self._handle_document_get_dependency_graph(server, request, started_at)
            return

        if request.method == OBJECT_INSPECT_METHOD:
            self._handle_object_inspect(server, request, started_at)
            return

        if request.method != "bridge.handshake":
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.METHOD_NOT_FOUND,
                    retryable=False,
                    message="Unknown bridge RPC method.",
                ),
            )
            return

        try:
            result = server.metadata_provider()
        except Exception:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.INTERNAL_ERROR,
                    retryable=False,
                    message="The FreeCAD bridge could not produce runtime metadata.",
                ),
            )
            return
        if result is None:
            self._write_error(
                request_id=request.request_id,
                error=runtime_unavailable_error(),
            )
            return
        try:
            result = BridgeHandshakeResult.model_validate(result.model_dump(mode="json"))
        except (AttributeError, ProtocolValidationError):
            self._write_error(
                request_id=request.request_id,
                error=runtime_unavailable_error(),
            )
            return
        response = ResponseEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id=request.request_id,
            ok=True,
            result=result.model_dump(mode="json"),
            error=None,
        )
        self._write_response(response)

    def _write_invalid_dispatch_params(self, request_id: str) -> None:
        self._write_error(
            request_id=request_id,
            error=ErrorDetails(
                code=BridgeErrorCode.INVALID_DISPATCH_PARAMS,
                retryable=False,
                message="Dispatcher request parameters are invalid.",
            ),
        )

    def _handle_document_get_active(
        self,
        server: _ThreadingBridgeServer,
        request: RequestEnvelope,
        started_at: float,
    ) -> None:
        try:
            DocumentGetActiveRequest.model_validate(request.params)
        except ProtocolValidationError:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.INVALID_DISPATCH_PARAMS,
                    retryable=False,
                    message="Dispatcher request parameters are invalid.",
                ),
            )
            return

        dispatcher = server.dispatcher
        if dispatcher is None:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.DISPATCHER_UNAVAILABLE,
                    retryable=True,
                    message="The FreeCAD GUI dispatcher is unavailable.",
                ),
            )
            return

        timeout_seconds = server.config.request_timeout_seconds - (time.monotonic() - started_at)
        try:
            submission = dispatcher.submit_with_metadata(
                operation=request.method,
                payload=request.params,
                request_id=request.request_id,
                timeout_seconds=timeout_seconds,
            )
        except DispatcherSubmissionError as exc:
            self._write_error(request_id=request.request_id, error=exc.error)
            return

        self._write_document_outcome(
            request.request_id,
            submission.result,
            submission.encoded_line,
        )

    def _write_document_outcome(
        self,
        request_id: str,
        outcome: dict[str, Any],
        prepared_line: bytes | None = None,
    ) -> None:
        try:
            summary = DocumentSummary.model_validate(outcome)
        except ProtocolValidationError:
            try:
                error = InspectionErrorDetails.model_validate(outcome)
            except (ProtocolValidationError, ValueError):
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            if error.code not in _DOCUMENT_GET_ACTIVE_ERRORS:
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=False,
                result=None,
                error=error,
            )
        else:
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=True,
                result=summary.model_dump(mode="json"),
                error=None,
            )
        self._write_response(response, prepared_line=prepared_line)

    def _handle_document_list_objects(
        self,
        server: _ThreadingBridgeServer,
        request: RequestEnvelope,
        started_at: float,
    ) -> None:
        try:
            DocumentListObjectsRequest.model_validate(request.params)
        except ProtocolValidationError:
            self._write_invalid_dispatch_params(request.request_id)
            return
        dispatcher = server.dispatcher
        if dispatcher is None:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.DISPATCHER_UNAVAILABLE,
                    retryable=True,
                    message="The FreeCAD GUI dispatcher is unavailable.",
                ),
            )
            return
        timeout_seconds = server.config.request_timeout_seconds - (time.monotonic() - started_at)
        try:
            submission = dispatcher.submit_with_metadata(
                operation=request.method,
                payload=request.params,
                request_id=request.request_id,
                timeout_seconds=timeout_seconds,
            )
        except DispatcherSubmissionError as exc:
            self._write_error(request_id=request.request_id, error=exc.error)
            return
        self._write_object_listing_outcome(
            request.request_id,
            submission.result,
            submission.encoded_line,
        )

    def _write_object_listing_outcome(
        self,
        request_id: str,
        outcome: dict[str, Any],
        prepared_line: bytes | None,
    ) -> None:
        try:
            collection = ObjectSummaryCollection.model_validate(outcome)
        except ProtocolValidationError:
            try:
                error = InspectionErrorDetails.model_validate(outcome)
            except (ProtocolValidationError, ValueError):
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            if error.code not in _DOCUMENT_LIST_OBJECTS_ERRORS:
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=False,
                result=None,
                error=error,
            )
        else:
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=True,
                result=collection.model_dump(mode="json"),
                error=None,
            )
        self._write_response(response, prepared_line=prepared_line)

    def _handle_document_get_dependency_graph(
        self,
        server: _ThreadingBridgeServer,
        request: RequestEnvelope,
        started_at: float,
    ) -> None:
        try:
            DocumentGetDependencyGraphRequest.model_validate(request.params)
        except ProtocolValidationError:
            self._write_invalid_dispatch_params(request.request_id)
            return
        dispatcher = server.dispatcher
        if dispatcher is None:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.DISPATCHER_UNAVAILABLE,
                    retryable=True,
                    message="The FreeCAD GUI dispatcher is unavailable.",
                ),
            )
            return
        timeout_seconds = server.config.request_timeout_seconds - (time.monotonic() - started_at)
        try:
            submission = dispatcher.submit_with_metadata(
                operation=request.method,
                payload=request.params,
                request_id=request.request_id,
                timeout_seconds=timeout_seconds,
            )
        except DispatcherSubmissionError as exc:
            self._write_error(request_id=request.request_id, error=exc.error)
            return
        self._write_dependency_graph_outcome(
            request.request_id,
            submission.result,
            submission.encoded_line,
        )

    def _write_dependency_graph_outcome(
        self,
        request_id: str,
        outcome: dict[str, Any],
        prepared_line: bytes | None,
    ) -> None:
        try:
            graph = DependencyGraphSummary.model_validate(outcome)
        except ProtocolValidationError:
            try:
                error = InspectionErrorDetails.model_validate(outcome)
            except (ProtocolValidationError, ValueError):
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            if error.code not in _DOCUMENT_DEPENDENCY_GRAPH_ERRORS:
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=False,
                result=None,
                error=error,
            )
        else:
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=True,
                result=graph.model_dump(mode="json"),
                error=None,
            )
        self._write_response(response, prepared_line=prepared_line)

    def _handle_object_inspect(
        self,
        server: _ThreadingBridgeServer,
        request: RequestEnvelope,
        started_at: float,
    ) -> None:
        try:
            ObjectInspectRequest.model_validate(request.params)
        except ProtocolValidationError:
            self._write_invalid_dispatch_params(request.request_id)
            return
        dispatcher = server.dispatcher
        if dispatcher is None:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.DISPATCHER_UNAVAILABLE,
                    retryable=True,
                    message="The FreeCAD GUI dispatcher is unavailable.",
                ),
            )
            return
        timeout_seconds = server.config.request_timeout_seconds - (time.monotonic() - started_at)
        try:
            submission = dispatcher.submit_with_metadata(
                operation=request.method,
                payload=request.params,
                request_id=request.request_id,
                timeout_seconds=timeout_seconds,
            )
        except DispatcherSubmissionError as exc:
            self._write_error(request_id=request.request_id, error=exc.error)
            return
        self._write_object_inspection_outcome(
            request.request_id,
            submission.result,
            submission.encoded_line,
        )

    def _write_object_inspection_outcome(
        self,
        request_id: str,
        outcome: dict[str, Any],
        prepared_line: bytes | None,
    ) -> None:
        try:
            inspection = TargetedObjectInspection.model_validate(outcome)
        except ProtocolValidationError:
            try:
                error = InspectionErrorDetails.model_validate(outcome)
            except (ProtocolValidationError, ValueError):
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            if error.code not in _OBJECT_INSPECT_ERRORS:
                error = inspection_error(
                    InspectionErrorCode.FREECAD_INSPECTION_FAILED,
                    "schema_validation_failed",
                )
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=False,
                result=None,
                error=error,
            )
        else:
            response = InspectionResultEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=request_id,
                ok=True,
                result=inspection.model_dump(mode="json"),
                error=None,
            )
        self._write_response(response, prepared_line=prepared_line)

    def _handle_dispatcher_probe(
        self,
        server: _ThreadingBridgeServer,
        request: RequestEnvelope,
        started_at: float,
    ) -> None:
        try:
            DispatcherProbeRequest.model_validate(request.params)
        except ProtocolValidationError:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.INVALID_DISPATCH_PARAMS,
                    retryable=False,
                    message="Dispatcher request parameters are invalid.",
                ),
            )
            return

        dispatcher = server.dispatcher
        if dispatcher is None:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.DISPATCHER_UNAVAILABLE,
                    retryable=True,
                    message="The FreeCAD GUI dispatcher is unavailable.",
                ),
            )
            return

        timeout_seconds = server.config.request_timeout_seconds - (time.monotonic() - started_at)
        try:
            result = dispatcher.submit(
                operation=request.method,
                payload=request.params,
                request_id=request.request_id,
                timeout_seconds=timeout_seconds,
            )
            parsed = DispatcherProbeResult.model_validate(result)
        except DispatcherSubmissionError as exc:
            self._write_error(request_id=request.request_id, error=exc.error)
            return
        except ProtocolValidationError:
            self._write_error(
                request_id=request.request_id,
                error=ErrorDetails(
                    code=BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE,
                    retryable=True,
                    message="The FreeCAD GUI dispatcher returned malformed data.",
                ),
            )
            return

        response = ResponseEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id=request.request_id,
            ok=True,
            result=parsed.model_dump(mode="json"),
            error=None,
        )
        self._write_response(response)

    def _read_limited_line(self) -> tuple[bytes | None, bytes | ErrorDetails | None]:
        chunks: list[bytes] = []
        total = 0

        while True:
            try:
                chunk = self.request.recv(4096)
            except TimeoutError:
                return None, timeout_error()
            except OSError:
                return None, timeout_error()
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > MAX_PAYLOAD_BYTES:
                return None, None
            if b"\n" in chunk:
                data = b"".join(chunks)
                line, _separator, _rest = data.partition(b"\n")
                return line, _rest.strip() or None

        return b"".join(chunks), None

    def _write_error(self, request_id: str, error: ErrorDetails) -> None:
        response = ResponseEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id=request_id,
            ok=False,
            result=None,
            error=error,
        )
        self._write_response(response)

    def _write_response(
        self,
        response: ResponseEnvelope | InspectionResultEnvelope,
        *,
        prepared_line: bytes | None = None,
    ) -> None:
        data = encode_response_line(response)
        if prepared_line is not None and prepared_line != data:
            return
        if len(data) > MAX_PAYLOAD_BYTES:
            if prepared_line is not None:
                return
            fallback = ResponseEnvelope(
                protocol_version=PROTOCOL_VERSION,
                request_id=response.request_id,
                ok=False,
                result=None,
                error=ErrorDetails(
                    code=BridgeErrorCode.PAYLOAD_TOO_LARGE,
                    retryable=False,
                    message="Bridge response payload exceeds the configured limit.",
                ),
            )
            data = encode_response_line(fallback)
            if len(data) > MAX_PAYLOAD_BYTES:
                return
        try:
            self.request.sendall(data)
        except OSError:
            return


class OpenCADBridgeServer:
    """Threaded loopback bridge server with a narrow internal method allowlist."""

    def __init__(
        self,
        config: BridgeServerConfig,
        runtime_snapshot: BridgeHandshakeResult | None = None,
        metadata_provider: Callable[[], BridgeHandshakeResult | None] | None = None,
        dispatcher: MainThreadDispatcher | None = None,
    ) -> None:
        self._config = config
        self._metadata_provider = metadata_provider or (lambda: runtime_snapshot)
        self._server = _ThreadingBridgeServer(
            (config.host, config.port),
            _BridgeRequestHandler,
            config,
            self._metadata_provider,
            dispatcher,
        )
        self._thread: threading.Thread | None = None
        self._started = False
        self._closed = False

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("bridge server has already been closed")
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        self._started = True

    def stop(self) -> None:
        if self._closed:
            return
        if self._started:
            self._server.shutdown()
        self._server.close_active_requests()
        self._server.server_close()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1)
        self._thread = None
        self._started = False
        self._closed = True


def default_freecad_metadata(session_id: str) -> BridgeHandshakeResult:
    import FreeCAD  # type: ignore
    import Part  # type: ignore

    version = FreeCAD.Version()
    if not isinstance(version, list | tuple) or len(version) < 3:
        raise RuntimeError("FreeCAD version is unavailable")
    freecad_version = ".".join(str(part) for part in version[:3])
    occt_version = str(getattr(Part, "OCC_VERSION", ""))
    if not freecad_version or not occt_version:
        raise RuntimeError("FreeCAD runtime metadata is unavailable")

    return BridgeHandshakeResult(
        protocol_version=PROTOCOL_VERSION,
        bridge_version=BRIDGE_VERSION,
        freecad_version=freecad_version,
        python_version=platform.python_version(),
        occt_version=occt_version,
        session_id=session_id,
        capabilities=("health", "document_read"),
    )


def safe_request_id(payload: dict[str, object]) -> str:
    try:
        return require_string(payload, "request_id", max_length=128).strip()
    except ProtocolValidationError:
        return "unknown"
