import pytest
from opencad_protocol.dispatcher import (
    DISPATCHER_PROTOCOL_VERSION,
    DispatcherProbeRequest,
    DispatcherProbeResult,
)
from opencad_protocol.envelope import RequestEnvelope, ResponseEnvelope
from opencad_protocol.errors import BridgeErrorCode, ErrorDetails
from opencad_protocol.handshake import BridgeHandshakeResult
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import PROTOCOL_VERSION


def valid_request_payload() -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": "request-1",
        "session_token": "token",
        "method": "bridge.handshake",
        "params": {},
    }


def test_handshake_request_rejects_unknown_fields() -> None:
    payload = valid_request_payload()
    payload["unexpected"] = "not allowed"

    with pytest.raises(ProtocolValidationError):
        RequestEnvelope.model_validate(payload)


def test_handshake_response_requires_protocol_version() -> None:
    payload = {
        "request_id": "request-1",
        "ok": True,
        "result": {},
        "error": None,
    }

    with pytest.raises(ProtocolValidationError):
        ResponseEnvelope.model_validate(payload)


def test_session_token_is_required() -> None:
    payload = valid_request_payload()
    payload["session_token"] = ""

    with pytest.raises(ProtocolValidationError):
        RequestEnvelope.model_validate(payload)


@pytest.mark.parametrize("field", ["request_id", "session_token", "method"])
def test_request_string_fields_reject_whitespace(field: str) -> None:
    payload = valid_request_payload()
    payload[field] = "   "

    with pytest.raises(ProtocolValidationError):
        RequestEnvelope.model_validate(payload)


def test_invalid_protocol_version_is_rejected() -> None:
    payload = valid_request_payload()
    payload["protocol_version"] = "9.9"

    with pytest.raises(ProtocolValidationError):
        RequestEnvelope.model_validate(payload)


def test_error_schema_is_structured() -> None:
    error = ErrorDetails(
        code=BridgeErrorCode.FREECAD_BRIDGE_UNAVAILABLE,
        retryable=True,
        message="The local FreeCAD bridge is not reachable.",
    )

    assert error.code == BridgeErrorCode.FREECAD_BRIDGE_UNAVAILABLE
    assert error.retryable is True


def test_error_schema_rejects_unknown_fields() -> None:
    with pytest.raises(ProtocolValidationError):
        ErrorDetails.model_validate(
            {
                "code": BridgeErrorCode.INTERNAL_ERROR,
                "retryable": False,
                "message": "Nope.",
                "extra": "not allowed",
            }
        )


def valid_response_payload() -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": "request-1",
        "ok": True,
        "result": {
            "protocol_version": PROTOCOL_VERSION,
            "bridge_version": "0.1.0",
            "freecad_version": "1.0.2",
            "python_version": "3.11.15",
            "occt_version": "7.8.1",
            "session_id": "session-1",
            "capabilities": ["health", "document_read"],
        },
        "error": None,
    }


def valid_error_payload() -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": "request-1",
        "ok": False,
        "result": None,
        "error": {
            "code": BridgeErrorCode.FREECAD_BRIDGE_UNAVAILABLE.value,
            "retryable": True,
            "message": "The local FreeCAD bridge is not reachable.",
        },
    }


def test_response_rejects_success_with_empty_error_object() -> None:
    payload = valid_response_payload()
    payload["error"] = {}

    with pytest.raises(ProtocolValidationError):
        ResponseEnvelope.model_validate(payload)


def test_response_rejects_failure_with_empty_error_object() -> None:
    payload = valid_error_payload()
    payload["error"] = {}

    with pytest.raises(ProtocolValidationError):
        ResponseEnvelope.model_validate(payload)


def test_response_rejects_failure_with_result_data() -> None:
    payload = valid_error_payload()
    payload["result"] = {"token": "must-not-ride-with-errors"}

    with pytest.raises(ProtocolValidationError):
        ResponseEnvelope.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("bridge_version", "unknown"),
        ("freecad_version", " "),
        ("python_version", "not-a-version"),
        ("occt_version", "n/a"),
        ("session_id", "null"),
    ],
)
def test_handshake_rejects_placeholder_and_malformed_metadata(field: str, value: str) -> None:
    payload = valid_response_payload()["result"]
    assert isinstance(payload, dict)
    payload[field] = value

    with pytest.raises(ProtocolValidationError):
        BridgeHandshakeResult.model_validate(payload)


@pytest.mark.parametrize("capabilities", [["health", " "], ["health", "Bad-Name"], "health"])
def test_handshake_rejects_malformed_capabilities(capabilities: object) -> None:
    payload = valid_response_payload()["result"]
    assert isinstance(payload, dict)
    payload["capabilities"] = capabilities

    with pytest.raises(ProtocolValidationError):
        BridgeHandshakeResult.model_validate(payload)


def test_dispatcher_probe_request_rejects_unknown_fields() -> None:
    with pytest.raises(ProtocolValidationError):
        DispatcherProbeRequest.model_validate({"operation": "not-allowed"})


def test_dispatcher_probe_result_is_strict() -> None:
    result = DispatcherProbeResult.model_validate(
        {
            "request_id": "request-1",
            "dispatcher_status": "ready",
            "executed_on_gui_thread": True,
            "caller_was_gui_thread": False,
            "dispatcher_protocol_version": DISPATCHER_PROTOCOL_VERSION,
            "freecad_version": "1.1.1",
            "python_version": "3.11.14",
            "pyside_version": "6.8.3",
            "qt_version": "6.8.3",
        }
    )

    assert result.dispatcher_status == "ready"
    assert result.executed_on_gui_thread is True


def test_dispatcher_probe_result_rejects_bad_status() -> None:
    with pytest.raises(ProtocolValidationError):
        DispatcherProbeResult.model_validate(
            {
                "request_id": "request-1",
                "dispatcher_status": "maybe",
                "executed_on_gui_thread": True,
                "caller_was_gui_thread": False,
                "dispatcher_protocol_version": DISPATCHER_PROTOCOL_VERSION,
                "freecad_version": "1.1.1",
                "python_version": "3.11.14",
                "pyside_version": "6.8.3",
                "qt_version": "6.8.3",
            }
        )
