from __future__ import annotations

import json
import socket
import socketserver
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import pytest
from opencad_freecad_adapter import BridgeClient, BridgeSettings
from opencad_protocol.dependency_inspection import (
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
)
from opencad_protocol.envelope import RequestEnvelope, ResponseEnvelope
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION
from OpenCADBridge.bridge_server import BridgeServerConfig, OpenCADBridgeServer

TOKEN = "test-session-token"


def fake_metadata(session_id: str = "fake-session") -> BridgeHandshakeResult:
    return BridgeHandshakeResult(
        protocol_version=PROTOCOL_VERSION,
        bridge_version=BRIDGE_VERSION,
        freecad_version="1.0.2",
        python_version="3.11.15",
        occt_version="7.8.1",
        session_id=session_id,
        capabilities=("health", "document_read"),
    )


@dataclass
class RunningBridge:
    token: str = TOKEN
    port: int = 0
    delay_seconds: float = 0
    request_timeout_seconds: float = 1.0
    max_concurrent_clients: int = 8

    def __post_init__(self) -> None:
        config = BridgeServerConfig(
            host="127.0.0.1",
            port=self.port,
            session_token=self.token,
            session_id="fake-session",
            request_timeout_seconds=self.request_timeout_seconds,
            max_concurrent_clients=self.max_concurrent_clients,
        )

        def metadata_provider() -> BridgeHandshakeResult:
            if self.delay_seconds:
                time.sleep(self.delay_seconds)
            return fake_metadata(config.session_id)

        self.server = OpenCADBridgeServer(config, metadata_provider=metadata_provider)

    def __enter__(self) -> RunningBridge:
        self.server.start()
        self.port = self.server.port
        return self

    def __exit__(self, *_args: object) -> None:
        self.server.stop()


class _RawResponseServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self, payload_factory: Callable[[dict[str, Any]], bytes]) -> None:
        self.payload_factory = payload_factory
        super().__init__(("127.0.0.1", 0), _RawResponseHandler)
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.shutdown()
        self.server_close()
        self.thread.join(timeout=1)


class _RawResponseHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        raw = self.request.recv(4096)
        try:
            request = json.loads(raw.partition(b"\n")[0].decode("utf-8"))
        except Exception:
            request = {}
        server = self.server
        if isinstance(server, _RawResponseServer):
            payload = server.payload_factory(request)
            if payload:
                self.request.sendall(payload)


