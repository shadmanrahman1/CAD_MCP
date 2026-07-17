from __future__ import annotations

import json
from dataclasses import FrozenInstanceError

import pytest
from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.inspection import (
    DocumentSummary,
    ObjectStatus,
    ObjectSummary,
    PageMetadata,
    RecomputeStatus,
    RecomputeSummary,
    TruncationMetadata,
    VisibilityStatus,
)
from opencad_protocol.inspection_errors import (
    InspectionErrorCode,
    InspectionErrorDetails,
    InspectionResultEnvelope,
    inspection_error,
)
from opencad_protocol.limits import (
    MAX_DOCUMENT_OBJECT_COUNT,
    MAX_PARENT_IDS,
    MAX_RECOMPUTE_OBJECT_IDS,
)
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import PROTOCOL_VERSION


def _document_id(index: int) -> str:
    return f"doc_{index:022d}"


def _snapshot_id(index: int) -> str:
    return f"snap_{index:022d}"


def _identity_session_id(index: int) -> str:
    return f"ids_{index:022d}"


def _object_id(index: int) -> str:
    return f"obj_{index:022d}"


DOC_ID = DocumentSessionId(_document_id(1))
SNAP_ID = InspectionSnapshotId(_snapshot_id(1))
IDENTITY_SESSION_ID = IdentitySessionId(_identity_session_id(1))
OBJ_A = ObjectSessionId(_object_id(1))
OBJ_B = ObjectSessionId(_object_id(2))
OBJ_C = ObjectSessionId(_object_id(3))


def recompute_payload(status: str = "clean") -> dict[str, object]:
    return {
        "status": status,
        "failed_object_ids": [],
        "pending_object_ids": [],
        "message_code": None,
    }


def document_payload() -> dict[str, object]:
    return {
        "schema_version": "document-summary/0.1",
        "document_id": str(DOC_ID),
        "snapshot_id": str(SNAP_ID),
        "identity_session_id": str(IDENTITY_SESSION_ID),
        "internal_name": "Unnamed",
        "label": "Bracket fixture",
        "is_active": True,
        "object_count": 3,
        "is_modified": False,
        "recompute_status": recompute_payload(),
    }


def object_payload() -> dict[str, object]:
    return {
        "schema_version": "object-summary/0.1",
        "object_id": str(OBJ_A),
        "document_id": str(DOC_ID),
        "snapshot_id": str(SNAP_ID),
        "internal_name": "Pad",
        "label": "Main pad",
        "type_id": "PartDesign::Pad",
        "visibility": "visible",
        "has_shape": True,
        "status": "ok",
        "parent_ids": [str(OBJ_B)],
        "child_ids": [str(OBJ_C)],
        "dependency_ids": [str(OBJ_B)],
        "dependent_ids": [str(OBJ_C)],
        "property_categories": ["Data", "View"],
    }


def test_document_summary_is_strict_and_serializes_stably() -> None:
    summary = DocumentSummary.model_validate(document_payload())

    assert summary.document_id == DOC_ID
    assert summary.recompute_status.status == RecomputeStatus.CLEAN
    assert list(summary.model_dump(mode="json")) == [
        "schema_version",
        "document_id",
        "snapshot_id",
        "identity_session_id",
        "internal_name",
        "label",
        "is_active",
        "object_count",
        "is_modified",
        "recompute_status",
    ]
    assert summary.model_dump(mode="json") == document_payload()
    assert (
        summary.model_dump_json()
        == DocumentSummary.model_validate(summary.model_dump(mode="json")).model_dump_json()
    )


def test_document_summary_rejects_unknown_fields_blank_names_and_paths() -> None:
    payload = document_payload()
    payload["unexpected"] = True
    with pytest.raises(ProtocolValidationError):
        DocumentSummary.model_validate(payload)

    payload = document_payload()
    payload["freecad_name"] = payload.pop("internal_name")
    with pytest.raises(ProtocolValidationError):
        DocumentSummary.model_validate(payload)

    payload = document_payload()
    payload["label"] = "   "
    with pytest.raises(ProtocolValidationError):
        DocumentSummary.model_validate(payload)

    for unsafe_label in (
        r"C:\Users\USER\secret.FCStd",
        r"Imported from C:\Users\USER\secret.FCStd",
        "/home/user/private/model.FCStd",
        "/tmp",
        "/etc",
        "/var",
        "Imported from /tmp",
        "Imported from /tmp/secret.FCStd",
        "Imported from /etc/passwd",
        "Imported from /var/log/freecad.log",
        "Traceback (most recent call last): RuntimeError: boom",
        "RuntimeError: boom",
        "OPENCAD_BRIDGE_TOKEN=abc123",
        "Authorization: Bearer abc123",
    ):
        payload = document_payload()
        payload["label"] = unsafe_label
        with pytest.raises(ProtocolValidationError):
            DocumentSummary.model_validate(payload)


