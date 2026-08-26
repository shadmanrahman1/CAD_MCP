"""Versioned OpenCAD Forge bridge protocol schemas."""

from opencad_protocol.dependency_graph import (
    DEPENDENCY_RELATION,
    EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY,
    GRAPH_ORDERING_OBJECT_ID_ASCENDING,
    DependencyEdge,
    DependencyGraphSummary,
    DependencyNode,
)
from opencad_protocol.dependency_inspection import (
    DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD,
    DocumentGetDependencyGraphRequest,
)
from opencad_protocol.dispatcher import (
    DISPATCHER_PROBE_METHOD,
    DISPATCHER_PROTOCOL_VERSION,
    DispatcherProbeRequest,
    DispatcherProbeResult,
)
from opencad_protocol.document import DOCUMENT_GET_ACTIVE_METHOD, DocumentGetActiveRequest
from opencad_protocol.errors import BridgeErrorCode, ErrorDetails
from opencad_protocol.handshake import (
    BridgeHandshakeResult,
    ConnectedConnectionStatus,
    DisconnectedConnectionStatus,
)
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
from opencad_protocol.object_inspection import (
    OBJECT_INSPECT_METHOD,
    BooleanPropertyValue,
    ObjectInspectionCapability,
    ObjectInspectRequest,
    PropertyOmission,
    QuantityPropertyValue,
    TargetedObjectInspection,
    TypedPropertyEntry,
)
from opencad_protocol.object_listing import (
    DOCUMENT_LIST_OBJECTS_METHOD,
    OBJECT_LISTING_ORDERING,
    OBJECT_LISTING_RELATIONSHIP_SCOPE,
    DocumentListObjectsRequest,
    ObjectSummaryCollection,
)
from opencad_protocol.validation import ProtocolValidationError
from opencad_protocol.version import BRIDGE_VERSION, PROTOCOL_VERSION

__all__ = [
    "BRIDGE_VERSION",
    "DEPENDENCY_RELATION",
    "DISPATCHER_PROBE_METHOD",
    "DISPATCHER_PROTOCOL_VERSION",
    "DOCUMENT_GET_ACTIVE_METHOD",
    "DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD",
    "DOCUMENT_LIST_OBJECTS_METHOD",
    "EDGE_DIRECTION_DEPENDENT_TO_DEPENDENCY",
    "GRAPH_ORDERING_OBJECT_ID_ASCENDING",
    "HIERARCHY_SCHEMA_VERSION",
    "PROTOCOL_VERSION",
    "BridgeErrorCode",
    "BridgeHandshakeResult",
    "ConnectedConnectionStatus",
    "DependencyEdge",
    "DependencyGraphSummary",
    "DependencyNode",
    "DisconnectedConnectionStatus",
    "DocumentSessionId",
    "DocumentGetActiveRequest",
    "DocumentGetDependencyGraphRequest",
    "DocumentListObjectsRequest",
    "DocumentSummary",
    "DispatcherProbeRequest",
    "DispatcherProbeResult",
    "ErrorDetails",
    "HierarchyEdges",
    "HierarchyNode",
    "HierarchyResult",
    "IdentitySessionId",
    "InspectionErrorCode",
    "InspectionErrorDetails",
    "InspectionResultEnvelope",
    "InspectionSnapshotId",
    "ObjectSessionId",
    "ObjectStatus",
    "ObjectSummary",
    "ObjectSummaryCollection",
    "OBJECT_LISTING_ORDERING",
    "OBJECT_LISTING_RELATIONSHIP_SCOPE",
    "OBJECT_INSPECT_METHOD",
    "BooleanPropertyValue",
    "ObjectInspectRequest",
    "ObjectInspectionCapability",
    "PropertyOmission",
    "QuantityPropertyValue",
    "TargetedObjectInspection",
    "TypedPropertyEntry",
    "PageMetadata",
    "ProtocolValidationError",
    "RecomputeStatus",
    "RecomputeSummary",
    "TruncationMetadata",
    "VisibilityStatus",
    "inspection_error",
]
