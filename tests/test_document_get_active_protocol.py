from __future__ import annotations

import json

import pytest
from opencad_protocol import DOCUMENT_GET_ACTIVE_METHOD, DocumentGetActiveRequest
from opencad_protocol.envelope import ResponseEnvelope
from opencad_protocol.errors import BridgeErrorCode, ErrorDetails
from opencad_protocol.inspection import DocumentSummary, RecomputeStatus, RecomputeSummary
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionResultEnvelope,
    inspection_error,
)
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import PROTOCOL_VERSION


def _summary() -> DocumentSummary:
    return DocumentSummary.model_validate(
        {
            "schema_version": "document-summary/0.1",
            "document_id": "doc_A123456789012345678901",
            "snapshot_id": "snap_B123456789012345678901",
            "identity_session_id": "ids_C123456789012345678901",
            "internal_name": "Unnamed",
            "label": "Bracket fixture",
            "is_active": True,
            "object_count": 1,
            "is_modified": False,
            "recompute_status": RecomputeSummary(
                status=RecomputeStatus.UNKNOWN,
                message_code="RECOMPUTE_STATUS_UNAVAILABLE",
            ).model_dump(mode="json"),
        }
    )


def test_document_get_active_request_accepts_exactly_empty_object() -> None:
    request = DocumentGetActiveRequest.model_validate({})

    assert DOCUMENT_GET_ACTIVE_METHOD == "document.get_active"
    assert request.model_dump(mode="json") == {}


@pytest.mark.parametrize(
    "payload",
    [None, [], "", "document", 0, 1, False, True, {"unexpected": True}],
)
def test_document_get_active_request_rejects_every_nonempty_or_nonobject_shape(
    payload: object,
) -> None:
    with pytest.raises(ProtocolValidationError):
        DocumentGetActiveRequest.model_validate(payload)


def test_document_success_uses_top_level_inspection_envelope_exactly() -> None:
    envelope = InspectionResultEnvelope(
        protocol_version=PROTOCOL_VERSION,
        request_id="request-success",
        ok=True,
        result=_summary().model_dump(mode="json"),
        error=None,
    )

    wire = json.loads(envelope.model_dump_json())
    assert wire == {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": "request-success",
        "ok": True,
        "result": _summary().model_dump(mode="json"),
        "error": None,
    }
    assert wire["result"]["schema_version"] == "document-summary/0.1"


@pytest.mark.parametrize(
    ("code", "message_code", "retryable"),
    [
        (InspectionErrorCode.NO_ACTIVE_DOCUMENT, "no_active_document", True),
        (InspectionErrorCode.DOCUMENT_CLOSED, "document_closed", False),
        (
            InspectionErrorCode.FREECAD_INSPECTION_FAILED,
            "schema_validation_failed",
            False,
        ),
    ],
)
def test_document_domain_errors_use_top_level_inspection_envelope(
    code: InspectionErrorCode,
    message_code: str,
    retryable: bool,
) -> None:
    envelope = InspectionResultEnvelope(
        protocol_version=PROTOCOL_VERSION,
        request_id="request-error",
        ok=False,
        result=None,
        error=inspection_error(code, message_code),
    )

    wire = json.loads(envelope.model_dump_json())
    assert wire["result"] is None
    assert wire["error"] == {
        "schema_version": "inspection-error/0.1",
        "code": code.value,
        "retryable": retryable,
        "message_code": message_code,
    }
    with pytest.raises(ProtocolValidationError):
        ResponseEnvelope.model_validate(wire)


@pytest.mark.parametrize(
    ("code", "retryable", "message"),
    [
        (
            BridgeErrorCode.INVALID_DISPATCH_PARAMS,
            False,
            "Dispatcher request parameters are invalid.",
        ),
        (
            BridgeErrorCode.DISPATCHER_TIMEOUT,
            True,
            "The FreeCAD GUI dispatcher request timed out before completion.",
        ),
        (
            BridgeErrorCode.INVALID_REQUEST,
            False,
            "Bridge request is not a valid protocol envelope.",
        ),
        (
            BridgeErrorCode.AUTHENTICATION_FAILED,
            False,
            "The bridge session token was rejected.",
        ),
    ],
)
def test_bridge_failures_remain_response_envelopes(
    code: BridgeErrorCode,
    retryable: bool,
    message: str,
) -> None:
    envelope = ResponseEnvelope(
        protocol_version=PROTOCOL_VERSION,
        request_id="request-bridge-error",
        ok=False,
        result=None,
        error=ErrorDetails(code=code, retryable=retryable, message=message),
    )

    parsed = ResponseEnvelope.model_validate(json.loads(envelope.model_dump_json()))
    assert parsed.error is not None
    assert parsed.error.code == code


def test_inspection_envelope_is_never_nested_in_generic_response_result() -> None:
    nested = InspectionResultEnvelope(
        request_id="inner",
        ok=True,
        result=_summary().model_dump(mode="json"),
        error=None,
    ).model_dump(mode="json")
    generic = ResponseEnvelope(
        protocol_version=PROTOCOL_VERSION,
        request_id="outer",
        ok=True,
        result=nested,
        error=None,
    )

    assert generic.result is not None
    with pytest.raises(ProtocolValidationError):
        InspectionResultEnvelope.model_validate(generic.model_dump(mode="json"))
