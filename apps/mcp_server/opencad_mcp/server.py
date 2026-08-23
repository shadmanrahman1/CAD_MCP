"""CADForge 006F public read-only MCP server."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Mapping
from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from opencad_mcp.health import build_health_check
from opencad_mcp.public_contract import (
    CADFORGE_ACTIVE_DOCUMENT,
    CADFORGE_CAPABILITIES,
    CADFORGE_DEPENDENCIES,
    CADFORGE_HEALTH,
    CADFORGE_INSPECT_OBJECT,
    CADFORGE_LIST_OBJECTS,
    ActiveDocumentCallResult,
    ActiveDocumentInput,
    ActiveDocumentToolResult,
    CapabilitiesCallResult,
    CapabilitiesInput,
    CapabilitiesToolResult,
    DependenciesCallResult,
    DependenciesInput,
    DependenciesToolResult,
    HealthCallResult,
    HealthInput,
    HealthToolResult,
    InspectObjectCallResult,
    InspectObjectInput,
    InspectObjectToolResult,
    ListObjectsCallResult,
    ListObjectsInput,
    ListObjectsToolResult,
)
from opencad_mcp.tools.public_readonly import (
    ReadOnlyPublicService,
    enforce_result_size,
    invalid_request_result,
    validate_input,
)

LOGGER = logging.getLogger("cadforge.mcp")
READ_ONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

mcp = FastMCP(
    "CADForge",
    instructions=(
        "CADForge 006G exposes exactly six bounded read-only FreeCAD inspection tools. "
        "Mutation, arbitrary Python, arbitrary property access, import, and export are unavailable."
    ),
    log_level="WARNING",
)


def health_check_tool() -> dict[str, Any]:
    """Legacy internal helper retained for frozen foundation tests."""
    return build_health_check().model_dump(mode="json")


def health_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: ReadOnlyPublicService | None = None,
) -> HealthToolResult:
    active_service = service or ReadOnlyPublicService.from_environment()
    try:
        inputs = validate_input(HealthInput, payload)
    except ValueError:
        return invalid_request_result(HealthToolResult, request_id)
    return enforce_result_size(active_service.health(request_id, inputs))


def capabilities_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: ReadOnlyPublicService | None = None,
) -> CapabilitiesToolResult:
    active_service = service or ReadOnlyPublicService.from_environment()
    try:
        inputs = validate_input(CapabilitiesInput, payload)
    except ValueError:
        return invalid_request_result(CapabilitiesToolResult, request_id)
    return enforce_result_size(active_service.capabilities(request_id, inputs))


def active_document_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: ReadOnlyPublicService | None = None,
) -> ActiveDocumentToolResult:
    active_service = service or ReadOnlyPublicService.from_environment()
    try:
        inputs = validate_input(ActiveDocumentInput, payload)
    except ValueError:
        return invalid_request_result(ActiveDocumentToolResult, request_id)
    return enforce_result_size(active_service.active_document(request_id, inputs))


def list_objects_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: ReadOnlyPublicService | None = None,
) -> ListObjectsToolResult:
    active_service = service or ReadOnlyPublicService.from_environment()
    try:
        inputs = validate_input(ListObjectsInput, payload)
    except ValueError:
        return invalid_request_result(ListObjectsToolResult, request_id)
    return enforce_result_size(active_service.list_objects(request_id, inputs))


def dependencies_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: ReadOnlyPublicService | None = None,
) -> DependenciesToolResult:
    active_service = service or ReadOnlyPublicService.from_environment()
    try:
        inputs = validate_input(DependenciesInput, payload)
    except ValueError:
        return invalid_request_result(DependenciesToolResult, request_id)
    return enforce_result_size(active_service.dependencies(request_id, inputs))


def inspect_object_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: ReadOnlyPublicService | None = None,
) -> InspectObjectToolResult:
    active_service = service or ReadOnlyPublicService.from_environment()
    try:
        inputs = validate_input(InspectObjectInput, payload)
    except ValueError:
        return invalid_request_result(InspectObjectToolResult, request_id)
    return enforce_result_size(active_service.inspect_object(request_id, inputs))


@mcp.tool(
    name=CADFORGE_HEALTH,
    title="Check CADForge health",
    description=(
        "Report layered local MCP, bridge, protocol, FreeCAD, dispatcher, and document health. "
        "This tool does not inspect or modify document content."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_health(detail: Any = "basic", *, ctx: Context) -> HealthCallResult:
    result = health_public_tool(
        _raw_arguments(ctx, {"detail": detail}),
        request_id=_correlation_id(ctx.request_id),
    )
    return _call_result(result)


@mcp.tool(
    name=CADFORGE_CAPABILITIES,
    title="Discover CADForge capabilities",
    description=(
        "Report the exact six-tool read-only surface, active safety bounds, compatibility, "
        "and unavailable future capabilities."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_capabilities(*, ctx: Context) -> CapabilitiesCallResult:
    result = capabilities_public_tool(
        _raw_arguments(ctx, {}),
        request_id=_correlation_id(ctx.request_id),
    )
    return _call_result(result)


@mcp.tool(
    name=CADFORGE_ACTIVE_DOCUMENT,
    title="Describe the active FreeCAD document",
    description=(
        "Return one typed active-document snapshot. This tool never opens, closes, saves, "
        "recomputes, imports, exports, or modifies a document."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_active_document(
    include_counts: Any = True,
    *,
    ctx: Context,
) -> ActiveDocumentCallResult:
    result = active_document_public_tool(
        _raw_arguments(ctx, {"include_counts": include_counts}),
        request_id=_correlation_id(ctx.request_id),
    )
    return _call_result(result)


@mcp.tool(
    name=CADFORGE_LIST_OBJECTS,
    title="List active-document objects",
    description=(
        "Return a deterministic, cursor-bound page of safe object summaries. This tool does "
        "not expose arbitrary properties, Python objects, or mutation controls."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_list_objects(
    cursor: Any = None,
    limit: Any = 50,
    *,
    ctx: Context,
) -> ListObjectsCallResult:
    result = list_objects_public_tool(
        _raw_arguments(ctx, {"cursor": cursor, "limit": limit}),
        request_id=_correlation_id(ctx.request_id),
    )
    return _call_result(result)


@mcp.tool(
    name=CADFORGE_DEPENDENCIES,
    title="Inspect direct FreeCAD dependencies",
    description=(
        "Return a bounded generic direct dependency graph. It does not report semantic "
        "hierarchy, geometry, design intent, or mutation impact."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_dependencies(
    depth: Any = 1,
    max_nodes: Any = 100,
    max_edges: Any = 100,
    *,
    ctx: Context,
) -> DependenciesCallResult:
    result = dependencies_public_tool(
        _raw_arguments(
            ctx,
            {"depth": depth, "max_nodes": max_nodes, "max_edges": max_edges},
        ),
        request_id=_correlation_id(ctx.request_id),
    )
    return _call_result(result)


@mcp.tool(
    name=CADFORGE_INSPECT_OBJECT,
    title="Inspect one FreeCAD object",
    description=(
        "Return bounded typed scalar properties for one current opaque object reference. "
        "Property selection, arbitrary access, geometry, and mutation are unavailable."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_inspect_object(object_ref: Any, *, ctx: Context) -> InspectObjectCallResult:
    result = inspect_object_public_tool(
        _raw_arguments(ctx, {"object_ref": object_ref}),
        request_id=_correlation_id(ctx.request_id),
    )
    return _call_result(result)


def _raw_arguments(ctx: Context, parsed: dict[str, Any]) -> dict[str, Any]:
    request = ctx.request_context.request
    params = getattr(request, "params", None)
    arguments = getattr(params, "arguments", None)
    if isinstance(arguments, Mapping):
        return dict(arguments)
    return parsed


def _correlation_id(raw_request_id: object) -> str:
    digest = hashlib.sha256(str(raw_request_id).encode("utf-8", errors="replace")).hexdigest()
    return "req_" + digest[:24]


PublicToolResult = (
    HealthToolResult
    | CapabilitiesToolResult
    | ActiveDocumentToolResult
    | ListObjectsToolResult
    | DependenciesToolResult
    | InspectObjectToolResult
)


def _call_result(result: PublicToolResult) -> CallToolResult:
    # Preserve strict tuple and datetime values for the SDK's output-model validation.
    # The MCP transport performs the final JSON serialization for clients.
    payload = result.model_dump(mode="python", by_alias=True)
    if result.ok:
        text = f"{result.tool} completed; request_id={result.request_id}"
    else:
        error = result.error
        code = error.code.value if error is not None else "INTERNAL_INVARIANT_FAILURE"
        text = f"{result.tool} failed with {code}; request_id={result.request_id}"
    LOGGER.info(
        "tool=%s request_id=%s ok=%s",
        result.tool,
        result.request_id,
        result.ok,
    )
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structuredContent=payload,
        isError=not result.ok,
    )


def _freeze_input_schema(tool_name: str, input_model: type[Any]) -> None:
    """Replace SDK-inferred Any schemas with the reviewed strict public schema."""

    tool = mcp._tool_manager._tools[tool_name]
    tool.parameters = input_model.model_json_schema()


for _tool_name, _input_model in (
    (CADFORGE_HEALTH, HealthInput),
    (CADFORGE_CAPABILITIES, CapabilitiesInput),
    (CADFORGE_ACTIVE_DOCUMENT, ActiveDocumentInput),
    (CADFORGE_LIST_OBJECTS, ListObjectsInput),
    (CADFORGE_DEPENDENCIES, DependenciesInput),
    (CADFORGE_INSPECT_OBJECT, InspectObjectInput),
):
    _freeze_input_schema(_tool_name, _input_model)


@mcp._mcp_server.call_tool(validate_input=False)
async def _dispatch_public_call(
    tool_name: str,
    arguments: dict[str, Any],
) -> CallToolResult:
    """Dispatch raw arguments so strict rejections use the public error envelope."""

    request_id = _correlation_id(mcp._mcp_server.request_context.request_id)
    if tool_name == CADFORGE_HEALTH:
        return _call_result(health_public_tool(arguments, request_id=request_id))
    if tool_name == CADFORGE_CAPABILITIES:
        return _call_result(capabilities_public_tool(arguments, request_id=request_id))
    if tool_name == CADFORGE_ACTIVE_DOCUMENT:
        return _call_result(active_document_public_tool(arguments, request_id=request_id))
    if tool_name == CADFORGE_LIST_OBJECTS:
        return _call_result(list_objects_public_tool(arguments, request_id=request_id))
    if tool_name == CADFORGE_DEPENDENCIES:
        return _call_result(dependencies_public_tool(arguments, request_id=request_id))
    if tool_name == CADFORGE_INSPECT_OBJECT:
        return _call_result(inspect_object_public_tool(arguments, request_id=request_id))
    return CallToolResult(
        content=[TextContent(type="text", text="Unknown CADForge public tool.")],
        isError=True,
    )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s %(message)s",
    )
    mcp.run()


if __name__ == "__main__":
    main()
