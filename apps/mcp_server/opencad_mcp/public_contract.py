"""Strict public 006F MCP input and output contracts."""

from __future__ import annotations

import math
from datetime import datetime
from enum import Enum
from typing import Annotated, Literal

from mcp.types import CallToolResult
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PUBLIC_CONTRACT_VERSION = "cadforge-read-only/0.8"
PUBLIC_RESULT_SCHEMA_VERSION = "cadforge.tool-result/0.8"
PUBLIC_ERROR_SCHEMA_VERSION = "cadforge.error/0.8"
LEGACY_PUBLIC_RESULT_SCHEMA_VERSION = "cadforge.tool-result/0.7"
LEGACY_PUBLIC_ERROR_SCHEMA_VERSION = "cadforge.error/0.7"

CADFORGE_HEALTH = "cadforge_health"
CADFORGE_CAPABILITIES = "cadforge_capabilities"
CADFORGE_ACTIVE_DOCUMENT = "cadforge_active_document"
CADFORGE_LIST_OBJECTS = "cadforge_list_objects"
CADFORGE_DEPENDENCIES = "cadforge_dependencies"
CADFORGE_INSPECT_OBJECT = "cadforge_inspect_object"
CADFORGE_GENERATION_CAPABILITIES = "cadforge_generation_capabilities"
CADFORGE_GENERATE = "cadforge_generate"
CADFORGE_HIERARCHY = "cadforge_hierarchy"

PUBLIC_TOOL_NAMES = (
    CADFORGE_ACTIVE_DOCUMENT,
    CADFORGE_CAPABILITIES,
    CADFORGE_DEPENDENCIES,
    CADFORGE_HEALTH,
    CADFORGE_INSPECT_OBJECT,
    CADFORGE_LIST_OBJECTS,
    CADFORGE_GENERATION_CAPABILITIES,
    CADFORGE_GENERATE,
    CADFORGE_HIERARCHY,
)

DEFAULT_OBJECT_PAGE_SIZE = 50
MAX_OBJECT_PAGE_SIZE = 100
MAX_GRAPH_DEPTH = 1
MAX_PUBLIC_GRAPH_NODES = 100
MAX_PUBLIC_GRAPH_EDGES = 100
MAX_PUBLIC_RESULT_BYTES = 65_536
MAX_PUBLIC_CURSOR_LENGTH = 256
MAX_PUBLIC_WARNINGS = 8
MAX_PUBLIC_TEXT_LENGTH = 256
SUPPORTED_FREECAD_VERSION = "1.1.1"
SUPPORTED_BRIDGE_VERSION = "0.1.0"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class HealthInput(StrictModel):
    detail: Literal["basic", "diagnostic"] = "basic"


class CapabilitiesInput(StrictModel):
    pass


class ActiveDocumentInput(StrictModel):
    include_counts: bool = True


class ListObjectsInput(StrictModel):
    cursor: str | None = Field(default=None, min_length=1, max_length=MAX_PUBLIC_CURSOR_LENGTH)
    limit: int = Field(default=DEFAULT_OBJECT_PAGE_SIZE, ge=1, le=MAX_OBJECT_PAGE_SIZE)


class DependenciesInput(StrictModel):
    depth: Literal[1] = 1
    max_nodes: int = Field(default=MAX_PUBLIC_GRAPH_NODES, ge=1, le=MAX_PUBLIC_GRAPH_NODES)
    max_edges: int = Field(default=MAX_PUBLIC_GRAPH_EDGES, ge=0, le=MAX_PUBLIC_GRAPH_EDGES)


class InspectObjectInput(StrictModel):
    object_ref: str = Field(
        min_length=26,
        max_length=26,
        pattern=r"^obj_[A-Za-z0-9_-]{22}$",
    )


