import socket

from opencad_mcp.tools.connection import get_connection_status_tool
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION
from OpenCADBridge.bridge_server import BridgeServerConfig, OpenCADBridgeServer


def test_get_connection_status_tool_connected(monkeypatch) -> None:
    token = "tool-token"
    config = BridgeServerConfig(port=0, session_token=token, session_id="tool-session")
    server = OpenCADBridgeServer(
        config,
        metadata_provider=lambda: BridgeHandshakeResult(
            bridge_version=BRIDGE_VERSION,
            freecad_version="1.0.2",
            python_version="3.11.15",
            occt_version="7.8.1",
            session_id="tool-session",
        ),
    )
    server.start()
    try:
        monkeypatch.setenv("OPENCAD_BRIDGE_PORT", str(server.port))
        monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", token)
        payload = get_connection_status_tool()
    finally:
        server.stop()

    assert payload["status"] == "connected"
    assert payload["protocol_version"] == PROTOCOL_VERSION
    assert payload["bridge_version"] == BRIDGE_VERSION


def test_get_connection_status_tool_disconnected(monkeypatch) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        unused_port = sock.getsockname()[1]

    monkeypatch.setenv("OPENCAD_BRIDGE_PORT", str(unused_port))
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "unused-token")

    payload = get_connection_status_tool()

    assert payload["status"] == "disconnected"
    assert payload["error"]["code"] == BridgeErrorCode.FREECAD_BRIDGE_UNAVAILABLE.value
    assert payload["error"]["retryable"] is True


def test_get_connection_status_tool_requires_token(monkeypatch) -> None:
    monkeypatch.delenv("OPENCAD_BRIDGE_TOKEN", raising=False)

    payload = get_connection_status_tool()

    assert payload["status"] == "disconnected"
    assert payload["error"]["code"] == BridgeErrorCode.INVALID_REQUEST.value
    assert "token" in payload["error"]["message"].lower()