class _SlowDripServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

    def __init__(self, response: bytes, delay_seconds: float) -> None:
        self.response = response
        self.delay_seconds = delay_seconds
        super().__init__(("127.0.0.1", 0), _SlowDripHandler)
        self.thread = threading.Thread(target=self.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.shutdown()
        self.server_close()
        self.thread.join(timeout=1)


class _SlowDripHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        self.request.recv(4096)
        server = self.server
        if isinstance(server, _SlowDripServer):
            for byte in server.response:
                try:
                    self.request.sendall(bytes([byte]))
                except OSError:
                    return
                time.sleep(server.delay_seconds)


def bridge_client(port: int, token: str = TOKEN, timeout: float = 1.0) -> BridgeClient:
    return BridgeClient(
        BridgeSettings(
            host="127.0.0.1",
            port=port,
            session_token=token,
            timeout_seconds=timeout,
        )
    )


def raw_rpc(port: int, payload: dict[str, Any] | bytes) -> dict[str, Any]:
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8") + b"\n"
    with socket.create_connection(("127.0.0.1", port), timeout=1) as sock:
        sock.settimeout(1)
        sock.sendall(data)
        response = sock.recv(MAX_PAYLOAD_BYTES)
    return json.loads(response.partition(b"\n")[0].decode("utf-8"))


def request_payload(
    method: str = "bridge.handshake",
    token: str = TOKEN,
    request_id: str = "request-1",
    protocol_version: str = PROTOCOL_VERSION,
) -> dict[str, Any]:
    return {
        "protocol_version": protocol_version,
        "request_id": request_id,
        "session_token": token,
        "method": method,
        "params": {},
    }


def test_fake_bridge_successful_handshake() -> None:
    with RunningBridge() as bridge:
        status = bridge_client(bridge.port).get_connection_status()

    assert status.status == "connected"
    assert status.protocol_version == PROTOCOL_VERSION
    assert status.bridge_version == BRIDGE_VERSION
    assert status.freecad_version == "1.0.2"
    assert status.python_version == "3.11.15"
    assert status.occt_version == "7.8.1"
    assert status.session_id == "fake-session"
    assert status.capabilities == ("health", "document_read")
    assert status.latency_ms >= 0


def test_fake_bridge_wrong_token() -> None:
    with RunningBridge() as bridge:
        status = bridge_client(bridge.port, token="wrong-token").get_connection_status()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.AUTHENTICATION_FAILED
    assert status.error.retryable is False


def test_fake_bridge_timeout() -> None:
    with RunningBridge(delay_seconds=0.25) as bridge:
        status = bridge_client(bridge.port, timeout=0.05).get_connection_status()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.FREECAD_BRIDGE_TIMEOUT


def test_fake_bridge_malformed_response() -> None:
    server = _RawResponseServer(lambda _request: b"not-json\n")
    server.start()
    try:
        status = bridge_client(server.port).get_connection_status()
    finally:
        server.stop()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE


@pytest.mark.parametrize(
    "payload",
    [
        b"null\n",
        b"true\n",
        b"false\n",
        b"123\n",
        b'"text"\n',
        b"[]\n",
        b"[[1, 2]]\n",
    ],
)
def test_client_rejects_valid_json_non_object_responses(payload: bytes) -> None:
    server = _RawResponseServer(lambda _request: payload)
    server.start()
    try:
        status = bridge_client(server.port).get_connection_status()
    finally:
        server.stop()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE


def test_request_id_round_trip() -> None:
    request = request_payload(request_id="round-trip-id")
    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(raw_rpc(bridge.port, request))

    assert response.request_id == "round-trip-id"
    assert response.ok is True


def test_1000_sequential_handshakes() -> None:
    with RunningBridge() as bridge:
        client = bridge_client(bridge.port)
        for _ in range(1000):
            assert client.get_connection_status().status == "connected"


def test_bridge_restart_and_reconnect() -> None:
    bridge = RunningBridge()
    bridge.__enter__()
    port = bridge.port
    client = bridge_client(port)

    try:
        assert client.get_connection_status().status == "connected"
    finally:
        bridge.__exit__()

    assert client.get_connection_status().status == "disconnected"

    restarted = RunningBridge(port=port)
    restarted.__enter__()
    try:
        assert client.get_connection_status().status == "connected"
    finally:
        restarted.__exit__()


def test_mcp_restart_with_bridge_alive() -> None:
    with RunningBridge() as bridge:
        first_client = bridge_client(bridge.port)
        second_client = bridge_client(bridge.port)

        assert first_client.get_connection_status().status == "connected"
        assert second_client.get_connection_status().status == "connected"


def test_freecad_closed_mid_request() -> None:
    server = _RawResponseServer(lambda _request: b"")
    server.start()
    try:
        status = bridge_client(server.port).get_connection_status()
    finally:
        server.stop()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.FREECAD_BRIDGE_UNAVAILABLE


@pytest.mark.parametrize(
    "host",
    ["", "localhost", "0.0.0.0", "::", "::1", "192.168.1.10", "my-machine"],
)
def test_bridge_rejects_non_loopback_binding(host: str) -> None:
    with pytest.raises(ValueError, match="127.0.0.1"):
        BridgeServerConfig(host=host, port=0, session_token=TOKEN)


def test_payload_size_limit() -> None:
    oversized = (
        b'{"protocol_version":"0.1","request_id":"big","session_token":"'
        + (b"x" * MAX_PAYLOAD_BYTES)
        + b'","method":"bridge.handshake","params":{}}\n'
    )

    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(raw_rpc(bridge.port, oversized))

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.PAYLOAD_TOO_LARGE


def test_unregistered_method_rejected() -> None:
    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(
            raw_rpc(bridge.port, request_payload(method="bridge.unknown"))
        )

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.METHOD_NOT_FOUND


@pytest.mark.parametrize("method", ([], {}))
def test_container_valued_method_returns_structured_invalid_request(method: object) -> None:
    payload = request_payload()
    payload["method"] = method

    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(raw_rpc(bridge.port, payload))

    assert response.ok is False
    assert response.request_id == "unknown"
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.INVALID_REQUEST


def test_no_arbitrary_python_method() -> None:
    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(
            raw_rpc(bridge.port, request_payload(method="python.execute"))
        )

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.FORBIDDEN_METHOD


def test_no_filesystem_method() -> None:
    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(
            raw_rpc(bridge.port, request_payload(method="filesystem.read"))
        )

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.FORBIDDEN_METHOD


def test_protocol_mismatch_rejected_by_server() -> None:
    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(
            raw_rpc(bridge.port, request_payload(protocol_version="9.9"))
        )

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.INVALID_PROTOCOL_VERSION


def test_protocol_mismatch_with_invalid_request_id_still_returns_structured_error() -> None:
    with RunningBridge() as bridge:
        response = ResponseEnvelope.model_validate(
            raw_rpc(
                bridge.port,
                request_payload(protocol_version="9.9", request_id="x" * 129),
            )
        )

    assert response.request_id == "unknown"
    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.INVALID_PROTOCOL_VERSION


def test_protocol_mismatch_rejected_by_client() -> None:
    def response_with_bad_protocol(request: dict[str, Any]) -> bytes:
        return (
            json.dumps(
                {
                    "protocol_version": "9.9",
                    "request_id": request.get("request_id", "unknown"),
                    "ok": True,
                    "result": fake_metadata().model_dump(mode="json"),
                    "error": None,
                }
            ).encode("utf-8")
            + b"\n"
        )

    server = _RawResponseServer(response_with_bad_protocol)
    server.start()
    try:
        status = bridge_client(server.port).get_connection_status()
    finally:
        server.stop()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.INVALID_PROTOCOL_VERSION


def test_request_id_mismatch_rejected_by_client() -> None:
    def response_with_wrong_id(_request: dict[str, Any]) -> bytes:
        response = ResponseEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id="wrong-id",
            ok=True,
            result=fake_metadata().model_dump(mode="json"),
            error=None,
        )
        return response.model_dump_json().encode("utf-8") + b"\n"

    server = _RawResponseServer(response_with_wrong_id)
    server.start()
    try:
        status = bridge_client(server.port).get_connection_status()
    finally:
        server.stop()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.REQUEST_ID_MISMATCH


