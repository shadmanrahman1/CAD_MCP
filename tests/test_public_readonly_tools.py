from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast

import pytest
from opencad_freecad_adapter import BridgeClient, BridgeInspectionResult
from opencad_mcp.public_contract import (
    ActiveDocumentInput,
    CapabilitiesInput,
    DependenciesInput,
    HealthInput,
    ListObjectsInput,
    PublicErrorCode,
)
from opencad_mcp.tools.public_readonly import ReadOnlyPublicService
from opencad_protocol.dependency_graph import (
    DependencyEdge,
    DependencyGraphSummary,
    DependencyNode,
)
from opencad_protocol.dispatcher import DispatcherProbeResult
from opencad_protocol.errors import BridgeErrorCode, ErrorDetails
from opencad_protocol.handshake import ConnectedConnectionStatus, DisconnectedConnectionStatus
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
from opencad_protocol.inspection_errors import InspectionErrorCode, InspectionErrorDetails
from opencad_protocol.limits import MAX_GRAPH_NODES, MAX_OBJECTS_PER_RESPONSE
from opencad_protocol.object_listing import ObjectSummaryCollection


def _id(prefix: str, value: int) -> str:
    return f"{prefix}{value:022d}"


NOW = datetime(2026, 8, 1, 12, 0, tzinfo=UTC)
DOC_ID = DocumentSessionId(_id("doc_", 1))
SNAP_ID = InspectionSnapshotId(_id("snap_", 1))
IDENTITY_ID = IdentitySessionId(_id("ids_", 1))


def _connected(
    *,
    freecad: str = "1.1.1",
    targeted: bool = True,
) -> ConnectedConnectionStatus:
    capabilities = ["health", "document_read"]
    if targeted:
        capabilities.append("targeted_object_inspection")
    return ConnectedConnectionStatus(
        bridge_version="0.1.0",
        freecad_version=freecad,
        python_version="3.11.14",
        occt_version="7.8.1",
        session_id="session",
        capabilities=tuple(capabilities),
        latency_ms=1,
    )


def _document() -> DocumentSummary:
    return DocumentSummary(
        document_id=DOC_ID,
        snapshot_id=SNAP_ID,
        identity_session_id=IDENTITY_ID,
        internal_name="Fixture",
        label="Fixture label",
        is_active=True,
        object_count=3,
        is_modified=False,
        recompute_status=RecomputeSummary(
            status=RecomputeStatus.CLEAN,
            failed_object_ids=(),
            pending_object_ids=(),
            message_code=None,
        ),
    )


def _object(index: int) -> ObjectSummary:
    return ObjectSummary(
        object_id=ObjectSessionId(_id("obj_", index)),
        document_id=DOC_ID,
        snapshot_id=SNAP_ID,
        internal_name=f"Object{index}",
        label=f"Object {index}",
        type_id="Part::Feature",
        visibility=VisibilityStatus.VISIBLE,
        has_shape=None,
        status=ObjectStatus.UNKNOWN,
    )


def _collection(*, label_suffix: str = "") -> ObjectSummaryCollection:
    objects = tuple(_object(index) for index in (3, 1, 2))
    if label_suffix:
        changed = objects[0].model_dump(mode="json")
        changed["label"] += label_suffix
        objects = (ObjectSummary.model_validate(changed), *objects[1:])
    return ObjectSummaryCollection(
        document_id=DOC_ID,
        snapshot_id=SNAP_ID,
        identity_session_id=IDENTITY_ID,
        total_object_count=3,
        objects=objects,
        page=PageMetadata(limit=MAX_OBJECTS_PER_RESPONSE, returned_count=3),
        truncation=TruncationMetadata(truncated=False),
    )


def _graph() -> DependencyGraphSummary:
    nodes = tuple(
        DependencyNode(
            object_id=ObjectSessionId(_id("obj_", index)),
            document_id=DOC_ID,
            label=f"Node {index}",
            type_id="Part::Feature",
        )
        for index in (1, 2, 3)
    )
    return DependencyGraphSummary(
        document_id=DOC_ID,
        snapshot_id=SNAP_ID,
        nodes=nodes,
        edges=(
            DependencyEdge(nodes[1].object_id, nodes[0].object_id),
            DependencyEdge(nodes[2].object_id, nodes[1].object_id),
        ),
        page=PageMetadata(limit=MAX_GRAPH_NODES, returned_count=3),
        truncation=TruncationMetadata(truncated=False),
    )


class _FakeClient:
    status: ConnectedConnectionStatus | DisconnectedConnectionStatus = _connected()
    collection = _collection()

    def get_connection_status(self, *, request_id: str):
        return self.status

    def probe_dispatcher(self, *, request_id: str) -> DispatcherProbeResult:
        return DispatcherProbeResult(
            request_id=request_id,
            dispatcher_status="ready",
            executed_on_gui_thread=True,
            caller_was_gui_thread=False,
            dispatcher_protocol_version="dispatcher/0.1",
            freecad_version="1.1.1",
            python_version="3.11.14",
            pyside_version="6.8.3",
            qt_version="6.8.3",
        )

    def get_active_document(self, *, request_id: str):
        return BridgeInspectionResult(request_id=request_id, value=_document())

    def list_objects(self, *, request_id: str):
        return BridgeInspectionResult(request_id=request_id, value=self.collection)

    def get_dependency_graph(self, *, request_id: str):
        return BridgeInspectionResult(request_id=request_id, value=_graph())


