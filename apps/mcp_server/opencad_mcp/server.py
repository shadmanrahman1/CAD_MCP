"""CADForge 006F public read-only MCP server."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Mapping
from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations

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
from opencad_mcp.tools.public_generation import (
    GenerateDesignInput,
    GenerationCapabilitiesInput,
    generate_design_public_tool,
    generation_capabilities_public_tool,
)
from opencad_mcp.tools.public_readonly import (
    ReadOnlyPublicService,
    enforce_result_size,
    invalid_request_result,
    validate_input,
)

CADFORGE_GENERATION_CAPABILITIES = "cadforge_generation_capabilities"
CADFORGE_GENERATE = "cadforge_generate"
CADFORGE_HIERARCHY = "cadforge_hierarchy"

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
        "CADForge exposes nine bounded MCP tools: seven read-only FreeCAD inspection tools "
        "(health, capabilities, active_document, list_objects, dependencies, inspect_object, "
        "hierarchy) and two parametric 3D CAD generation and reverse-engineering tools "
        "(generation_capabilities, generate). Arbitrary Python execution is never exposed."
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


_WRITE_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
)


@mcp.tool(
    name=CADFORGE_GENERATION_CAPABILITIES,
    title="Discover CADForge generation capabilities",
    description=(
        "List validated parametric recipes and assemblies available for generation, "
        "including default parameters, ready-to-run example_design_spec payloads, and "
        "optional STEP/STL reverse-engineering via inspect_step_path."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_generation_capabilities(
    recipe_id: Any = None,
    inspect_step_path: Any = None,
    *,
    ctx: Context,
) -> CallToolResult:
    parsed: dict[str, Any] = {}
    if recipe_id is not None:
        parsed["recipe_id"] = recipe_id
    if inspect_step_path is not None:
        parsed["inspect_step_path"] = inspect_step_path
    result = generation_capabilities_public_tool(
        _raw_arguments(ctx, parsed),
        request_id=_correlation_id(ctx.request_id),
    )
    total = result.data.total if result.data is not None else 0
    return CallToolResult(
        content=[TextContent(type="text", text=f"{result.tool}; {total} recipes")],
        structuredContent=result.model_dump(mode="json", by_alias=True),
        isError=not result.ok,
    )


@mcp.tool(
    name=CADFORGE_GENERATE,
    title="Generate parametric CAD design",
    description=(
        "Submit a DesignSpec or declarative multi-part CSG specification (csg_parts) "
        "for 3D CAD generation. CADForge builds real B-Rep geometry, numerically verifies "
        "assertions, computes 3D printability & DFM reports, renders multi-angle shaded "
        "previews, exports STEP/STL/.FCStd packages, and can launch the 3D assembly "
        "visibly inside FreeCAD 1.1 on the user's desktop."
    ),
    annotations=_WRITE_ANNOTATIONS,
    structured_output=True,
)
def cadforge_generate(
    design_spec: Any = None,
    values: Any = None,
    reference_step_path: Any = None,
    csg_parts: Any = None,
    analyze_printability: Any = True,
    export_fcstd: Any = False,
    open_in_freecad_gui: Any = False,
    include_preview_images: Any = False,
    *,
    ctx: Context,
) -> CallToolResult:
    from opencad_mcp.tools.public_generation import generate_design_public_tool

    payload: dict[str, Any] = {}
    if design_spec is not None:
        payload["design_spec"] = design_spec
    if values is not None:
        payload["values"] = values
    if reference_step_path is not None:
        payload["reference_step_path"] = reference_step_path
    if csg_parts is not None:
        payload["csg_parts"] = csg_parts
    if analyze_printability is not True:
        payload["analyze_printability"] = analyze_printability
    if export_fcstd is not False:
        payload["export_fcstd"] = export_fcstd
    if open_in_freecad_gui is not False:
        payload["open_in_freecad_gui"] = open_in_freecad_gui
    if include_preview_images is not False:
        payload["include_preview_images"] = include_preview_images
    result = generate_design_public_tool(
        _raw_arguments(ctx, payload),
        request_id=_correlation_id(ctx.request_id),
    )
    return _format_generate_call_result(result)


def _format_generate_call_result(result: Any) -> CallToolResult:
    content_items: list[Any] = [
        TextContent(
            type="text",
            text=json.dumps(result.model_dump(mode="json", by_alias=True)),
        )
    ]
    if result.ok and result.data is not None:
        for img in getattr(result.data, "inline_previews_base64", ()):
            if isinstance(img, dict) and img.get("data_base64"):
                content_items.append(
                    ImageContent(
                        type="image",
                        data=str(img["data_base64"]),
                        mimeType=str(img.get("mime_type", "image/png")),
                    )
                )
    return CallToolResult(
        content=content_items,
        structuredContent=result.model_dump(mode="json", by_alias=True),
        isError=not result.ok,
    )


class HierarchyInput(CapabilitiesInput):
    """Strict empty input schema for cadforge_hierarchy."""


@mcp.tool(
    name=CADFORGE_HIERARCHY,
    title="Inspect FreeCAD document hierarchy",
    description=(
        "Return the bounded containment hierarchy of the active FreeCAD document. "
        "Shows App::Part, PartDesign::Body, Group, and standalone object structure "
        "separately from the computational dependency graph. Read-only."
    ),
    annotations=READ_ONLY_ANNOTATIONS,
    structured_output=True,
)
def cadforge_hierarchy(*, ctx: Context) -> CallToolResult:
    result = hierarchy_public_tool(
        _raw_arguments(ctx, {}),
        request_id=_correlation_id(ctx.request_id),
    )
    text = json.dumps(result, ensure_ascii=False)[:4096]
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structuredContent=result,
        isError=not bool(result.get("ok", False)),
    )


def hierarchy_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
) -> dict[str, Any]:
    """Extract bounded document hierarchy using in-process FreeCAD or the local bridge."""
    try:
        validate_input(HierarchyInput, payload)
    except ValueError:
        return {
            "tool": CADFORGE_HIERARCHY,
            "request_id": request_id,
            "ok": False,
            "error": {
                "code": "INVALID_REQUEST",
                "message": "The public tool request is invalid.",
            },
        }

    try:
        import FreeCAD  # type: ignore[import-not-found]  # noqa: PLC0415
        from opencad_freecad_adapter.hierarchy_adapter import extract_hierarchy
    except ImportError:
        FreeCAD = None  # type: ignore[assignment]
        extract_hierarchy = None  # type: ignore[assignment]

    if FreeCAD is not None and extract_hierarchy is not None:
        doc = getattr(FreeCAD, "ActiveDocument", None)
        if doc is None:
            return {
                "tool": CADFORGE_HIERARCHY,
                "request_id": request_id,
                "ok": False,
                "error": {"code": "NO_ACTIVE_DOCUMENT", "message": "no active document"},
            }

        object_id_map: dict[int, str] = {}
        for index, obj in enumerate(doc.Objects):
            object_id_map[id(obj)] = f"obj_{index:06d}"

        hierarchy = extract_hierarchy(doc, object_id_map)
        return {
            "tool": CADFORGE_HIERARCHY,
            "request_id": request_id,
            "ok": True,
            **hierarchy,
        }

    # Fallback: query the authenticated FreeCAD bridge if configured
    try:
        from opencad_freecad_adapter import BridgeClient, get_bridge_settings
        from opencad_freecad_adapter.hierarchy_adapter import classify_role

        settings = get_bridge_settings()
        client = BridgeClient(settings)
        try:
            outcome = client.get_hierarchy(request_id=request_id)
            if outcome.error is None and outcome.value is not None:
                return {
                    "tool": CADFORGE_HIERARCHY,
                    "request_id": request_id,
                    "ok": True,
                    **outcome.value.model_dump(),
                }
        except Exception:  # noqa: BLE001
            pass

        listed = client.list_objects(request_id=request_id)
        if listed.error is None and listed.value is not None:
            nodes = []
            root_ids = []
            for item in listed.value.objects:
                nodes.append(
                    {
                        "object_id": str(item.object_id),
                        "internal_name": item.internal_name,
                        "type_id": item.type_id,
                        "role": classify_role(item.type_id),
                        "children": [],
                    }
                )
                root_ids.append(item.internal_name)
            return {
                "tool": CADFORGE_HIERARCHY,
                "request_id": request_id,
                "ok": True,
                "schema_version": "cadforge.hierarchy/0.1",
                "document_ref": str(listed.value.document_id),
                "nodes": nodes,
                "edges": [],
                "root_ids": root_ids,
                "total_objects": listed.value.page.returned_count,
                "truncated": listed.value.truncation.truncated,
            }
    except Exception:  # noqa: BLE001
        pass

    return {
        "tool": CADFORGE_HIERARCHY,
        "request_id": request_id,
        "ok": False,
        "error": {"code": "NO_ACTIVE_DOCUMENT", "message": "FreeCAD not available"},
    }


def _raw_arguments(ctx: Context | None, parsed: dict[str, Any]) -> dict[str, Any]:
    if ctx is None:
        return parsed
    try:
        request = ctx.request_context.request
    except (AttributeError, LookupError, RuntimeError, ValueError):
        return parsed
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
    (CADFORGE_GENERATION_CAPABILITIES, GenerationCapabilitiesInput),
    (CADFORGE_GENERATE, GenerateDesignInput),
    (CADFORGE_HIERARCHY, HierarchyInput),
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
    if tool_name == CADFORGE_GENERATE:
        result = generate_design_public_tool(arguments, request_id=request_id)
        return _format_generate_call_result(result)

    if tool_name == CADFORGE_GENERATION_CAPABILITIES:
        result = generation_capabilities_public_tool(arguments, request_id=request_id)
        return CallToolResult(
            content=[
                TextContent(
                    type="text", text=json.dumps(result.model_dump(mode="json", by_alias=True))
                )
            ],
            structuredContent=result.model_dump(mode="json", by_alias=True),
            isError=not result.ok,
        )
    if tool_name == CADFORGE_HIERARCHY:
        hierarchy_result = hierarchy_public_tool(arguments, request_id=request_id)
        return CallToolResult(
            content=[
                TextContent(
                    type="text", text=json.dumps(hierarchy_result, ensure_ascii=False)[:4096]
                )
            ],
            structuredContent=hierarchy_result,
            isError=not bool(hierarchy_result.get("ok", False)),
        )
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