@pytest.mark.parametrize("character", ["\x00", "\x1b", "\n", "\r", "\t", "\u202e"])
def test_document_summary_rejects_control_and_bidi_characters(character: str) -> None:
    payload = document_payload()
    payload["label"] = f"Main{character}label"
    with pytest.raises(ProtocolValidationError):
        DocumentSummary.model_validate(payload)


def test_document_summary_allows_legitimate_unicode_and_slash_labels() -> None:
    payload = document_payload()
    payload["label"] = "Motor/Bracket Δ"

    assert DocumentSummary.model_validate(payload).label == "Motor/Bracket Δ"


def test_internal_names_and_categories_reject_embedded_absolute_posix_paths() -> None:
    for unsafe_name in ("Imported_/tmp", "Imported_/etc", "Imported_/var"):
        payload = document_payload()
        payload["internal_name"] = unsafe_name
        with pytest.raises(ProtocolValidationError):
            DocumentSummary.model_validate(payload)

    for unsafe_category in ("/tmp", "/var/private", "opencad_bridge_token_abc123"):
        payload = object_payload()
        payload["property_categories"] = ["Data", unsafe_category]
        with pytest.raises(ProtocolValidationError):
            ObjectSummary.model_validate(payload)


def test_document_summary_validates_object_count_as_document_total() -> None:
    payload = document_payload()
    payload["object_count"] = -1
    with pytest.raises(ProtocolValidationError):
        DocumentSummary.model_validate(payload)

    payload = document_payload()
    payload["object_count"] = 501
    assert DocumentSummary.model_validate(payload).object_count == 501

    payload = document_payload()
    payload["object_count"] = MAX_DOCUMENT_OBJECT_COUNT + 1
    with pytest.raises(ProtocolValidationError):
        DocumentSummary.model_validate(payload)

    payload = document_payload()
    payload["recompute_status"] = recompute_payload("maybe")
    with pytest.raises(ProtocolValidationError):
        DocumentSummary.model_validate(payload)


def test_object_summary_is_strict_immutable_and_snapshot_bound() -> None:
    summary = ObjectSummary.model_validate(object_payload())

    assert summary.status == ObjectStatus.OK
    assert summary.visibility == VisibilityStatus.VISIBLE
    assert summary.snapshot_id == SNAP_ID
    assert summary.parent_ids == (OBJ_B,)
    assert summary.property_categories == ("Data", "View")
    assert list(summary.model_dump(mode="json")) == [
        "schema_version",
        "object_id",
        "document_id",
        "snapshot_id",
        "internal_name",
        "label",
        "type_id",
        "visibility",
        "has_shape",
        "status",
        "parent_ids",
        "child_ids",
        "dependency_ids",
        "dependent_ids",
        "property_categories",
    ]
    with pytest.raises(FrozenInstanceError):
        summary.label = "new label"  # type: ignore[misc]


def test_object_summary_requires_snapshot_id_and_rejects_obsolete_wire_keys() -> None:
    payload = object_payload()
    del payload["snapshot_id"]
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)

    obsolete_key_values = {
        "freecad_name": "Pad",
        "is_visible": True,
        "inbound_dependency_ids": [],
        "outbound_dependency_ids": [],
    }
    for key, value in obsolete_key_values.items():
        payload = object_payload()
        payload[key] = value
        with pytest.raises(ProtocolValidationError):
            ObjectSummary.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "mystery"),
        ("visibility", "sometimes"),
        ("has_shape", "yes"),
        ("type_id", "<PartDesign::Pad object at 0x12345678>"),
        ("type_id", "Part Design Pad"),
        ("label", r"failed at C:\Users\USER\secret.FCStd"),
        ("label", "Main\x00pad"),
        ("label", "Traceback (most recent call last): RuntimeError: boom"),
        ("label", "OPENCAD_BRIDGE_TOKEN=abc123"),
        ("label", "Authorization: Bearer abc123"),
        ("internal_name", "RuntimeError: boom"),
        ("type_id", "PartDesign::Pad_token"),
    ],
)
def test_object_summary_rejects_invalid_scalar_fields(field: str, value: object) -> None:
    payload = object_payload()
    payload[field] = value
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)


def test_object_summary_rejects_duplicate_unsorted_and_self_relationship_ids() -> None:
    payload = object_payload()
    payload["parent_ids"] = [str(OBJ_B), str(OBJ_B)]
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)

    payload = object_payload()
    payload["child_ids"] = [str(OBJ_C), str(OBJ_B)]
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)

    payload = object_payload()
    payload["dependency_ids"] = [str(OBJ_A)]
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)