class PublicErrorCode(str, Enum):
    NO_ACTIVE_DOCUMENT = "NO_ACTIVE_DOCUMENT"
    OBJECT_NOT_FOUND = "OBJECT_NOT_FOUND"
    STALE_DOCUMENT_ID = "STALE_DOCUMENT_ID"
    STALE_OBJECT_ID = "STALE_OBJECT_ID"
    INVALID_CURSOR = "INVALID_CURSOR"
    STALE_CURSOR = "STALE_CURSOR"
    INVALID_REQUEST = "INVALID_REQUEST"
    INVALID_BOUND = "INVALID_BOUND"
    LIMIT_EXCEEDED = "LIMIT_EXCEEDED"
    OPERATION_UNAVAILABLE = "OPERATION_UNAVAILABLE"
    READ_ONLY_POLICY_VIOLATION = "READ_ONLY_POLICY_VIOLATION"
    BRIDGE_UNAVAILABLE = "BRIDGE_UNAVAILABLE"
    BRIDGE_AUTHENTICATION_FAILED = "BRIDGE_AUTHENTICATION_FAILED"
    PROTOCOL_MISMATCH = "PROTOCOL_MISMATCH"
    UNSUPPORTED_RUNTIME_VERSION = "UNSUPPORTED_RUNTIME_VERSION"
    REQUEST_TIMEOUT = "REQUEST_TIMEOUT"
    RESPONSE_TOO_LARGE = "RESPONSE_TOO_LARGE"
    MALFORMED_BRIDGE_RESPONSE = "MALFORMED_BRIDGE_RESPONSE"
    CORRELATION_MISMATCH = "CORRELATION_MISMATCH"
    INTERNAL_INVARIANT_FAILURE = "INTERNAL_INVARIANT_FAILURE"


class PublicErrorDetail(StrictModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$", max_length=32)
    value: str = Field(min_length=1, max_length=MAX_PUBLIC_TEXT_LENGTH)


class PublicError(StrictModel):
    schema_version: Literal["cadforge.error/0.7"] = Field(
        default=LEGACY_PUBLIC_ERROR_SCHEMA_VERSION,
        alias="schema",
    )
    code: PublicErrorCode
    message: str = Field(min_length=1, max_length=MAX_PUBLIC_TEXT_LENGTH)
    recovery: str = Field(min_length=1, max_length=MAX_PUBLIC_TEXT_LENGTH)
    retryable: bool
    request_id: str = Field(min_length=1, max_length=128)
    details: tuple[PublicErrorDetail, ...] = Field(default=(), max_length=8)


class PublicErrorV08(StrictModel):
    schema_version: Literal["cadforge.error/0.8"] = Field(
        default=PUBLIC_ERROR_SCHEMA_VERSION,
        alias="schema",
    )
    code: PublicErrorCode
    message: str = Field(min_length=1, max_length=MAX_PUBLIC_TEXT_LENGTH)
    recovery: str = Field(min_length=1, max_length=MAX_PUBLIC_TEXT_LENGTH)
    retryable: bool
    request_id: str = Field(min_length=1, max_length=128)
    details: tuple[PublicErrorDetail, ...] = Field(default=(), max_length=8)


class RecomputeData(StrictModel):
    status: Literal["clean", "pending", "failed", "unknown"]
    message_code: str | None = Field(default=None, max_length=64)


class ActiveDocumentData(StrictModel):
    document_ref: str = Field(min_length=1, max_length=27)
    snapshot_ref: str = Field(min_length=1, max_length=27)
    identity_session_ref: str = Field(min_length=1, max_length=26)
    internal_name: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=256)
    is_active: Literal[True]
    object_count: int | None = Field(default=None, ge=0, le=1_000_000)
    is_modified: bool
    recompute: RecomputeData


class PublicObjectSummary(StrictModel):
    object_ref: str = Field(min_length=1, max_length=27)
    internal_name: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=256)
    type_id: str = Field(min_length=1, max_length=128)
    visibility: Literal["visible", "hidden", "unknown"]


class ObjectListData(StrictModel):
    document_ref: str = Field(min_length=1, max_length=27)
    revision: str = Field(pattern=r"^rev_[0-9a-f]{32}$", max_length=36)
    identity_session_ref: str = Field(min_length=1, max_length=26)
    total_object_count: int = Field(ge=0, le=1_000_000)
    accessible_object_count: int = Field(ge=0, le=500)
    offset: int = Field(ge=0, le=500)
    returned_count: int = Field(ge=0, le=MAX_OBJECT_PAGE_SIZE)
    objects: tuple[PublicObjectSummary, ...] = Field(max_length=MAX_OBJECT_PAGE_SIZE)
    source_truncated: bool
    source_omitted_object_count: int = Field(ge=0, le=1_000_000)


class PublicDependencyNode(StrictModel):
    object_ref: str = Field(min_length=1, max_length=27)
    label: str = Field(min_length=1, max_length=256)
    type_id: str = Field(min_length=1, max_length=128)


