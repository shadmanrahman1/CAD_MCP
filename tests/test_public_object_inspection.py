from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

from opencad_freecad_adapter import BridgeClient, BridgeInspectionResult
from opencad_mcp.public_contract import (
    CapabilitiesInput,
    InspectObjectData,
    InspectObjectInput,
    InspectObjectToolResult,
    PublicErrorCode,
    PublicObjectInspectionCapability,
    PublicQuantityPropertyValue,
    PublicTypedPropertyEntry,
)
from opencad_mcp.server import inspect_object_public_tool
from opencad_mcp.tools.public_readonly import (
    ReadOnlyPublicService,
    _encode_public_structured_result,
    _public_structured_result_within_limit,
)
from opencad_protocol.handshake import ConnectedConnectionStatus
from opencad_protocol.identity import (
    DocumentSessionId,
    IdentitySessionId,
    InspectionSnapshotId,
    ObjectSessionId,
)
from opencad_protocol.object_inspection import (
    ObjectInspectionCapability,
    QuantityPropertyValue,
    TargetedObjectInspection,
    TypedPropertyEntry,
)

NOW = datetime(2026, 8, 15, tzinfo=UTC)
OBJECT_ID = "obj_AAAAAAAAAAAAAAAAAAAAAA"


def _status(*, targeted: bool = True) -> ConnectedConnectionStatus:
    capabilities = ["health", "document_read"]
    if targeted:
        capabilities.append("targeted_object_inspection")
    return ConnectedConnectionStatus(
        bridge_version="0.1.0",
        freecad_version="1.1.1",
        python_version="3.11.14",
        occt_version="7.8.1",
        session_id="session",
        capabilities=tuple(capabilities),
        latency_ms=1,
    )


def _inspection() -> TargetedObjectInspection:
    return TargetedObjectInspection(
        document_id=DocumentSessionId("doc_BBBBBBBBBBBBBBBBBBBBBB"),
        object_id=ObjectSessionId(OBJECT_ID),
        snapshot_id=InspectionSnapshotId("snap_CCCCCCCCCCCCCCCCCCCCCC"),
        identity_session_id=IdentitySessionId("ids_DDDDDDDDDDDDDDDDDDDDDD"),
        internal_name="Box",
        label="Fixture Box",
        type_id="Part::Box",
        capability=ObjectInspectionCapability(
            classification="curated_properties",
            supported_groups=("dimensions",),
            property_count=1,
        ),
        properties=(
            TypedPropertyEntry(
                property_id="length",
                label="Length",
                group="dimensions",
                value=QuantityPropertyValue(number=10.0, unit="mm", display="10 mm"),
            ),
        ),
    )


class _Client:
    def __init__(self, *, targeted: bool = True) -> None:
        self.status = _status(targeted=targeted)
        self.inspect_calls = 0

    def get_connection_status(self, *, request_id: str) -> ConnectedConnectionStatus:
        return self.status

    def inspect_object(self, *, object_id: object, request_id: str):
        self.inspect_calls += 1
        assert str(object_id) == OBJECT_ID
        return BridgeInspectionResult(request_id=request_id, value=_inspection())


def _service(client: _Client) -> ReadOnlyPublicService:
    return ReadOnlyPublicService(
        cast(BridgeClient, client),
        cursor_key=b"cursor-key",
        now=lambda: NOW,
    )


def test_public_inspection_converts_wire_string_and_returns_exact_08_shape() -> None:
    client = _Client()
    result = _service(client).inspect_object(
        "request-1",
        InspectObjectInput(object_ref=OBJECT_ID),
    )

    assert result.ok is True
    assert result.schema_version == "cadforge.tool-result/0.8"
    assert result.data is not None
    assert result.data.object_ref == OBJECT_ID
    assert result.data.properties[0].value.kind == "quantity"
    assert client.inspect_calls == 1


def test_old_same_version_bridge_keeps_legacy_tools_but_blocks_inspection() -> None:
    client = _Client(targeted=False)
    service = _service(client)

    capabilities = service.capabilities("caps", CapabilitiesInput())
    result = service.inspect_object("inspect", InspectObjectInput(object_ref=OBJECT_ID))

    assert capabilities.data is not None
    availability = {item.name: item.available for item in capabilities.data.tools}
    assert availability["cadforge_active_document"] is True
    assert availability["cadforge_inspect_object"] is False
    assert capabilities.data.targeted_inspection_compatible is False
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == PublicErrorCode.OPERATION_UNAVAILABLE
    assert result.error.schema_version == "cadforge.error/0.8"
    assert client.inspect_calls == 0


def test_public_input_is_exact_string_and_rejection_does_not_dispatch() -> None:
    client = _Client()
    result = inspect_object_public_tool(
        {"object_ref": {"value": OBJECT_ID}, "property": "Length"},
        request_id="invalid",
        service=_service(client),
    )

    assert result.ok is False
    assert result.error is not None
    assert result.error.code == PublicErrorCode.INVALID_REQUEST
    assert result.error.schema_version == "cadforge.error/0.8"
    assert client.inspect_calls == 0


def test_maximum_native_targeted_result_is_below_public_ceiling() -> None:
    properties = tuple(
        PublicTypedPropertyEntry(
            property_id=property_id,
            label=label,
            group="dimensions",
            value=PublicQuantityPropertyValue(
                kind="quantity",
                number=1_000_000_000.0,
                unit="mm",
                display="1000000000 mm",
            ),
            source="freecad_property",
            confidence="reported",
            editable=False,
        )
        for property_id, label in (
            ("height", "Height"),
            ("length", "Length"),
            ("width", "Width"),
        )
    )
    result = InspectObjectToolResult(
        request_id="r" * 128,
        generated_at=NOW,
        ok=True,
        data=InspectObjectData(
            document_ref="doc_BBBBBBBBBBBBBBBBBBBBBB",
            object_ref=OBJECT_ID,
            snapshot_ref="snap_CCCCCCCCCCCCCCCCCCCCCC",
            identity_session_ref="ids_DDDDDDDDDDDDDDDDDDDDDD",
            internal_name="N" * 128,
            label="L" * 256,
            type_id="Part::Box",
            capability=PublicObjectInspectionCapability(
                classification="curated_properties",
                cost="low",
                supported_groups=("dimensions",),
                property_count=3,
                write_enabled=False,
            ),
            properties=properties,
            omissions=(),
            complete=True,
            truncated=False,
            ordering="property_id_ascending",
            inspection_scope="curated_type_registry",
        ),
    )

    encoded = _encode_public_structured_result(result.model_dump(mode="json", by_alias=True))
    assert len(encoded) < 65_536


def test_public_structured_result_encoder_has_exact_newline_free_boundary() -> None:
    base = len(_encode_public_structured_result({"pad": ""}))
    exact = _encode_public_structured_result({"pad": "x" * (65_536 - base)})
    oversized = _encode_public_structured_result({"pad": "x" * (65_537 - base)})

    assert len(exact) == 65_536
    assert len(oversized) == 65_537
    assert not exact.endswith(b"\n")
    assert _public_structured_result_within_limit({"pad": "x" * (65_536 - base)})
    assert not _public_structured_result_within_limit({"pad": "x" * (65_537 - base)})