def test_object_summary_rejects_oversized_collections_and_property_categories() -> None:
    payload = object_payload()
    payload["parent_ids"] = [_object_id(index) for index in range(MAX_PARENT_IDS + 1)]
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)

    payload = object_payload()
    payload["property_categories"] = ["Data", "Secret"]
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)

    payload = object_payload()
    payload["property_categories"] = ["View", "Data"]
    with pytest.raises(ProtocolValidationError):
        ObjectSummary.model_validate(payload)


@pytest.mark.parametrize(
    "status",
    [
        RecomputeStatus.CLEAN.value,
        RecomputeStatus.PENDING.value,
        RecomputeStatus.FAILED.value,
        RecomputeStatus.UNKNOWN.value,
    ],
)
def test_recompute_summary_accepts_valid_statuses(status: str) -> None:
    payload = recompute_payload(status)
    if status == RecomputeStatus.PENDING.value:
        payload["pending_object_ids"] = [str(OBJ_A)]
    if status == RecomputeStatus.FAILED.value:
        payload["failed_object_ids"] = [str(OBJ_A)]
        payload["pending_object_ids"] = [str(OBJ_B)]
        payload["message_code"] = "RECOMPUTE_FAILED"

    assert RecomputeSummary.model_validate(payload).status.value == status


def test_recompute_summary_state_combinations_are_honest() -> None:
    payload = recompute_payload("clean")
    payload["failed_object_ids"] = [str(OBJ_A)]
    with pytest.raises(ProtocolValidationError):
        RecomputeSummary.model_validate(payload)

    payload = recompute_payload("pending")
    payload["failed_object_ids"] = [str(OBJ_A)]
    with pytest.raises(ProtocolValidationError):
        RecomputeSummary.model_validate(payload)

    payload = recompute_payload("unknown")
    payload["pending_object_ids"] = [str(OBJ_A)]
    with pytest.raises(ProtocolValidationError):
        RecomputeSummary.model_validate(payload)

    payload = recompute_payload("failed")
    assert RecomputeSummary.model_validate(payload).failed_object_ids == ()


def test_recompute_summary_rejects_invalid_id_state_duplicates_and_ordering() -> None:
    payload = recompute_payload("failed")
    payload["failed_object_ids"] = [str(OBJ_A), str(OBJ_A)]
    with pytest.raises(ProtocolValidationError):
        RecomputeSummary.model_validate(payload)

    payload = recompute_payload("pending")
    payload["pending_object_ids"] = [str(OBJ_B), str(OBJ_A)]
    with pytest.raises(ProtocolValidationError):
        RecomputeSummary.model_validate(payload)

    payload = recompute_payload("pending")
    payload["pending_object_ids"] = [
        _object_id(index) for index in range(MAX_RECOMPUTE_OBJECT_IDS + 1)
    ]
    with pytest.raises(ProtocolValidationError):
        RecomputeSummary.model_validate(payload)


def test_page_metadata_is_honest_about_no_cursor_pagination() -> None:
    page = PageMetadata.model_validate(
        {
            "limit": 10,
            "returned_count": 3,
            "pagination_supported": False,
            "next_cursor": None,
        }
    )

    assert page.next_cursor is None

    with pytest.raises(ProtocolValidationError):
        PageMetadata.model_validate(
            {
                "limit": 10,
                "returned_count": 3,
                "pagination_supported": False,
                "next_cursor": "cursor-1",
            }
        )


def test_truncation_metadata_validates_consistent_combinations() -> None:
    assert TruncationMetadata(False).model_dump(mode="json") == {
        "truncated": False,
        "object_limit_reached": False,
        "edge_limit_reached": False,
        "omitted_node_count": None,
        "omitted_edge_count": None,
    }
    truncated = TruncationMetadata(
        truncated=True,
        object_limit_reached=True,
        omitted_node_count=5,
    )
    assert truncated.truncated is True

    with pytest.raises(ProtocolValidationError):
        TruncationMetadata(truncated=True)
    with pytest.raises(ProtocolValidationError):
        TruncationMetadata(truncated=False, object_limit_reached=True)
    with pytest.raises(ProtocolValidationError):
        TruncationMetadata(truncated=True, omitted_edge_count=1)


def test_inspection_error_details_classify_retryability_and_use_message_codes() -> None:
    error = inspection_error(
        InspectionErrorCode.STALE_DOCUMENT_ID,
        "stale_document_id",
    )

    assert error.retryable is False
    assert error.model_dump(mode="json") == {
        "schema_version": "inspection-error/0.1",
        "code": "STALE_DOCUMENT_ID",
        "retryable": False,
        "message_code": "stale_document_id",
    }

    with pytest.raises(ProtocolValidationError):
        InspectionErrorDetails(
            code=InspectionErrorCode.STALE_DOCUMENT_ID,
            retryable=True,
            message_code="stale_document_id",
        )


