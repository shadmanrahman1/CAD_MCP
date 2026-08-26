"""Public 006F read-only policy and translation layer."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Literal, TypeVar, cast

from opencad_freecad_adapter import BridgeCallError, BridgeClient, get_bridge_settings
from opencad_freecad_adapter.exceptions import BridgeConfigurationError
from opencad_freecad_adapter.settings import DEFAULT_BRIDGE_TIMEOUT_SECONDS
from opencad_protocol.errors import BridgeErrorCode
from opencad_protocol.handshake import ConnectedConnectionStatus, DisconnectedConnectionStatus
from opencad_protocol.identity import ObjectSessionId
from opencad_protocol.inspection_errors import InspectionErrorCode, InspectionErrorDetails
from opencad_protocol.validation import ProtocolValidationError
from pydantic import ValidationError

from opencad_mcp import __version__
from opencad_mcp.public_contract import (
    MAX_PUBLIC_CURSOR_LENGTH,
    MAX_PUBLIC_RESULT_BYTES,
    PUBLIC_TOOL_NAMES,
    SUPPORTED_BRIDGE_VERSION,
    SUPPORTED_FREECAD_VERSION,
    ActiveDocumentData,
    ActiveDocumentInput,
    ActiveDocumentToolResult,
    CapabilitiesData,
    CapabilitiesInput,
    CapabilitiesToolResult,
    DependenciesInput,
    DependenciesToolResult,
    DependencyGraphData,
    HealthData,
    HealthInput,
    HealthLayer,
    HealthToolResult,
    HealthVersions,
    InspectObjectData,
    InspectObjectInput,
    InspectObjectToolResult,
    ListObjectsInput,
    ListObjectsToolResult,
    ObjectListData,
    PublicDependencyEdge,
    PublicDependencyNode,
    PublicError,
    PublicErrorCode,
    PublicErrorDetail,
    PublicErrorV08,
    PublicLimits,
    PublicObjectInspectionCapability,
    PublicObjectSummary,
    PublicPropertyOmission,
    PublicToolAvailability,
    PublicTypedPropertyEntry,
    RecomputeData,
)

PublicResultT = TypeVar(
    "PublicResultT",
    HealthToolResult,
    CapabilitiesToolResult,
    ActiveDocumentToolResult,
    ListObjectsToolResult,
    DependenciesToolResult,
    InspectObjectToolResult,
)

_UNSUPPORTED = (
    "mutation",
    "arbitrary_python",
    "arbitrary_property_access",
    "import_export",
    "remote_control",
    "semantic_hierarchy",
    "state_preconditions",
)


class ReadOnlyPublicService:
    """Translate exact internal read-only calls into the frozen public contract."""

    def __init__(
        self,
        client: BridgeClient | None,
        *,
        cursor_key: bytes,
        configuration_error: str | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._client = client
        self._cursor_key = cursor_key
        self._configuration_error = configuration_error
        self._now = now or (lambda: datetime.now(UTC))

    @classmethod
    def from_environment(cls) -> ReadOnlyPublicService:
        try:
            settings = get_bridge_settings()
            if settings.timeout_seconds != DEFAULT_BRIDGE_TIMEOUT_SECONDS:
                raise BridgeConfigurationError(
                    "public bridge timeout must match the frozen two-second deadline"
                )
        except (BridgeConfigurationError, ValueError):
            return cls(
                None,
                cursor_key=b"",
                configuration_error="Bridge connection settings are incomplete or invalid.",
            )
        return cls(
            BridgeClient(settings),
            cursor_key=settings.session_token.encode("utf-8"),
        )

    def health(self, request_id: str, inputs: HealthInput) -> HealthToolResult:
        status = self._connection_status(request_id)
        versions = HealthVersions(
            product=__version__,
            mcp_sdk=_installed_version("mcp"),
        )
        layers: list[HealthLayer] = [
            HealthLayer(name="mcp_server", status="healthy", required=True)
        ]

        if isinstance(status, DisconnectedConnectionStatus):
            code = status.error.code
            layers.extend(_disconnected_health_layers(code))
            layers.extend(
                (
                    HealthLayer(
                        name="active_document",
                        status="unavailable",
                        required=False,
                        remediation="Connect FreeCAD before inspecting an active document.",
                    ),
                    HealthLayer(
                        name="package_bridge_alignment",
                        status="unavailable",
                        required=True,
                        remediation="Connect the supported CADForge bridge.",
                    ),
                )
            )
            return HealthToolResult(
                request_id=request_id,
                generated_at=self._now(),
                ok=True,
                data=HealthData(
                    overall=_overall_health(layers),
                    layers=tuple(layers),
                    versions=versions,
                ),
                warnings=("FreeCAD bridge is unavailable; document tools cannot run.",),
            )

        compatible_runtime = status.freecad_version == SUPPORTED_FREECAD_VERSION
        compatible_bridge = status.bridge_version == SUPPORTED_BRIDGE_VERSION
        targeted_compatible = "targeted_object_inspection" in status.capabilities
        versions = HealthVersions(
            product=__version__,
            mcp_sdk=_installed_version("mcp"),
            protocol=status.protocol_version,
            bridge=status.bridge_version,
            freecad=status.freecad_version,
            python=status.python_version,
            occt=status.occt_version,
        )
        layers.extend(
            (
                HealthLayer(name="bridge_connectivity", status="healthy", required=True),
                HealthLayer(name="bridge_authentication", status="healthy", required=True),
                HealthLayer(name="protocol_compatibility", status="healthy", required=True),
                HealthLayer(
                    name="freecad_runtime",
                    status="healthy" if compatible_runtime else "incompatible",
                    required=True,
                    remediation=(
                        None
                        if compatible_runtime
                        else f"Use the validated FreeCAD {SUPPORTED_FREECAD_VERSION} runtime."
                    ),
                ),
            )
        )

        dispatcher_status = "unavailable"
        dispatcher_remediation = "Start or restart the local CADForge bridge."
        active_status = "unavailable"
        active_remediation = "Open or activate a document in FreeCAD."
        pyside_version: str | None = None
        qt_version: str | None = None
        if compatible_runtime and compatible_bridge and self._client is not None:
            try:
                probe = self._client.probe_dispatcher(request_id=request_id)
                dispatcher_status = "healthy"
                dispatcher_remediation = None
                pyside_version = probe.pyside_version
                qt_version = probe.qt_version
                active = self._client.get_active_document(request_id=request_id)
                if active.error is None:
                    active_status = "healthy"
                    active_remediation = None
                elif active.error.code == InspectionErrorCode.NO_ACTIVE_DOCUMENT:
                    active_status = "unavailable"
                else:
                    active_status = "degraded"
                    active_remediation = "Retry the read-only active-document inspection."
            except (BridgeCallError, OSError, TimeoutError, ProtocolValidationError, ValueError):
                pass
        layers.extend(
            (
                HealthLayer(
                    name="gui_dispatcher",
                    status=dispatcher_status,
                    required=True,
                    remediation=dispatcher_remediation,
                ),
                HealthLayer(
                    name="active_document",
                    status=active_status,
                    required=False,
                    remediation=active_remediation,
                ),
                HealthLayer(
                    name="package_bridge_alignment",
                    status=(
                        "incompatible"
                        if not compatible_bridge
                        else "healthy"
                        if targeted_compatible
                        else "degraded"
                    ),
                    required=True,
                    remediation=(
                        None
                        if compatible_bridge and targeted_compatible
                        else (
                            f"Use CADForge bridge {SUPPORTED_BRIDGE_VERSION}."
                            if not compatible_bridge
                            else "Restart FreeCAD with the CADForge 0.8 add-on."
                        )
                    ),
                ),
            )
        )
        versions = versions.model_copy(update={"pyside": pyside_version, "qt": qt_version})
        warnings = ()
        if active_status == "unavailable":
            warnings = ("No active document is open; system health is otherwise independent.",)
        return HealthToolResult(
            request_id=request_id,
            generated_at=self._now(),
            ok=True,
            data=HealthData(
                overall=_overall_health(layers),
                layers=tuple(layers),
                versions=versions,
            ),
            warnings=warnings,
        )

    def capabilities(
        self,
        request_id: str,
        _inputs: CapabilitiesInput,
    ) -> CapabilitiesToolResult:
        status = self._connection_status(request_id)
        compatible = (
            isinstance(status, ConnectedConnectionStatus)
            and status.freecad_version == SUPPORTED_FREECAD_VERSION
            and status.bridge_version == SUPPORTED_BRIDGE_VERSION
            and "document_read" in status.capabilities
        )
        targeted_compatible = (
            compatible
            and isinstance(status, ConnectedConnectionStatus)
            and "targeted_object_inspection" in status.capabilities
        )
        generation_available = True
        availability = tuple(
            PublicToolAvailability(
                name=name,
                available=(
                    name
                    in {
                        "cadforge_health",
                        "cadforge_capabilities",
                        "cadforge_generation_capabilities",
                        "cadforge_generate",
                        "cadforge_hierarchy",
                    }
                    or (compatible and (name != "cadforge_inspect_object" or targeted_compatible))
                ),
            )
            for name in PUBLIC_TOOL_NAMES
        )
        if not compatible:
            warnings = ("Document tools require the compatible local bridge.",)
        elif not targeted_compatible:
            warnings = ("Targeted inspection requires the matching bridge capability.",)
        else:
            warnings = ()
        return CapabilitiesToolResult(
            request_id=request_id,
            generated_at=self._now(),
            ok=True,
            data=CapabilitiesData(
                product_version=__version__,
                bridge_compatible=compatible,
                targeted_inspection_compatible=targeted_compatible,
                tools=availability,
                limits=PublicLimits(),
                unsupported=_UNSUPPORTED,
            ),
            warnings=warnings,
        )

    def active_document(
        self,
        request_id: str,
        inputs: ActiveDocumentInput,
    ) -> ActiveDocumentToolResult:
        failure = self._document_preflight(request_id, ActiveDocumentToolResult)
        if failure is not None:
            return failure
        client = self._client
        if client is None:
            return _error_result(
                ActiveDocumentToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        try:
            outcome = client.get_active_document(request_id=request_id)
        except Exception as exc:
            return self._exception_result(ActiveDocumentToolResult, request_id, exc)
        if outcome.error is not None:
            return self._inspection_error_result(
                ActiveDocumentToolResult,
                request_id,
                outcome.error,
            )
        summary = outcome.value
        if summary is None:
            return _error_result(
                ActiveDocumentToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        return ActiveDocumentToolResult(
            request_id=request_id,
            generated_at=self._now(),
            ok=True,
            data=ActiveDocumentData(
                document_ref=str(summary.document_id),
                snapshot_ref=str(summary.snapshot_id),
                identity_session_ref=str(summary.identity_session_id),
                internal_name=summary.internal_name,
                label=summary.label,
                is_active=True,
                object_count=summary.object_count if inputs.include_counts else None,
                is_modified=summary.is_modified,
                recompute=RecomputeData(
                    status=summary.recompute_status.status.value,
                    message_code=summary.recompute_status.message_code,
                ),
            ),
        )

    def list_objects(
        self,
        request_id: str,
        inputs: ListObjectsInput,
    ) -> ListObjectsToolResult:
        failure = self._document_preflight(request_id, ListObjectsToolResult)
        if failure is not None:
            return failure
        client = self._client
        if client is None:
            return _error_result(
                ListObjectsToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        try:
            outcome = client.list_objects(request_id=request_id)
        except Exception as exc:
            return self._exception_result(ListObjectsToolResult, request_id, exc)
        if outcome.error is not None:
            return self._inspection_error_result(
                ListObjectsToolResult,
                request_id,
                outcome.error,
            )
        collection = outcome.value
        if collection is None:
            return _error_result(
                ListObjectsToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        objects = tuple(sorted(collection.objects, key=lambda item: str(item.object_id)))
        fingerprint = _object_collection_fingerprint(collection, objects)
        revision = "rev_" + fingerprint[:32]
        offset = 0
        if inputs.cursor is not None:
            try:
                cursor = self._decode_cursor(inputs.cursor)
            except ValueError:
                return _error_result(
                    ListObjectsToolResult,
                    request_id,
                    self._now(),
                    PublicErrorCode.INVALID_CURSOR,
                )
            if (
                cursor.get("document_ref") != str(collection.document_id)
                or cursor.get("identity_session_ref") != str(collection.identity_session_id)
                or cursor.get("fingerprint") != fingerprint
            ):
                return _error_result(
                    ListObjectsToolResult,
                    request_id,
                    self._now(),
                    PublicErrorCode.STALE_CURSOR,
                )
            offset_value = cursor.get("offset")
            if not isinstance(offset_value, int) or isinstance(offset_value, bool):
                return _error_result(
                    ListObjectsToolResult,
                    request_id,
                    self._now(),
                    PublicErrorCode.INVALID_CURSOR,
                )
            offset = offset_value
            if offset < 0 or offset >= len(objects):
                return _error_result(
                    ListObjectsToolResult,
                    request_id,
                    self._now(),
                    PublicErrorCode.INVALID_CURSOR,
                )

        end = min(len(objects), offset + inputs.limit)
        selected = objects[offset:end]
        has_more = end < len(objects)
        next_cursor = None
        if has_more:
            next_cursor = self._encode_cursor(
                {
                    "document_ref": str(collection.document_id),
                    "identity_session_ref": str(collection.identity_session_id),
                    "fingerprint": fingerprint,
                    "offset": end,
                }
            )
        source_omitted = collection.total_object_count - len(objects)
        source_truncated = collection.truncation.truncated
        warnings = ()
        if source_truncated:
            warnings = (
                "The frozen bridge returned only its bounded object prefix; omitted "
                "objects are not addressable in 006F.",
            )
        return ListObjectsToolResult(
            request_id=request_id,
            generated_at=self._now(),
            ok=True,
            data=ObjectListData(
                document_ref=str(collection.document_id),
                revision=revision,
                identity_session_ref=str(collection.identity_session_id),
                total_object_count=collection.total_object_count,
                accessible_object_count=len(objects),
                offset=offset,
                returned_count=len(selected),
                objects=tuple(
                    PublicObjectSummary(
                        object_ref=str(item.object_id),
                        internal_name=item.internal_name,
                        label=item.label,
                        type_id=item.type_id,
                        visibility=item.visibility.value,
                    )
                    for item in selected
                ),
                source_truncated=source_truncated,
                source_omitted_object_count=source_omitted,
            ),
            warnings=warnings,
            truncated=has_more or source_truncated,
            next_cursor=next_cursor,
        )

    def dependencies(
        self,
        request_id: str,
        inputs: DependenciesInput,
    ) -> DependenciesToolResult:
        failure = self._document_preflight(request_id, DependenciesToolResult)
        if failure is not None:
            return failure
        client = self._client
        if client is None:
            return _error_result(
                DependenciesToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        try:
            outcome = client.get_dependency_graph(request_id=request_id)
        except Exception as exc:
            return self._exception_result(DependenciesToolResult, request_id, exc)
        if outcome.error is not None:
            return self._inspection_error_result(
                DependenciesToolResult,
                request_id,
                outcome.error,
            )
        graph = outcome.value
        if graph is None:
            return _error_result(
                DependenciesToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        selected_nodes = graph.nodes[: inputs.max_nodes]
        selected_ids = {node.object_id for node in selected_nodes}
        eligible_edges = tuple(
            edge
            for edge in graph.edges
            if edge.source_object_id in selected_ids and edge.target_object_id in selected_ids
        )
        selected_edges = eligible_edges[: inputs.max_edges]
        upstream_omitted_nodes = graph.truncation.omitted_node_count or 0
        upstream_omitted_edges = graph.truncation.omitted_edge_count or 0
        omitted_nodes = upstream_omitted_nodes + len(graph.nodes) - len(selected_nodes)
        omitted_edges = upstream_omitted_edges + len(graph.edges) - len(selected_edges)
        truncated = omitted_nodes > 0 or omitted_edges > 0
        warnings = ()
        if truncated:
            warnings = (
                "The dependency graph is a bounded prefix; absence claims require a "
                "complete result.",
            )
        return DependenciesToolResult(
            request_id=request_id,
            generated_at=self._now(),
            ok=True,
            data=DependencyGraphData(
                document_ref=str(graph.document_id),
                revision=str(graph.snapshot_id),
                depth=1,
                edge_direction="dependent_to_dependency",
                nodes=tuple(
                    PublicDependencyNode(
                        object_ref=str(node.object_id),
                        label=node.label,
                        type_id=node.type_id,
                    )
                    for node in selected_nodes
                ),
                edges=tuple(
                    PublicDependencyEdge(
                        source_object_ref=str(edge.source_object_id),
                        target_object_ref=str(edge.target_object_id),
                        relation="depends_on",
                    )
                    for edge in selected_edges
                ),
                omitted_node_count=omitted_nodes,
                omitted_edge_count=omitted_edges,
                interpretation=(
                    "Direct FreeCAD OutList dependencies only; no semantic hierarchy "
                    "or impact claim."
                ),
            ),
            warnings=warnings,
            truncated=truncated,
        )

    def inspect_object(
        self,
        request_id: str,
        inputs: InspectObjectInput,
    ) -> InspectObjectToolResult:
        failure = self._document_preflight(
            request_id,
            InspectObjectToolResult,
            required_capability="targeted_object_inspection",
        )
        if failure is not None:
            return failure
        client = self._client
        if client is None:
            return _error_result(
                InspectObjectToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        try:
            object_id = ObjectSessionId.model_validate(inputs.object_ref)
            outcome = client.inspect_object(object_id=object_id, request_id=request_id)
        except Exception as exc:
            return self._exception_result(InspectObjectToolResult, request_id, exc)
        if outcome.error is not None:
            return self._inspection_error_result(
                InspectObjectToolResult,
                request_id,
                outcome.error,
            )
        inspection = outcome.value
        if inspection is None:
            return _error_result(
                InspectObjectToolResult,
                request_id,
                self._now(),
                PublicErrorCode.INTERNAL_INVARIANT_FAILURE,
            )
        return InspectObjectToolResult(
            request_id=request_id,
            generated_at=self._now(),
            ok=True,
            data=InspectObjectData(
                document_ref=str(inspection.document_id),
                object_ref=str(inspection.object_id),
                snapshot_ref=str(inspection.snapshot_id),
                identity_session_ref=str(inspection.identity_session_id),
                internal_name=inspection.internal_name,
                label=inspection.label,
                type_id=inspection.type_id,
                capability=PublicObjectInspectionCapability(
                    classification=inspection.capability.classification,
                    cost=inspection.capability.cost,
                    supported_groups=inspection.capability.supported_groups,
                    property_count=inspection.capability.property_count,
                    write_enabled=inspection.capability.write_enabled,
                ),
                properties=tuple(
                    PublicTypedPropertyEntry.model_validate(item.model_dump(mode="json"))
                    for item in inspection.properties
                ),
                omissions=tuple(
                    PublicPropertyOmission.model_validate(item.model_dump(mode="json"))
                    for item in inspection.omissions
                ),
                complete=inspection.complete,
                truncated=inspection.truncated,
                ordering=inspection.ordering,
                inspection_scope=inspection.inspection_scope,
            ),
        )

    def _document_preflight(
        self,
        request_id: str,
        result_type: type[PublicResultT],
        *,
        required_capability: str = "document_read",
    ) -> PublicResultT | None:
        status = self._connection_status(request_id)
        if isinstance(status, DisconnectedConnectionStatus):
            return _bridge_status_error(result_type, request_id, self._now(), status)
        if status.freecad_version != SUPPORTED_FREECAD_VERSION:
            return _error_result(
                result_type,
                request_id,
                self._now(),
                PublicErrorCode.UNSUPPORTED_RUNTIME_VERSION,
                details=(
                    PublicErrorDetail(key="detected", value=status.freecad_version),
                    PublicErrorDetail(key="supported", value=SUPPORTED_FREECAD_VERSION),
                ),
            )
        if status.bridge_version != SUPPORTED_BRIDGE_VERSION:
            return _error_result(
                result_type,
                request_id,
                self._now(),
                PublicErrorCode.PROTOCOL_MISMATCH,
            )
        if "document_read" not in status.capabilities or (
            required_capability != "document_read"
            and required_capability not in status.capabilities
        ):
            return _error_result(
                result_type,
                request_id,
                self._now(),
                PublicErrorCode.OPERATION_UNAVAILABLE,
            )
        return None

    def _connection_status(
        self,
        request_id: str,
    ) -> ConnectedConnectionStatus | DisconnectedConnectionStatus:
        if self._client is None:
            from opencad_protocol.errors import ErrorDetails

            return DisconnectedConnectionStatus(
                error=ErrorDetails(
                    code=BridgeErrorCode.INVALID_REQUEST,
                    retryable=False,
                    message=self._configuration_error or "Bridge configuration is unavailable.",
                )
            )
        return self._client.get_connection_status(request_id=request_id)

    def _inspection_error_result(
        self,
        result_type: type[PublicResultT],
        request_id: str,
        error: InspectionErrorDetails,
    ) -> PublicResultT:
        code = {
            InspectionErrorCode.NO_ACTIVE_DOCUMENT: PublicErrorCode.NO_ACTIVE_DOCUMENT,
            InspectionErrorCode.OBJECT_NOT_FOUND: PublicErrorCode.OBJECT_NOT_FOUND,
            InspectionErrorCode.STALE_DOCUMENT_ID: PublicErrorCode.STALE_DOCUMENT_ID,
            InspectionErrorCode.STALE_OBJECT_ID: PublicErrorCode.STALE_OBJECT_ID,
            InspectionErrorCode.INSPECTION_LIMIT_EXCEEDED: PublicErrorCode.LIMIT_EXCEEDED,
        }.get(error.code, PublicErrorCode.INTERNAL_INVARIANT_FAILURE)
        if error.message_code == "response_size_limit_exceeded":
            code = PublicErrorCode.RESPONSE_TOO_LARGE
        elif error.message_code in {
            "unsupported_object_type",
            "required_property_unavailable",
            "property_value_rejected",
            "object_property_snapshot_unstable",
        }:
            code = PublicErrorCode.OPERATION_UNAVAILABLE
        elif error.message_code == "property_type_mismatch":
            code = PublicErrorCode.INTERNAL_INVARIANT_FAILURE
        return _error_result(result_type, request_id, self._now(), code)

    def _exception_result(
        self,
        result_type: type[PublicResultT],
        request_id: str,
        exc: Exception,
    ) -> PublicResultT:
        if isinstance(exc, BridgeCallError):
            return _error_result(
                result_type,
                request_id,
                self._now(),
                _bridge_error_code(exc.error.code),
            )
        if isinstance(exc, TimeoutError):
            code = PublicErrorCode.REQUEST_TIMEOUT
        elif isinstance(exc, OSError):
            code = PublicErrorCode.BRIDGE_UNAVAILABLE
        elif isinstance(
            exc,
            ProtocolValidationError | json.JSONDecodeError | UnicodeDecodeError,
        ):
            code = PublicErrorCode.MALFORMED_BRIDGE_RESPONSE
        else:
            code = PublicErrorCode.INTERNAL_INVARIANT_FAILURE
        return _error_result(result_type, request_id, self._now(), code)

    def _encode_cursor(self, payload: dict[str, Any]) -> str:
        if not self._cursor_key:
            raise ValueError("cursor key is unavailable")
        compact_payload = {
            "d": payload["document_ref"],
            "i": payload["identity_session_ref"],
            "f": payload["fingerprint"],
            "o": payload["offset"],
        }
        encoded_payload = json.dumps(
            compact_payload,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("ascii")
        signature = hmac.new(self._cursor_key, encoded_payload, hashlib.sha256).digest()[:16]
        cursor = f"{_b64url(encoded_payload)}.{_b64url(signature)}"
        if len(cursor) > MAX_PUBLIC_CURSOR_LENGTH:
            raise ValueError("cursor exceeds public limit")
        return cursor

    def _decode_cursor(self, cursor: str) -> dict[str, Any]:
        if not self._cursor_key or not (1 <= len(cursor) <= MAX_PUBLIC_CURSOR_LENGTH):
            raise ValueError("invalid cursor")
        try:
            encoded_payload, encoded_signature = cursor.split(".", 1)
            payload = _b64url_decode(encoded_payload)
            signature = _b64url_decode(encoded_signature)
        except (ValueError, UnicodeError) as exc:
            raise ValueError("invalid cursor") from exc
        expected = hmac.new(self._cursor_key, payload, hashlib.sha256).digest()[:16]
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid cursor")
        try:
            decoded = json.loads(payload.decode("ascii"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("invalid cursor") from exc
        if not isinstance(decoded, dict) or set(decoded) != {"d", "i", "f", "o"}:
            raise ValueError("invalid cursor")
        return {
            "document_ref": decoded["d"],
            "identity_session_ref": decoded["i"],
            "fingerprint": decoded["f"],
            "offset": decoded["o"],
        }


def validate_input(model: type[Any], payload: dict[str, Any]) -> Any:
    """Validate a raw MCP argument object without echoing rejected values."""

    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise ValueError("invalid public tool request") from exc


def enforce_result_size(result: PublicResultT) -> PublicResultT:
    payload = result.model_dump(mode="json", by_alias=True)
    if _public_structured_result_within_limit(payload):
        return result
    return _error_result(
        type(result),
        result.request_id,
        result.generated_at,
        PublicErrorCode.RESPONSE_TOO_LARGE,
    )


def _encode_public_structured_result(payload: Any) -> bytes:
    """Encode the newline-free aliased MCP structured result for its exact bound."""

    return json.dumps(
        payload,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def _public_structured_result_within_limit(payload: Any) -> bool:
    """Apply the exact newline-free MCP structured-content byte ceiling."""

    return len(_encode_public_structured_result(payload)) <= MAX_PUBLIC_RESULT_BYTES


def invalid_request_result(
    result_type: type[PublicResultT],
    request_id: str,
    *,
    now: Callable[[], datetime] | None = None,
) -> PublicResultT:
    generated_at = (now or (lambda: datetime.now(UTC)))()
    return _error_result(
        result_type,
        request_id,
        generated_at,
        PublicErrorCode.INVALID_REQUEST,
    )


def _object_collection_fingerprint(collection: Any, objects: tuple[Any, ...]) -> str:
    payload = {
        "document_ref": str(collection.document_id),
        "identity_session_ref": str(collection.identity_session_id),
        "total": collection.total_object_count,
        "source_truncated": collection.truncation.truncated,
        "objects": [
            {
                "object_ref": str(item.object_id),
                "name": item.internal_name,
                "label": item.label,
                "type": item.type_id,
                "visibility": item.visibility.value,
            }
            for item in objects
        ],
    }
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _bridge_status_error(
    result_type: type[PublicResultT],
    request_id: str,
    generated_at: datetime,
    status: DisconnectedConnectionStatus,
) -> PublicResultT:
    return _error_result(
        result_type,
        request_id,
        generated_at,
        _bridge_error_code(status.error.code),
    )


def _bridge_error_code(code: BridgeErrorCode) -> PublicErrorCode:
    return {
        BridgeErrorCode.AUTHENTICATION_FAILED: PublicErrorCode.BRIDGE_AUTHENTICATION_FAILED,
        BridgeErrorCode.INVALID_PROTOCOL_VERSION: PublicErrorCode.PROTOCOL_MISMATCH,
        BridgeErrorCode.FREECAD_BRIDGE_TIMEOUT: PublicErrorCode.REQUEST_TIMEOUT,
        BridgeErrorCode.PAYLOAD_TOO_LARGE: PublicErrorCode.RESPONSE_TOO_LARGE,
        BridgeErrorCode.REQUEST_ID_MISMATCH: PublicErrorCode.CORRELATION_MISMATCH,
        BridgeErrorCode.FREECAD_BRIDGE_MALFORMED_RESPONSE: (
            PublicErrorCode.MALFORMED_BRIDGE_RESPONSE
        ),
        BridgeErrorCode.INVALID_REQUEST: PublicErrorCode.BRIDGE_UNAVAILABLE,
    }.get(code, PublicErrorCode.BRIDGE_UNAVAILABLE)


def _error_result(
    result_type: type[PublicResultT],
    request_id: str,
    generated_at: datetime,
    code: PublicErrorCode,
    *,
    details: tuple[PublicErrorDetail, ...] = (),
) -> PublicResultT:
    message, recovery, retryable = _ERROR_TEXT[code]
    error_model = (
        PublicErrorV08
        if result_type in {CapabilitiesToolResult, InspectObjectToolResult}
        else PublicError
    )
    constructor = cast(Any, result_type)
    return constructor(
        request_id=request_id,
        generated_at=generated_at,
        ok=False,
        data=None,
        error=error_model(
            code=code,
            message=message,
            recovery=recovery,
            retryable=retryable,
            request_id=request_id,
            details=details,
        ),
    )


def _disconnected_health_layers(code: BridgeErrorCode) -> tuple[HealthLayer, ...]:
    authentication_failed = code == BridgeErrorCode.AUTHENTICATION_FAILED
    protocol_failed = code == BridgeErrorCode.INVALID_PROTOCOL_VERSION
    return (
        HealthLayer(
            name="bridge_connectivity",
            status="healthy" if authentication_failed or protocol_failed else "unavailable",
            required=True,
            remediation=(
                None
                if authentication_failed or protocol_failed
                else "Start the local loopback CADForge bridge."
            ),
        ),
        HealthLayer(
            name="bridge_authentication",
            status="unavailable" if authentication_failed else "unavailable",
            required=True,
            remediation=(
                "Restart MCP and FreeCAD with the same local bridge session."
                if authentication_failed
                else "Connect to the local bridge before authentication can be checked."
            ),
        ),
        HealthLayer(
            name="protocol_compatibility",
            status="incompatible" if protocol_failed else "unavailable",
            required=True,
            remediation=(
                "Install matching CADForge MCP and bridge components."
                if protocol_failed
                else "Connect to the local bridge before protocol compatibility can be checked."
            ),
        ),
        HealthLayer(
            name="freecad_runtime",
            status="unavailable",
            required=True,
            remediation="Connect the validated FreeCAD runtime.",
        ),
        HealthLayer(
            name="gui_dispatcher",
            status="unavailable",
            required=True,
            remediation="Start the local bridge from the CADForge Workbench.",
        ),
    )


def _overall_health(
    layers: list[HealthLayer],
) -> Literal["healthy", "degraded", "unavailable", "incompatible"]:
    required = [layer for layer in layers if layer.required]
    if any(layer.status == "incompatible" for layer in required):
        return "incompatible"
    if any(layer.status == "unavailable" for layer in required):
        return "unavailable"
    if any(layer.status == "degraded" for layer in required):
        return "degraded"
    return "healthy"


def _installed_version(package_name: str) -> str:
    try:
        return version(package_name)
    except PackageNotFoundError:
        return "unknown"


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    if not value or any(character not in alphabet for character in value):
        raise ValueError("invalid base64url")
    return base64.urlsafe_b64decode(value + ("=" * (-len(value) % 4)))


_ERROR_TEXT: dict[PublicErrorCode, tuple[str, str, bool]] = {
    PublicErrorCode.NO_ACTIVE_DOCUMENT: (
        "FreeCAD is connected, but no document is active.",
        "Open or activate a document in FreeCAD, then retry.",
        True,
    ),
    PublicErrorCode.OBJECT_NOT_FOUND: (
        "The referenced object is unavailable.",
        "List objects again and use a current opaque reference.",
        False,
    ),
    PublicErrorCode.STALE_DOCUMENT_ID: (
        "The document reference is stale.",
        "Refresh the active document and retry.",
        False,
    ),
    PublicErrorCode.STALE_OBJECT_ID: (
        "The object reference is stale.",
        "Refresh the object list and retry.",
        False,
    ),
    PublicErrorCode.INVALID_CURSOR: (
        "The pagination cursor is invalid.",
        "Start a new object listing without a cursor.",
        False,
    ),
    PublicErrorCode.STALE_CURSOR: (
        "The document changed after this cursor was issued.",
        "Start a new object listing without a cursor.",
        False,
    ),
    PublicErrorCode.INVALID_REQUEST: (
        "The public tool request is invalid.",
        "Use only the documented fields and bounds.",
        False,
    ),
    PublicErrorCode.INVALID_BOUND: (
        "A requested bound is invalid.",
        "Use the limits reported by cadforge_capabilities.",
        False,
    ),
    PublicErrorCode.LIMIT_EXCEEDED: (
        "The requested inspection exceeded a fixed safety limit.",
        "Use a smaller page or graph bound.",
        False,
    ),
    PublicErrorCode.OPERATION_UNAVAILABLE: (
        "The requested read-only capability is unavailable.",
        "Check cadforge_health and retry after the required component is ready.",
        True,
    ),
    PublicErrorCode.READ_ONLY_POLICY_VIOLATION: (
        "The request is outside the read-only public policy.",
        "Use one of the six documented read-only tools.",
        False,
    ),
    PublicErrorCode.BRIDGE_UNAVAILABLE: (
        "CADForge cannot reach the local FreeCAD bridge.",
        "Start the bridge in FreeCAD, then retry.",
        True,
    ),
    PublicErrorCode.BRIDGE_AUTHENTICATION_FAILED: (
        "The local bridge session could not be authenticated.",
        "Restart MCP and FreeCAD with the same local bridge session.",
        False,
    ),
    PublicErrorCode.PROTOCOL_MISMATCH: (
        "The MCP server and FreeCAD bridge are incompatible.",
        "Install matching CADForge components.",
        False,
    ),
    PublicErrorCode.UNSUPPORTED_RUNTIME_VERSION: (
        "The connected FreeCAD runtime is not supported by this release.",
        f"Use the validated FreeCAD {SUPPORTED_FREECAD_VERSION} runtime.",
        False,
    ),
    PublicErrorCode.REQUEST_TIMEOUT: (
        "The local bridge did not respond before the deadline.",
        "Retry once or request a smaller bounded result.",
        True,
    ),
    PublicErrorCode.RESPONSE_TOO_LARGE: (
        "The bounded public response could not fit the result ceiling.",
        "Request a smaller page or graph bound.",
        False,
    ),
    PublicErrorCode.MALFORMED_BRIDGE_RESPONSE: (
        "The local bridge returned an invalid typed response.",
        "Restart matching CADForge components and retry.",
        True,
    ),
    PublicErrorCode.CORRELATION_MISMATCH: (
        "The bridge response did not match the request correlation ID.",
        "Restart the local bridge and retry.",
        True,
    ),
    PublicErrorCode.INTERNAL_INVARIANT_FAILURE: (
        "CADForge could not safely complete the read-only request.",
        "Retry and use the request ID when reviewing local diagnostics.",
        False,
    ),
}
