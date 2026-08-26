"""Public MCP generation tools: capability discovery and design generation.

These are the first PUBLIC generation tools exposed through the CADForge MCP
server. They follow the same strict validation, bounded response, and error
envelope conventions as the frozen 006F read-only inspection tools.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class GenerationCapabilitiesInput(BaseModel):
    """Input for cadforge_generation_capabilities."""

    model_config = {"extra": "forbid"}


class GenerationCapabilitiesData(BaseModel):
    recipes: list[dict[str, Any]] = Field(default_factory=list)
    total: int = 0


class GenerationCapabilitiesToolResult(BaseModel):
    tool: str = "cadforge_generation_capabilities"
    request_id: str = ""
    ok: bool = True
    data: GenerationCapabilitiesData | None = None
    error: dict[str, Any] | None = None


class GenerateDesignInput(BaseModel):
    """Strict typed input for cadforge_generate."""

    model_config = {"extra": "forbid"}
    design_spec: dict[str, Any] = Field(description="Complete DesignSpec JSON")
    values: dict[str, float] | None = Field(default=None, description="Parameter overrides")


class GenerateDesignData(BaseModel):
    design_id: str = ""
    recipe_id: str = ""
    status: str = ""
    verification_summary: dict[str, Any] = Field(default_factory=dict)
    manifest_relative_path: str | None = None
    package_relative_path: str | None = None


class GenerateDesignToolResult(BaseModel):
    tool: str = "cadforge_generate"
    request_id: str = ""
    ok: bool = True
    data: GenerateDesignData | None = None
    error: dict[str, Any] | None = None


def generation_capabilities_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
) -> GenerationCapabilitiesToolResult:
    from opencad_generation.recipes import catalog

    del payload
    entries = catalog()
    return GenerationCapabilitiesToolResult(
        request_id=request_id,
        ok=True,
        data=GenerationCapabilitiesData(
            recipes=list(entries),
            total=len(entries),
        ),
    )


def _validate_design_spec_payload(payload: dict[str, Any]) -> Any:
    from opencad_designspec.spec import DesignSpec

    return DesignSpec.model_validate(payload)


def generate_design_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: Any | None = None,
    workspace_root: str | None = None,
) -> GenerateDesignToolResult:
    from opencad_generation.errors import GenerationError, GenerationErrorCode

    try:
        inputs = GenerateDesignInput.model_validate(payload)
    except Exception as exc:
        return GenerateDesignToolResult(
            request_id=request_id,
            ok=False,
            error={
                "code": "INVALID_DESIGN",
                "message": str(exc)[:300],
            },
        )

    try:
        spec = _validate_design_spec_payload(inputs.design_spec)
    except Exception as exc:
        return GenerateDesignToolResult(
            request_id=request_id,
            ok=False,
            error={"code": "INVALID_DESIGN", "message": str(exc)[:300]},
        )

    active_service = service
    if active_service is None:
        return GenerateDesignToolResult(
            request_id=request_id,
            ok=False,
            error={
                "code": "GENERATION_BACKEND_UNAVAILABLE",
                "message": "generation backend not configured",
            },
        )

    try:
        result = active_service.generate(
            spec,
            Path(workspace_root or "."),
            values=inputs.values,
        )
    except GenerationError as exc:
        code_map = {
            GenerationErrorCode.RECIPE_INFEASIBLE: "RECIPE_INFEASIBLE",
            GenerationErrorCode.RECIPE_NOT_FOUND: "UNSUPPORTED_RECIPE",
            GenerationErrorCode.SIDECAR_TIMEOUT: "HOST_BLOCKED",
            GenerationErrorCode.SIDECAR_DIED: "GENERATION_BACKEND_UNAVAILABLE",
            GenerationErrorCode.BACKEND_UNAVAILABLE: "GENERATION_BACKEND_UNAVAILABLE",
        }
        mapped = code_map.get(exc.code, "GENERATION_FAILED")
        return GenerateDesignToolResult(
            request_id=request_id,
            ok=False,
            error={"code": mapped, "message": exc.message[:300]},
        )
    except Exception:
        return GenerateDesignToolResult(
            request_id=request_id,
            ok=False,
            error={"code": "GENERATION_FAILED", "message": "internal generation error"},
        )

    pkg_rel = getattr(result, "package_relative_path", None)
    return GenerateDesignToolResult(
        request_id=request_id,
        ok=True,
        data=GenerateDesignData(
            design_id=result.design_id,
            recipe_id=result.recipe_id,
            status=result.status,
            verification_summary=result.verification.get("summary", {}),
            manifest_relative_path=result.manifest_relative_path,
            package_relative_path=pkg_rel,
        ),
    )


from pathlib import Path  # noqa: E402