class PublicDependencyEdge(StrictModel):
    source_object_ref: str = Field(min_length=1, max_length=27)
    target_object_ref: str = Field(min_length=1, max_length=27)
    relation: Literal["depends_on"]


class DependencyGraphData(StrictModel):
    document_ref: str = Field(min_length=1, max_length=27)
    revision: str = Field(min_length=1, max_length=27)
    depth: Literal[1]
    edge_direction: Literal["dependent_to_dependency"]
    nodes: tuple[PublicDependencyNode, ...] = Field(max_length=MAX_PUBLIC_GRAPH_NODES)
    edges: tuple[PublicDependencyEdge, ...] = Field(max_length=MAX_PUBLIC_GRAPH_EDGES)
    omitted_node_count: int = Field(ge=0, le=1_000_000)
    omitted_edge_count: int = Field(ge=0, le=1_000_000)
    interpretation: Literal[
        "Direct FreeCAD OutList dependencies only; no semantic hierarchy or impact claim."
    ]


class PublicBooleanPropertyValue(StrictModel):
    kind: Literal["boolean"]
    value: bool


class PublicQuantityPropertyValue(StrictModel):
    kind: Literal["quantity"]
    number: float = Field(ge=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    unit: Literal["mm", "deg"]
    display: str = Field(min_length=4, max_length=32)

    @field_validator("number", mode="before")
    @classmethod
    def _exact_float(cls, value: object) -> object:
        if type(value) is not float:
            raise ValueError("quantity number must be an exact float")
        return value

    @model_validator(mode="after")
    def _canonical_quantity(self) -> PublicQuantityPropertyValue:
        if type(self.number) is not float:
            raise ValueError("quantity number must be a float")
        if self.number == 0.0 and math.copysign(1.0, self.number) < 0:
            raise ValueError("quantity number must not be negative zero")
        maximum = 1_000_000_000.0 if self.unit == "mm" else 360.0
        if self.number > maximum:
            raise ValueError("quantity number is out of bounds")
        token = format(self.number, ".15g")
        if token == "-0":
            token = "0"
        if self.display != f"{token} {self.unit}":
            raise ValueError("quantity display is not canonical")
        try:
            encoded = self.display.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError("quantity display must be ASCII") from exc
        if len(encoded) > 32:
            raise ValueError("quantity display exceeds its byte bound")
        return self


PublicPropertyValue = Annotated[
    PublicBooleanPropertyValue | PublicQuantityPropertyValue,
    Field(discriminator="kind"),
]


class PublicTypedPropertyEntry(StrictModel):
    property_id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$", max_length=32)
    label: str = Field(min_length=1, max_length=64)
    group: Literal["dimensions", "state"]
    value: PublicPropertyValue
    source: Literal["freecad_property"]
    confidence: Literal["reported"]
    editable: Literal[False]


class PublicPropertyOmission(StrictModel):
    property_id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$", max_length=32)
    reason: Literal["property_absent"]


class PublicObjectInspectionCapability(StrictModel):
    classification: Literal["curated_properties", "metadata_only"]
    cost: Literal["low"]
    supported_groups: tuple[Literal["dimensions", "state"], ...] = Field(max_length=2)
    property_count: int = Field(ge=0, le=16)
    write_enabled: Literal[False]

    @model_validator(mode="after")
    def _coherent_capability(self) -> PublicObjectInspectionCapability:
        if self.supported_groups != tuple(sorted(set(self.supported_groups))):
            raise ValueError("supported groups must be sorted and unique")
        if self.classification == "metadata_only" and (
            self.supported_groups or self.property_count
        ):
            raise ValueError("metadata-only capability cannot expose properties")
        if self.classification == "curated_properties" and self.property_count == 0:
            raise ValueError("curated capability requires properties")
        return self


class InspectObjectData(StrictModel):
    document_ref: str = Field(pattern=r"^doc_[A-Za-z0-9_-]{22}$", max_length=26)
    object_ref: str = Field(pattern=r"^obj_[A-Za-z0-9_-]{22}$", max_length=26)
    snapshot_ref: str = Field(pattern=r"^snap_[A-Za-z0-9_-]{22}$", max_length=27)
    identity_session_ref: str = Field(pattern=r"^ids_[A-Za-z0-9_-]{22}$", max_length=26)
    internal_name: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=256)
    type_id: str = Field(min_length=1, max_length=128)
    capability: PublicObjectInspectionCapability
    properties: tuple[PublicTypedPropertyEntry, ...] = Field(max_length=16)
    omissions: tuple[PublicPropertyOmission, ...] = Field(max_length=16)
    complete: Literal[True]
    truncated: Literal[False]
    ordering: Literal["property_id_ascending"]
    inspection_scope: Literal["curated_type_registry"]

    @model_validator(mode="after")
    def _coherent_inspection(self) -> InspectObjectData:
        property_ids = tuple(item.property_id for item in self.properties)
        omission_ids = tuple(item.property_id for item in self.omissions)
        if property_ids != tuple(sorted(set(property_ids))):
            raise ValueError("properties must be sorted and unique")
        if omission_ids != tuple(sorted(set(omission_ids))):
            raise ValueError("omissions must be sorted and unique")
        if set(property_ids) & set(omission_ids):
            raise ValueError("properties and omissions must be disjoint")
        groups = tuple(sorted({item.group for item in self.properties}))
        if self.capability.property_count != len(self.properties):
            raise ValueError("capability count must match properties")
        if self.capability.supported_groups != groups:
            raise ValueError("capability groups must match properties")
        if self.capability.classification == "metadata_only" and (
            self.properties or self.omissions
        ):
            raise ValueError("metadata-only result cannot expose properties")
        return self


