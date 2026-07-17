from __future__ import annotations

import json
from enum import Enum

import pytest
from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.validation import ProtocolValidationError

DOC_RAW = "doc_A123456789012345678901"
OBJ_RAW = "obj_B123456789012345678901"
SNAP_RAW = "snap_C123456789012345678901"
IDS_RAW = "ids_D123456789012345678901"


class _NotString(Enum):
    VALUE = "doc_A123456789012345678901"


def test_valid_session_scoped_ids_use_fixed_generated_token_grammar() -> None:
    document_id = DocumentSessionId(DOC_RAW)
    object_id = ObjectSessionId(OBJ_RAW)
    snapshot_id = InspectionSnapshotId(SNAP_RAW)
    identity_session_id = IdentitySessionId(IDS_RAW)

    assert str(document_id) == DOC_RAW
    assert str(object_id) == OBJ_RAW
    assert str(snapshot_id) == SNAP_RAW
    assert str(identity_session_id) == IDS_RAW
    assert DocumentSessionId("doc_A123456789012345678901") != DocumentSessionId(
        "doc_a123456789012345678901"
    )


@pytest.mark.parametrize(
    "raw_id",
    [
        "",
        "   ",
        "doc_short",
        "obj_B123456789012345678901",
        "doc_has space00000000000000",
        "doc_bangla00000000000000",
        "doc_" + ("a" * 21),
        "doc_" + ("a" * 23),
        "doc_0xABCDEF12000000000000",
        "doc_Face3",
        "doc_Edge7",
        "doc_{550e8400-e29b-41d4-a716-446655440000}",
        "doc_Document",
    ],
)
def test_document_id_rejects_non_generated_or_malformed_values(raw_id: str) -> None:
    with pytest.raises(ProtocolValidationError):
        DocumentSessionId(raw_id)


@pytest.mark.parametrize(
    "payload",
    [
        True,
        123,
        b"doc_A123456789012345678901",
        _NotString.VALUE,
        object(),
    ],
)
def test_model_validate_rejects_non_string_inputs(payload: object) -> None:
    with pytest.raises(ProtocolValidationError):
        DocumentSessionId.model_validate(payload)


@pytest.mark.parametrize(
    ("factory", "raw_id"),
    [
        (DocumentSessionId, "obj_B123456789012345678901"),
        (ObjectSessionId, "snap_C123456789012345678901"),
        (InspectionSnapshotId, "doc_A123456789012345678901"),
        (IdentitySessionId, "doc_A123456789012345678901"),
    ],
)
def test_prefix_type_mismatch_is_rejected(factory: object, raw_id: str) -> None:
    with pytest.raises(ProtocolValidationError):
        factory(raw_id)  # type: ignore[operator]


@pytest.mark.parametrize(
    "raw_id",
    [
        "obj_Fusion",
        "obj_Body",
        "obj_Sketch",
        "obj_Pad",
        "Fusion",
        "Body",
        "Sketch",
        "Pad",
        "Face3",
        "Edge7",
        "obj_Fusion00",
        "obj_Face3000",
        "obj_Edge7000",
        "obj_বাংলা12345678901234567",
    ],
)
def test_object_id_rejects_raw_freecad_or_topology_names(raw_id: str) -> None:
    with pytest.raises(ProtocolValidationError):
        ObjectSessionId(raw_id)


def test_model_validate_and_json_validate_accept_existing_id_instances() -> None:
    document_id = DocumentSessionId(DOC_RAW)

    assert DocumentSessionId.model_validate(document_id) is document_id
    assert DocumentSessionId.model_validate(DOC_RAW) == document_id
    assert DocumentSessionId.model_validate_json(json.dumps(DOC_RAW)) == document_id
    assert document_id.model_dump(mode="json") == DOC_RAW


@pytest.mark.parametrize("payload", ["{}", "123", json.dumps({"value": DOC_RAW})])
def test_model_validate_json_rejects_non_string_json(payload: str) -> None:
    with pytest.raises(ProtocolValidationError):
        DocumentSessionId.model_validate_json(payload)
