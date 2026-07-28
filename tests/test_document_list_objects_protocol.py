from __future__ import annotations

import json

import pytest
from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.inspection import (
    ObjectStatus,
    ObjectSummary,
    PageMetadata,
    TruncationMetadata,
    VisibilityStatus,
)
from opencad_protocol.inspection_errors import InspectionResultEnvelope
from opencad_protocol.limits import MAX_OBJECTS_PER_RESPONSE
from opencad_protocol.object_listing import (
    DOCUMENT_LIST_OBJECTS_METHOD,
    DocumentListObjectsRequest,
    ObjectSummaryCollection,
)
from opencad_protocol.validation import ProtocolValidationError


def _id(prefix: str, value: int) -> str:
    return f"{prefix}{value:022d}"


def _object(
    index: int = 1,
    *,
    document_id: str | None = None,
    snapshot_id: str | None = None,
) -> ObjectSummary:
    return ObjectSummary(
        object_id=ObjectSessionId(_id("obj_", index)),
        document_id=DocumentSessionId(document_id or _id("doc_", 1)),
        snapshot_id=InspectionSnapshotId(snapshot_id or _id("snap_", 1)),
        internal_name=f"Object{index}",
        label=f"Object {index}",
        type_id="Part::Feature",
        visibility=VisibilityStatus.VISIBLE,
        has_shape=None,
        status=ObjectStatus.UNKNOWN,
    )


def _collection(
    *,
    total: int = 1,
    objects: tuple[ObjectSummary, ...] | None = None,
) -> ObjectSummaryCollection:
    summaries = objects if objects is not None else ((_object(),) if total else ())
    omitted = total - len(summaries)
    return ObjectSummaryCollection(
        document_id=DocumentSessionId(_id("doc_", 1)),
        snapshot_id=InspectionSnapshotId(_id("snap_", 1)),
        identity_session_id=IdentitySessionId(_id("ids_", 1)),
        total_object_count=total,
        objects=summaries,
        page=PageMetadata(
            limit=MAX_OBJECTS_PER_RESPONSE,
            returned_count=len(summaries),
            pagination_supported=False,
            next_cursor=None,
        ),
        truncation=TruncationMetadata(
            truncated=omitted > 0,
            object_limit_reached=omitted > 0,
            edge_limit_reached=False,
            omitted_node_count=omitted if omitted else None,
            omitted_edge_count=None,
        ),
    )


@pytest.mark.parametrize(
    "payload",
    [None, [], "", 0, False, {"cursor": "x"}],
)
def test_request_accepts_only_exact_empty_object(payload: object) -> None:
    assert DOCUMENT_LIST_OBJECTS_METHOD == "document.list_objects"
    if payload == {}:
        assert DocumentListObjectsRequest.model_validate(payload).model_dump() == {}
    else:
        with pytest.raises(ProtocolValidationError):
            DocumentListObjectsRequest.model_validate(payload)


def test_request_accepts_empty_object() -> None:
    assert DocumentListObjectsRequest.model_validate({}).model_dump() == {}


def test_collection_has_exact_canonical_field_order_and_top_level_envelope() -> None:
    collection = _collection()
    assert list(collection.model_dump()) == [
        "schema_version",
        "document_id",
        "snapshot_id",
        "identity_session_id",
        "total_object_count",
        "objects",
        "page",
        "truncation",
        "ordering",
        "relationship_scope",
    ]
    envelope = InspectionResultEnvelope(
        request_id="objects-1",
        ok=True,
        result=collection.model_dump(mode="json"),
        error=None,
    )
    parsed = InspectionResultEnvelope.model_validate(json.loads(envelope.model_dump_json()))
    assert ObjectSummaryCollection.model_validate(parsed.result) == collection


def test_empty_and_truncated_collection_arithmetic_is_strict() -> None:
    assert _collection(total=0).objects == ()
    truncated = _collection(total=4, objects=(_object(),))
    assert truncated.truncation.omitted_node_count == 3
    payload = truncated.model_dump(mode="json")
    payload["truncation"]["omitted_node_count"] = 2
    with pytest.raises(ProtocolValidationError):
        ObjectSummaryCollection.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("has_shape", True),
        ("status", "ok"),
        ("property_categories", ["Data"]),
        ("parent_ids", [_id("obj_", 2)]),
        ("child_ids", [_id("obj_", 2)]),
        ("dependency_ids", [_id("obj_", 2)]),
        ("dependent_ids", [_id("obj_", 2)]),
    ],
)
def test_collection_restricts_nested_summary_honesty_fields(
    field: str,
    value: object,
) -> None:
    payload = _collection().model_dump(mode="json")
    payload["objects"][0][field] = value
    with pytest.raises(ProtocolValidationError):
        ObjectSummaryCollection.model_validate(payload)


def test_standalone_object_summary_remains_frozen_and_not_narrowed() -> None:
    payload = _object().model_dump(mode="json")
    payload["has_shape"] = True
    payload["status"] = "ok"
    payload["property_categories"] = ["Data"]
    assert ObjectSummary.model_validate(payload).has_shape is True


def test_collection_rejects_mixed_identity_duplicate_ids_and_unknown_fields() -> None:
    first = _object(1)
    duplicate = _object(1)
    with pytest.raises(ProtocolValidationError):
        _collection(total=2, objects=(first, duplicate))

    wrong_document = _object(2, document_id=_id("doc_", 2))
    with pytest.raises(ProtocolValidationError):
        _collection(total=2, objects=(first, wrong_document))

    payload = _collection().model_dump(mode="json")
    payload["unexpected"] = True
    with pytest.raises(ProtocolValidationError):
        ObjectSummaryCollection.model_validate(payload)