def test_default_bridge_without_runtime_snapshot_is_not_connected() -> None:
    config = BridgeServerConfig(port=0, session_token=TOKEN)
    server = OpenCADBridgeServer(config)
    server.start()
    try:
        response = ResponseEnvelope.model_validate(raw_rpc(server.port, request_payload()))
    finally:
        server.stop()

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.FREECAD_RUNTIME_UNAVAILABLE


def test_invalid_provider_snapshot_is_runtime_unavailable() -> None:
    class InvalidSnapshot:
        def model_dump(self, mode: str | None = None) -> dict[str, object]:
            return {
                "protocol_version": PROTOCOL_VERSION,
                "bridge_version": BRIDGE_VERSION,
                "freecad_version": "unknown",
                "python_version": "3.11.15",
                "occt_version": "7.8.1",
                "session_id": "fake-session",
                "capabilities": ["health", "document_read"],
            }

    config = BridgeServerConfig(port=0, session_token=TOKEN)
    server = OpenCADBridgeServer(config, metadata_provider=lambda: InvalidSnapshot())  # type: ignore[arg-type]
    server.start()
    try:
        response = ResponseEnvelope.model_validate(raw_rpc(server.port, request_payload()))
    finally:
        server.stop()

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.FREECAD_RUNTIME_UNAVAILABLE


def test_client_rejects_invalid_successful_handshake_payload() -> None:
    def invalid_success(request: dict[str, Any]) -> bytes:
        return (
            json.dumps(
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "request_id": request.get("request_id", "unknown"),
                    "ok": True,
                    "result": {
                        "protocol_version": PROTOCOL_VERSION,
                        "bridge_version": BRIDGE_VERSION,
                        "freecad_version": "unknown",
                        "python_version": "3.11.15",
                        "occt_version": "7.8.1",
                        "session_id": "fake-session",
                        "capabilities": ["health", "document_read"],
                    },
                    "error": None,
                }
            ).encode("utf-8")
            + b"\n"
        )

    server = _RawResponseServer(invalid_success)
    server.start()
    try:
        status = bridge_client(server.port).get_connection_status()
    finally:
        server.stop()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE


def test_provider_exception_is_structured_internal_error() -> None:
    def broken_provider() -> BridgeHandshakeResult:
        raise RuntimeError("secret path F:\\private\\token.txt")

    config = BridgeServerConfig(port=0, session_token=TOKEN)
    server = OpenCADBridgeServer(config, metadata_provider=broken_provider)
    server.start()
    try:
        response = ResponseEnvelope.model_validate(raw_rpc(server.port, request_payload()))
    finally:
        server.stop()

    assert response.ok is False
    assert response.error is not None
    assert response.error.code == BridgeErrorCode.INTERNAL_ERROR
    assert "private" not in response.error.message
    assert "token" not in response.error.message.lower()