@pytest.mark.parametrize(
    "message_code",
    [
        r"failed at C:\Users\USER\secret.FCStd",
        "/home/user/private/model.FCStd",
        "failed_at_/tmp/secret",
        "failed_at_/etc/passwd",
        "failed_at_/var/log_freecad",
        "Traceback (most recent call last):",
        "runtimeerror_boom",
        "object at 0x7FFDEADBEEF",
        "object_at_0x7FFDEADBEEF",
        "opencad_bridge_token_abc123",
        "api_key_missing",
        "authorization_bearer_abc123",
        "bad\x00code",
        "bad\x1bcode",
        "bad\ncode",
        "bad\rcode",
        "bad\tcode",
        "bad\u202ecode",
    ],
)
def test_inspection_error_details_reject_raw_or_sensitive_message_codes(
    message_code: str,
) -> None:
    with pytest.raises(ProtocolValidationError):
        inspection_error(InspectionErrorCode.FREECAD_INSPECTION_FAILED, message_code)


@pytest.mark.parametrize(
    ("code", "retryable"),
    [
        (InspectionErrorCode.NO_ACTIVE_DOCUMENT, True),
        (InspectionErrorCode.DOCUMENT_NOT_FOUND, False),
        (InspectionErrorCode.DOCUMENT_CLOSED, False),
        (InspectionErrorCode.OBJECT_NOT_FOUND, False),
        (InspectionErrorCode.STALE_DOCUMENT_ID, False),
        (InspectionErrorCode.STALE_OBJECT_ID, False),
        (InspectionErrorCode.STALE_SNAPSHOT_ID, False),
        (InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED, False),
        (InspectionErrorCode.FREECAD_INSPECTION_FAILED, False),
    ],
)
def test_every_inspection_error_code_has_deliberate_retryability(
    code: InspectionErrorCode,
    retryable: bool,
) -> None:
    error = inspection_error(code)

    assert error.retryable is retryable


def test_inspection_result_envelope_enforces_success_error_exclusivity() -> None:
    success = InspectionResultEnvelope.model_validate(
        {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": "request-1",
            "ok": True,
            "result": document_payload(),
            "error": None,
        }
    )
    failure = InspectionResultEnvelope.model_validate(
        {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": "request-2",
            "ok": False,
            "result": None,
            "error": inspection_error(
                InspectionErrorCode.NO_ACTIVE_DOCUMENT,
                "no_active_document",
            ).model_dump(mode="json"),
        }
    )

    assert success.ok is True
    assert failure.error is not None
    assert failure.error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT

    invalid = success.model_dump(mode="json")
    invalid["error"] = inspection_error(
        InspectionErrorCode.NO_ACTIVE_DOCUMENT,
        "no_active_document",
    ).model_dump(mode="json")
    with pytest.raises(ProtocolValidationError):
        InspectionResultEnvelope.model_validate(invalid)


def test_inspection_result_envelope_does_not_retain_mutable_result_reference() -> None:
    result = document_payload()
    success = InspectionResultEnvelope.model_validate(
        {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": "request-1",
            "ok": True,
            "result": result,
            "error": None,
        }
    )

    result["document_id"] = str(DocumentSessionId(_document_id(2)))
    result["label"] = "Changed"

    assert success.model_dump(mode="json")["result"] == document_payload()


def test_inspection_result_envelope_rejects_arbitrary_success_dicts() -> None:
    with pytest.raises(ProtocolValidationError):
        InspectionResultEnvelope.model_validate(
            {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": "request-1",
                "ok": True,
                "result": {
                    "message": "Traceback (most recent call last):",
                    "token": "abc",
                    "path": r"C:\Users\USER\secret.FCStd",
                },
                "error": None,
            }
        )


def test_inspection_result_envelope_serializes_known_results_canonically() -> None:
    first = document_payload()
    second = dict(reversed(list(first.items())))

    first_envelope = InspectionResultEnvelope.model_validate(
        {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": "request-1",
            "ok": True,
            "result": first,
            "error": None,
        }
    )
    second_envelope = InspectionResultEnvelope.model_validate(
        {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": "request-1",
            "ok": True,
            "result": second,
            "error": None,
        }
    )

    assert first_envelope.model_dump_json() == second_envelope.model_dump_json()


def test_serialized_schema_payloads_do_not_contain_repr_or_memory_addresses() -> None:
    payload = ObjectSummary.model_validate(object_payload()).model_dump(mode="json")
    serialized = json.dumps(payload, sort_keys=True)

    assert " object at 0x" not in serialized
    assert "0x" not in serialized