class PublicToolAvailability(StrictModel):
    name: Literal[
        "cadforge_health",
        "cadforge_capabilities",
        "cadforge_active_document",
        "cadforge_list_objects",
        "cadforge_dependencies",
        "cadforge_inspect_object",
        "cadforge_generation_capabilities",
        "cadforge_generate",
        "cadforge_hierarchy",
    ]
    available: bool
    read_only: Literal[True] = True


class PublicLimits(StrictModel):
    default_page_size: Literal[50] = DEFAULT_OBJECT_PAGE_SIZE
    max_page_size: Literal[100] = MAX_OBJECT_PAGE_SIZE
    max_graph_depth: Literal[1] = MAX_GRAPH_DEPTH
    max_graph_nodes: Literal[100] = MAX_PUBLIC_GRAPH_NODES
    max_graph_edges: Literal[100] = MAX_PUBLIC_GRAPH_EDGES
    max_result_bytes: Literal[65536] = MAX_PUBLIC_RESULT_BYTES
    max_targeted_properties: Literal[16] = 16
    max_quantity_display_bytes: Literal[32] = 32
    targeted_capture_attempts: Literal[2] = 2
    bridge_timeout_seconds: float = Field(default=2.0, ge=2.0, le=2.0)


class CapabilitiesData(StrictModel):
    product: Literal["CADForge"] = "CADForge"
    product_version: str = Field(min_length=1, max_length=32)
    contract_version: Literal["cadforge-read-only/0.8"] = PUBLIC_CONTRACT_VERSION
    protocol_version: Literal["0.1"] = "0.1"
    safety_mode: Literal["read_only"] = "read_only"
    write_enabled: Literal[False] = False
    arbitrary_python_enabled: Literal[False] = False
    arbitrary_property_access_enabled: Literal[False] = False
    bridge_compatible: bool
    targeted_inspection_compatible: bool
    supported_freecad_version: Literal["1.1.1"] = SUPPORTED_FREECAD_VERSION
    tools: tuple[PublicToolAvailability, ...] = Field(min_length=9, max_length=9)
    limits: PublicLimits = PublicLimits()
    unsupported: tuple[
        Literal[
            "mutation",
            "arbitrary_python",
            "arbitrary_property_access",
            "import_export",
            "remote_control",
            "semantic_hierarchy",
            "state_preconditions",
        ],
        ...,
    ]


class HealthLayer(StrictModel):
    name: Literal[
        "mcp_server",
        "bridge_connectivity",
        "bridge_authentication",
        "protocol_compatibility",
        "freecad_runtime",
        "gui_dispatcher",
        "active_document",
        "package_bridge_alignment",
    ]
    status: Literal["healthy", "degraded", "unavailable", "incompatible"]
    required: bool
    remediation: str | None = Field(default=None, max_length=MAX_PUBLIC_TEXT_LENGTH)


class HealthVersions(StrictModel):
    product: str = Field(min_length=1, max_length=32)
    mcp_sdk: str = Field(min_length=1, max_length=32)
    protocol: str | None = Field(default=None, max_length=32)
    bridge: str | None = Field(default=None, max_length=32)
    freecad: str | None = Field(default=None, max_length=32)
    python: str | None = Field(default=None, max_length=32)
    occt: str | None = Field(default=None, max_length=32)
    pyside: str | None = Field(default=None, max_length=32)
    qt: str | None = Field(default=None, max_length=32)