class _RecordingClient(_FakeClient):
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get_connection_status(self, *, request_id: str):
        self.calls.append("bridge.handshake")
        return super().get_connection_status(request_id=request_id)

    def probe_dispatcher(self, *, request_id: str) -> DispatcherProbeResult:
        self.calls.append("dispatcher.probe")
        return super().probe_dispatcher(request_id=request_id)

    def get_active_document(self, *, request_id: str):
        self.calls.append("document.get_active")
        return super().get_active_document(request_id=request_id)

    def list_objects(self, *, request_id: str):
        self.calls.append("document.list_objects")
        return super().list_objects(request_id=request_id)

    def get_dependency_graph(self, *, request_id: str):
        self.calls.append("document.get_dependency_graph")
        return super().get_dependency_graph(request_id=request_id)


def _service(client: _FakeClient | None = None) -> ReadOnlyPublicService:
    return ReadOnlyPublicService(
        cast(BridgeClient, client or _FakeClient()),
        cursor_key=b"test-only-cursor-key",
        now=lambda: NOW,
    )


def test_health_and_capabilities_are_layered_and_read_only() -> None:
    service = _service()
    health = service.health("req_health", HealthInput())
    capabilities = service.capabilities("req_caps", CapabilitiesInput())

    assert health.ok is True
    assert health.data is not None
    assert health.data.overall == "healthy"
    assert tuple(layer.name for layer in health.data.layers) == (
        "mcp_server",
        "bridge_connectivity",
        "bridge_authentication",
        "protocol_compatibility",
        "freecad_runtime",
        "gui_dispatcher",
        "active_document",
        "package_bridge_alignment",
    )
    assert capabilities.data is not None
    assert capabilities.data.safety_mode == "read_only"
    assert capabilities.data.write_enabled is False
    assert capabilities.data.arbitrary_python_enabled is False
    assert all(tool.read_only for tool in capabilities.data.tools)


def test_health_degrades_alignment_for_old_same_version_bridge() -> None:
    client = _FakeClient()
    client.status = _connected(targeted=False)

    health = _service(client).health("req_old_bridge", HealthInput())

    assert health.data is not None
    assert health.data.overall == "degraded"
    alignment = next(
        layer for layer in health.data.layers if layer.name == "package_bridge_alignment"
    )
    assert alignment.status == "degraded"
    assert alignment.remediation == "Restart FreeCAD with the CADForge 0.8 add-on."


def test_all_public_tools_use_only_typed_reads_and_preserve_fake_state() -> None:
    client = _RecordingClient()
    before = client.collection.model_dump_json()
    service = _service(client)

    service.health("req_health_spy", HealthInput())
    service.capabilities("req_caps_spy", CapabilitiesInput())
    service.active_document("req_document_spy", ActiveDocumentInput())
    service.list_objects("req_list_spy", ListObjectsInput())
    service.dependencies("req_graph_spy", DependenciesInput())

    assert set(client.calls) == {
        "bridge.handshake",
        "dispatcher.probe",
        "document.get_active",
        "document.list_objects",
        "document.get_dependency_graph",
    }
    assert client.collection.model_dump_json() == before


def test_active_document_can_omit_count_without_mutation() -> None:
    result = _service().active_document(
        "req_document",
        ActiveDocumentInput(include_counts=False),
    )
    assert result.ok is True
    assert result.data is not None
    assert result.data.document_ref == str(DOC_ID)
    assert result.data.object_count is None
    assert result.data.recompute.status == "clean"


def test_object_pagination_is_stable_signed_and_stale_aware() -> None:
    client = _FakeClient()
    service = _service(client)
    first = service.list_objects("req_page_1", ListObjectsInput(limit=2))
    assert first.ok is True
    assert first.data is not None
    assert tuple(item.internal_name for item in first.data.objects) == ("Object1", "Object2")
    assert first.next_cursor is not None
    assert first.truncated is True

    second = service.list_objects(
        "req_page_2",
        ListObjectsInput(limit=2, cursor=first.next_cursor),
    )
    assert second.ok is True
    assert second.data is not None
    assert tuple(item.internal_name for item in second.data.objects) == ("Object3",)
    assert second.next_cursor is None

    forged = first.next_cursor[:-1] + ("A" if first.next_cursor[-1] != "A" else "B")
    invalid = service.list_objects(
        "req_forged",
        ListObjectsInput(limit=2, cursor=forged),
    )
    assert invalid.error is not None
    assert invalid.error.code == PublicErrorCode.INVALID_CURSOR

    client.collection = _collection(label_suffix=" changed")
    stale = service.list_objects(
        "req_stale",
        ListObjectsInput(limit=2, cursor=first.next_cursor),
    )
    assert stale.error is not None
    assert stale.error.code == PublicErrorCode.STALE_CURSOR


