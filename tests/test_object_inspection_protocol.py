from __future__ import annotations

import math
from dataclasses import replace

import pytest
from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.inspection_errors import InspectionResultEnvelope
from opencad_protocol.object_inspection import (
    OBJECT_INSPECT_METHOD,
    BooleanPropertyValue,
    ObjectInspectionCapability,
    ObjectInspectRequest,
    QuantityPropertyValue,
    TargetedObjectInspection,
    TypedPropertyEntry,
)
from opencad_protocol.validation import ProtocolValidationError
from OpenCADBridge.bridge_server import _dispatched_params_are_valid
from OpenCADBridge.response_encoding import encode_response_line

OBJ = "obj_AAAAAAAAAAAAAAAAAAAAAA"
DOC = "doc_BBBBBBBBBBBBBBBBBBBBBB"
SNAP = "snap_CCCCCCCCCCCCCCCCCCCCCC"
IDS = "ids_DDDDDDDDDDDDDDDDDDDDDD"


def test_object_inspect_request_is_exact_and_typed() -> None:
    request = ObjectInspectRequest.model_validate({"object_id": OBJ})
    assert OBJECT_INSPECT_METHOD == "object.inspect"
    assert request.object_id == ObjectSessionId.model_validate(OBJ)
    assert request.model_dump(mode="json") == {"object_id": OBJ}
    assert _dispatched_params_are_valid(
        OBJECT_INSPECT_METHOD,
        {"params": {"object_id": OBJ}},
    )
    assert not _dispatched_params_are_valid(
        OBJECT_INSPECT_METHOD,
        {"params": {"object_id": OBJ, "property": "Length"}},
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"object_id": None},
        {"object_id": 1},
        {"object_id": {}},
        {"object_id": "Box"},
        {"object_id": OBJ, "property": "Length"},
    ],
)
def test_object_inspect_request_rejects_invalid_payload(payload: object) -> None:
    with pytest.raises(ProtocolValidationError):
        ObjectInspectRequest.model_validate(payload)


def _box_result() -> TargetedObjectInspection:
    return TargetedObjectInspection(
        document_id=DocumentSessionId.model_validate(DOC),
        object_id=ObjectSessionId.model_validate(OBJ),
        snapshot_id=InspectionSnapshotId.model_validate(SNAP),
        identity_session_id=IdentitySessionId.model_validate(IDS),
        internal_name="Box",
        label="Fixture Box",
        type_id="Part::Box",
        capability=ObjectInspectionCapability(
            classification="curated_properties",
            supported_groups=("dimensions",),
            property_count=3,
        ),
        properties=(
            TypedPropertyEntry(
                property_id="height",
                label="Height",
                group="dimensions",
                value=QuantityPropertyValue(number=30.0, unit="mm", display="30 mm"),
            ),
            TypedPropertyEntry(
                property_id="length",
                label="Length",
                group="dimensions",
                value=QuantityPropertyValue(number=10.0, unit="mm", display="10 mm"),
            ),
            TypedPropertyEntry(
                property_id="width",
                label="Width",
                group="dimensions",
                value=QuantityPropertyValue(number=20.0, unit="mm", display="20 mm"),
            ),
        ),
    )


def test_targeted_result_round_trip_is_closed_and_canonical() -> None:
    result = _box_result()
    dumped = result.model_dump(mode="json")
    assert dumped["schema_version"] == "targeted-object-inspection/0.1"
    assert dumped["complete"] is True
    assert dumped["truncated"] is False
    assert [item["property_id"] for item in dumped["properties"]] == [
        "height",
        "length",
        "width",
    ]
    assert TargetedObjectInspection.model_validate(dumped) == result


def test_boolean_and_quantity_variants_reject_type_confusion_and_bad_numbers() -> None:
    assert BooleanPropertyValue(value=True).model_dump(mode="json") == {
        "kind": "boolean",
        "value": True,
    }
    with pytest.raises(ProtocolValidationError):
        BooleanPropertyValue.model_validate({"kind": "boolean", "value": 1})
    for number in (math.nan, math.inf, -math.inf, -1.0, 1_000_000_001.0):
        with pytest.raises(ProtocolValidationError):
            QuantityPropertyValue(number=number, unit="mm", display="invalid")
    with pytest.raises(ProtocolValidationError):
        QuantityPropertyValue.model_validate(
            {"kind": "quantity", "number": 10.0, "unit": "cm", "display": "10 cm"}
        )


def test_result_rejects_unsorted_properties_and_capability_mismatch() -> None:
    result = _box_result().model_dump(mode="json")
    result["properties"] = list(reversed(result["properties"]))
    with pytest.raises(ProtocolValidationError):
        TargetedObjectInspection.model_validate(result)

    result = _box_result().model_dump(mode="json")
    result["capability"]["property_count"] = 2
    with pytest.raises(ProtocolValidationError):
        TargetedObjectInspection.model_validate(result)


def test_metadata_only_result_has_no_properties_or_groups() -> None:
    result = TargetedObjectInspection(
        document_id=DocumentSessionId.model_validate(DOC),
        object_id=ObjectSessionId.model_validate(OBJ),
        snapshot_id=InspectionSnapshotId.model_validate(SNAP),
        identity_session_id=IdentitySessionId.model_validate(IDS),
        internal_name="Body",
        label="Body",
        type_id="PartDesign::Body",
        capability=ObjectInspectionCapability(
            classification="metadata_only",
            supported_groups=(),
            property_count=0,
        ),
        properties=(),
    )
    assert result.capability.write_enabled is False
    assert result.properties == ()


def test_maximum_native_targeted_bridge_line_is_honestly_below_ceiling() -> None:
    result = replace(
        _box_result(),
        internal_name="N" * 128,
        label="L" * 256,
        properties=tuple(
            replace(
                entry,
                value=QuantityPropertyValue(
                    number=1_000_000_000.0,
                    unit="mm",
                    display="1000000000 mm",
                ),
            )
            for entry in _box_result().properties
        ),
    )
    envelope = InspectionResultEnvelope(
        request_id="r" * 128,
        ok=True,
        result=result.model_dump(mode="json"),
        error=None,
    )

    encoded = encode_response_line(envelope)
    assert len(encoded) < 65_536
    assert encoded.endswith(b"\n")