class HealthData(StrictModel):
    overall: Literal["healthy", "degraded", "unavailable", "incompatible"]
    safety_mode: Literal["read_only"] = "read_only"
    layers: tuple[HealthLayer, ...] = Field(min_length=8, max_length=8)
    versions: HealthVersions


class PublicToolResultBase(StrictModel):
    schema_version: Literal["cadforge.tool-result/0.7"] = Field(
        default=LEGACY_PUBLIC_RESULT_SCHEMA_VERSION,
        alias="schema",
    )
    request_id: str = Field(min_length=1, max_length=128)
    generated_at: datetime
    ok: bool
    error: PublicError | None = None
    warnings: tuple[str, ...] = Field(default=(), max_length=MAX_PUBLIC_WARNINGS)
    truncated: bool = False
    next_cursor: str | None = Field(default=None, max_length=MAX_PUBLIC_CURSOR_LENGTH)


class HealthToolResult(PublicToolResultBase):
    tool: Literal["cadforge_health"] = CADFORGE_HEALTH
    data: HealthData | None = None

    _exclusive = model_validator(mode="after")(lambda self: _validate_result_exclusivity(self))


class ActiveDocumentToolResult(PublicToolResultBase):
    tool: Literal["cadforge_active_document"] = CADFORGE_ACTIVE_DOCUMENT
    data: ActiveDocumentData | None = None

    _exclusive = model_validator(mode="after")(lambda self: _validate_result_exclusivity(self))


class ListObjectsToolResult(PublicToolResultBase):
    tool: Literal["cadforge_list_objects"] = CADFORGE_LIST_OBJECTS
    data: ObjectListData | None = None

    _exclusive = model_validator(mode="after")(lambda self: _validate_result_exclusivity(self))


class DependenciesToolResult(PublicToolResultBase):
    tool: Literal["cadforge_dependencies"] = CADFORGE_DEPENDENCIES
    data: DependencyGraphData | None = None

    _exclusive = model_validator(mode="after")(lambda self: _validate_result_exclusivity(self))


class PublicToolResultBaseV08(StrictModel):
    schema_version: Literal["cadforge.tool-result/0.8"] = Field(
        default=PUBLIC_RESULT_SCHEMA_VERSION,
        alias="schema",
    )
    request_id: str = Field(min_length=1, max_length=128)
    generated_at: datetime
    ok: bool
    error: PublicErrorV08 | None = None
    warnings: tuple[str, ...] = Field(default=(), max_length=MAX_PUBLIC_WARNINGS)
    truncated: bool = False
    next_cursor: str | None = Field(default=None, max_length=MAX_PUBLIC_CURSOR_LENGTH)


class CapabilitiesToolResult(PublicToolResultBaseV08):
    tool: Literal["cadforge_capabilities"] = CADFORGE_CAPABILITIES
    data: CapabilitiesData | None = None

    _exclusive = model_validator(mode="after")(lambda self: _validate_result_exclusivity(self))


class InspectObjectToolResult(PublicToolResultBaseV08):
    tool: Literal["cadforge_inspect_object"] = CADFORGE_INSPECT_OBJECT
    data: InspectObjectData | None = None

    _exclusive = model_validator(mode="after")(lambda self: _validate_result_exclusivity(self))


def _validate_result_exclusivity(
    result: PublicToolResultBase | PublicToolResultBaseV08,
) -> PublicToolResultBase | PublicToolResultBaseV08:
    data = getattr(result, "data", None)
    error = getattr(result, "error", None)
    if result.ok and (data is None or error is not None):
        raise ValueError("successful tool results require data and no error")
    if not result.ok and (data is not None or error is None):
        raise ValueError("failed tool results require error and no data")
    return result


HealthCallResult = Annotated[CallToolResult, HealthToolResult]
CapabilitiesCallResult = Annotated[CallToolResult, CapabilitiesToolResult]
ActiveDocumentCallResult = Annotated[CallToolResult, ActiveDocumentToolResult]
ListObjectsCallResult = Annotated[CallToolResult, ListObjectsToolResult]
DependenciesCallResult = Annotated[CallToolResult, DependenciesToolResult]
InspectObjectCallResult = Annotated[CallToolResult, InspectObjectToolResult]