def test_partial_request_without_newline_times_out_and_cleans_up() -> None:
    with RunningBridge(request_timeout_seconds=0.1) as bridge:
        with socket.create_connection(("127.0.0.1", bridge.port), timeout=1) as sock:
            sock.settimeout(1)
            sock.sendall(b'{"protocol_version":"0.1"')
            response = sock.recv(MAX_PAYLOAD_BYTES)

    payload = json.loads(response.partition(b"\n")[0].decode("utf-8"))
    parsed = ResponseEnvelope.model_validate(payload)
    assert parsed.ok is False
    assert parsed.error is not None
    assert parsed.error.code == BridgeErrorCode.FREECAD_BRIDGE_TIMEOUT


def test_busy_response_surfaces_as_busy_to_client() -> None:
    with RunningBridge(max_concurrent_clients=1, request_timeout_seconds=0.5) as bridge:
        with socket.create_connection(("127.0.0.1", bridge.port), timeout=1) as hold:
            hold.sendall(b"{")
            status = bridge_client(bridge.port, timeout=1).get_connection_status()

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.BRIDGE_BUSY


def test_saturated_bridge_validates_dependency_params_before_busy() -> None:
    with RunningBridge(max_concurrent_clients=1, request_timeout_seconds=0.5) as bridge:
        with socket.create_connection(("127.0.0.1", bridge.port), timeout=1) as hold:
            hold.sendall(b"{")
            invalid_payload = request_payload(method=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD)
            invalid_payload["params"] = {"unexpected": True}
            invalid = ResponseEnvelope.model_validate(raw_rpc(bridge.port, invalid_payload))
            valid = ResponseEnvelope.model_validate(
                raw_rpc(
                    bridge.port,
                    request_payload(method=DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD),
                )
            )

    assert invalid.error is not None
    assert invalid.error.code == BridgeErrorCode.INVALID_DISPATCH_PARAMS
    assert valid.error is not None
    assert valid.error.code == BridgeErrorCode.BRIDGE_BUSY


def test_stop_during_active_partial_request_is_bounded() -> None:
    bridge = RunningBridge(request_timeout_seconds=5)
    bridge.__enter__()
    hold = socket.create_connection(("127.0.0.1", bridge.port), timeout=1)
    try:
        hold.sendall(b"{")
        started = time.monotonic()
        bridge.__exit__()
        elapsed = time.monotonic() - started
    finally:
        hold.close()

    assert elapsed < 1.5


def test_server_stop_before_start_is_idempotent() -> None:
    config = BridgeServerConfig(port=0, session_token=TOKEN)
    server = OpenCADBridgeServer(config)

    started = time.monotonic()
    server.stop()
    elapsed = time.monotonic() - started

    assert elapsed < 0.5


def test_client_total_deadline_stops_slow_drip_response() -> None:
    response = (
        ResponseEnvelope(
            protocol_version=PROTOCOL_VERSION,
            request_id="irrelevant",
            ok=True,
            result=fake_metadata().model_dump(mode="json"),
            error=None,
        ).model_dump_json()
        + "\n"
    ).encode("utf-8")
    server = _SlowDripServer(response=response, delay_seconds=0.03)
    server.start()
    start = time.monotonic()
    try:
        status = bridge_client(server.port, timeout=0.15).get_connection_status()
    finally:
        server.stop()
    elapsed = time.monotonic() - start

    assert status.status == "disconnected"
    assert status.error.code == BridgeErrorCode.FREECAD_BRIDGE_TIMEOUT
    assert elapsed < 0.8


def test_concurrent_handshake_burst_cleans_up() -> None:
    with RunningBridge() as bridge:
        client = bridge_client(bridge.port)
        with ThreadPoolExecutor(max_workers=16) as executor:
            results = list(executor.map(lambda _i: client.get_connection_status(), range(32)))

        assert all(result.status == "connected" for result in results)
        assert bridge.server._thread is not None
        assert bridge.server._thread.is_alive()


def test_direct_request_envelope_round_trip_shape() -> None:
    request = RequestEnvelope.model_validate(request_payload())

    assert request.method == "bridge.handshake"
    assert request.session_token == TOKEN
