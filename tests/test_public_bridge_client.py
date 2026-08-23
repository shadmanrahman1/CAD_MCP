from __future__ import annotations

import json
import time

import pytest
from opencad_freecad_adapter import BridgeCallError, BridgeClient, BridgeSettings
from opencad_freecad_adapter.bridge_client import _reject_duplicate_keys
from opencad_protocol.envelope import RequestEnvelope
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.identity import ObjectSessionId
from opencad_protocol.object_inspection import OBJECT_INSPECT_METHOD
from opencad_protocol.security import MAX_PAYLOAD_BYTES
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import PROTOCOL_VERSION


def _client() -> BridgeClient:
    return BridgeClient(
        BridgeSettings(
            port=9787,
            session_token="test-transport-token",
            timeout_seconds=2.0,
        )
    )


def _document_payload() -> dict[str, object]:
    return {
        "schema_version": "document-summary/0.1",
        "document_id": "doc_0000000000000000000001",
        "snapshot_id": "snap_0000000000000000000001",
        "identity_session_id": "ids_0000000000000000000001",
        "internal_name": "Fixture",
        "label": "Fixture",
        "is_active": True,
        "object_count": 0,
        "is_modified": False,
        "recompute_status": {
            "status": "clean",
            "failed_object_ids": [],
            "pending_object_ids": [],
            "message_code": None,
        },
    }


def _inspection_response(request_id: str) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "ok": True,
        "result": _document_payload(),
        "error": None,
    }


def test_bridge_client_has_no_arbitrary_rpc_escape_hatch() -> None:
    client = _client()
    with pytest.raises(ValueError, match="typed read-only allowlist"):
        client._request_envelope("document.save", "req_forbidden")
    assert not hasattr(client, "call")
    assert not hasattr(client, "request")


def test_typed_inspection_rejects_correlation_mismatch(monkeypatch) -> None:
    client = _client()
    monkeypatch.setattr(
        client,
        "_send_mapping",
        lambda _envelope: _inspection_response("req_wrong"),
    )
    with pytest.raises(BridgeCallError) as captured:
        client.get_active_document(request_id="req_expected")
    assert captured.value.error.code == BridgeErrorCode.REQUEST_ID_MISMATCH


def test_typed_inspection_rejects_unknown_nested_response_fields(monkeypatch) -> None:
    client = _client()
    response = _inspection_response("req_malformed")
    assert isinstance(response["result"], dict)
    response["result"]["absolute_path"] = r"C:\secret.FCStd"
    monkeypatch.setattr(client, "_send_mapping", lambda _envelope: response)

    with pytest.raises(ProtocolValidationError, match="inspection response is invalid"):
        client.get_active_document(request_id="req_malformed")


def test_object_inspection_uses_exact_method_params_and_typed_result(monkeypatch) -> None:
    client = _client()
    object_id = ObjectSessionId("obj_0000000000000000000001")
    captured: list[RequestEnvelope] = []
    response = {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": "req_object",
        "ok": True,
        "result": {
            "schema_version": "targeted-object-inspection/0.1",
            "document_id": "doc_0000000000000000000001",
            "object_id": str(object_id),
            "snapshot_id": "snap_0000000000000000000001",
            "identity_session_id": "ids_0000000000000000000001",
            "internal_name": "Box",
            "label": "Box",
            "type_id": "Part::Box",
            "capability": {
                "classification": "curated_properties",
                "cost": "low",
                "supported_groups": ["dimensions"],
                "property_count": 1,
                "write_enabled": False,
            },
            "properties": [
                {
                    "property_id": "length",
                    "label": "Length",
                    "group": "dimensions",
                    "value": {
                        "kind": "quantity",
                        "number": 10.0,
                        "unit": "mm",
                        "display": "10 mm",
                    },
                    "source": "freecad_property",
                    "confidence": "reported",
                    "editable": False,
                }
            ],
            "omissions": [],
            "complete": True,
            "truncated": False,
            "ordering": "property_id_ascending",
            "inspection_scope": "curated_type_registry",
        },
        "error": None,
    }

    def send(envelope: RequestEnvelope):
        captured.append(envelope)
        return response

    monkeypatch.setattr(client, "_send_mapping", send)
    outcome = client.inspect_object(object_id=object_id, request_id="req_object")

    assert outcome.value is not None
    assert outcome.value.object_id == object_id
    envelope = captured[0]
    assert envelope.method == OBJECT_INSPECT_METHOD
    assert envelope.params == {"object_id": str(object_id)}


def test_duplicate_json_fields_are_rejected_before_schema_validation() -> None:
    wire = '{"ok":true,"ok":false}'
    with pytest.raises(ProtocolValidationError, match="duplicate fields"):
        json.loads(wire, object_pairs_hook=_reject_duplicate_keys)


class _ChunkSocket:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = iter(chunks)

    def settimeout(self, _timeout: float) -> None:
        return None

    def recv(self, _size: int) -> bytes:
        return next(self._chunks)


def test_transport_rejects_multiple_responses_after_newline() -> None:
    client = _client()
    sock = _ChunkSocket([b'{"one":1}\n{"two":2}\n'])
    with pytest.raises(ProtocolValidationError, match="more than one response"):
        client._read_line(sock, time.monotonic() + 1)  # type: ignore[arg-type]


def test_transport_reports_oversized_response_with_stable_bridge_code() -> None:
    client = _client()
    sock = _ChunkSocket([b"x" * (MAX_PAYLOAD_BYTES + 1)])
    with pytest.raises(BridgeCallError) as captured:
        client._read_line(sock, time.monotonic() + 1)  # type: ignore[arg-type]
    assert captured.value.error.code == BridgeErrorCode.PAYLOAD_TOO_LARGE