def test_dependency_graph_reports_direct_semantics_and_exact_omissions() -> None:
    result = _service().dependencies(
        "req_graph",
        DependenciesInput(max_nodes=2, max_edges=1),
    )
    assert result.ok is True
    assert result.data is not None
    assert result.truncated is True
    assert result.data.omitted_node_count == 1
    assert result.data.omitted_edge_count == 1
    assert result.data.edge_direction == "dependent_to_dependency"
    assert result.data.interpretation.startswith("Direct FreeCAD OutList")


def test_runtime_version_mismatch_fails_closed_with_safe_details() -> None:
    client = _FakeClient()
    client.status = _connected(freecad="1.0.2")
    result = _service(client).active_document("req_old", ActiveDocumentInput())
    assert result.ok is False
    assert result.error is not None
    assert result.error.code == PublicErrorCode.UNSUPPORTED_RUNTIME_VERSION
    assert {detail.key: detail.value for detail in result.error.details} == {
        "detected": "1.0.2",
        "supported": "1.1.1",
    }


def test_unexpected_exception_is_redacted_to_stable_error() -> None:
    client = _FakeClient()

    def raise_secret(*, request_id: str):
        raise RuntimeError(r"C:\Users\USER\secret.FCStd token=do-not-echo")

    client.get_active_document = raise_secret  # type: ignore[method-assign]
    result = _service(client).active_document("req_redacted", ActiveDocumentInput())
    wire = result.model_dump_json(by_alias=True)
    assert result.error is not None
    assert result.error.code == PublicErrorCode.INTERNAL_INVARIANT_FAILURE
    assert "secret.FCStd" not in wire
    assert "do-not-echo" not in wire


@pytest.mark.parametrize(
    ("bridge_code", "public_code"),
    [
        (BridgeErrorCode.AUTHENTICATION_FAILED, PublicErrorCode.BRIDGE_AUTHENTICATION_FAILED),
        (BridgeErrorCode.INVALID_PROTOCOL_VERSION, PublicErrorCode.PROTOCOL_MISMATCH),
        (BridgeErrorCode.FREECAD_BRIDGE_TIMEOUT, PublicErrorCode.REQUEST_TIMEOUT),
        (BridgeErrorCode.PAYLOAD_TOO_LARGE, PublicErrorCode.RESPONSE_TOO_LARGE),
        (BridgeErrorCode.REQUEST_ID_MISMATCH, PublicErrorCode.CORRELATION_MISMATCH),
        (
            BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE,
            PublicErrorCode.MALFORMED_BRIDGE_RESPONSE,
        ),
    ],
)
def test_bridge_preflight_errors_have_stable_public_translation(
    bridge_code: BridgeErrorCode,
    public_code: PublicErrorCode,
) -> None:
    client = _FakeClient()
    client.status = DisconnectedConnectionStatus(
        error=ErrorDetails(code=bridge_code, retryable=False, message="sanitized bridge error")
    )
    result = _service(client).active_document("req_failure", ActiveDocumentInput())
    assert result.error is not None
    assert result.error.code == public_code
    assert "sanitized bridge error" not in result.model_dump_json()


def test_no_active_document_has_typed_public_error() -> None:
    client = _FakeClient()

    def no_active(*, request_id: str):
        return BridgeInspectionResult(
            request_id=request_id,
            error=InspectionErrorDetails(
                code=InspectionErrorCode.NO_ACTIVE_DOCUMENT,
                retryable=True,
                message_code="no_active_document",
            ),
        )

    client.get_active_document = no_active  # type: ignore[method-assign]
    result = _service(client).active_document("req_none", ActiveDocumentInput())
    assert result.error is not None
    assert result.error.code == PublicErrorCode.NO_ACTIVE_DOCUMENT
    assert result.error.retryable is True


def test_public_service_rejects_environment_timeout_override(monkeypatch) -> None:
    monkeypatch.setenv("OPENCAD_BRIDGE_TOKEN", "test-timeout-token")
    monkeypatch.setenv("OPENCAD_BRIDGE_TIMEOUT_SECONDS", "3")
    result = ReadOnlyPublicService.from_environment().active_document(
        "req_timeout_override",
        ActiveDocumentInput(),
    )
    assert result.error is not None
    assert result.error.code == PublicErrorCode.BRIDGE_UNAVAILABLE


def test_missing_internal_value_fails_with_sanitized_public_invariant_error() -> None:
    client = _FakeClient()
    client.get_active_document = (  # type: ignore[method-assign]
        lambda *, request_id: SimpleNamespace(error=None, value=None)
    )
    result = _service(client).active_document("req_missing", ActiveDocumentInput())
    assert result.error is not None
    assert result.error.code == PublicErrorCode.INTERNAL_INVARIANT_FAILURE
