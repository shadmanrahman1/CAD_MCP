"""Public MCP generation tools: capability discovery, reverse-engineering, and design generation.

These are the public generation tools exposed through the CADForge MCP server.
They follow strict input validation (`extra="forbid"`), explicit millimetre
units, bounded responses, and structured error envelopes.
"""

from __future__ import annotations

import base64
import importlib
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class GenerationCapabilitiesInput(BaseModel):
    """Input for cadforge_generation_capabilities."""

    model_config = {"extra": "forbid"}
    recipe_id: str | None = Field(
        default=None,
        description="Optional recipe_id (e.g. 'bracket/0.1') or family (e.g. 'bracket') filter.",
    )
    inspect_step_path: str | None = Field(
        default=None,
        description=(
            "Optional path to an existing .step/.stp/.stl/.3mf file to reverse-engineer "
            "into a starter DesignSpec and 3D printability report."
        ),
    )


class GenerationCapabilitiesData(BaseModel):
    recipes: list[dict[str, Any]] = Field(default_factory=list)
    total: int = 0
    sidecar_available: bool = False
    declarative_csg_supported: bool = True
    inspection_report: dict[str, Any] | None = None


class GenerationCapabilitiesToolResult(BaseModel):
    tool: str = "cadforge_generation_capabilities"
    request_id: str = ""
    ok: bool = True
    data: GenerationCapabilitiesData | None = None
    error: dict[str, Any] | None = None


class GenerateDesignInput(BaseModel):
    """Strict typed input for cadforge_generate."""

    model_config = {"extra": "forbid"}
    design_spec: dict[str, Any] | None = Field(
        default=None,
        description=(
            "Complete DesignSpec v0.1 JSON (units in mm). Optional when csg_parts is provided."
        ),
    )
    values: dict[str, float] | None = Field(
        default=None,
        description="Optional complete parameter override map in mm",
    )
    reference_step_path: str | None = Field(
        default=None,
        description=(
            "Optional path to a reference .step/.stl file to compare the generated B-Rep against"
        ),
    )
    csg_parts: list[dict[str, Any]] | None = Field(
        default=None,
        description=(
            "Optional declarative multi-part CSG & pattern specifications (CsgPartSpec) "
            "supporting box, cylinder, sphere, cone, hull_wedge, linear_pattern, and "
            "polar_pattern with explicit mm/deg transforms and RGB colors."
        ),
    )
    analyze_printability: bool = Field(
        default=True,
        description=(
            "Compute mathematical 3D printability and DFM analysis (watertightness, manifold "
            "topology, >45 deg overhang ratio, support needs, and PLA mass in grams)."
        ),
    )
    export_fcstd: bool = Field(
        default=False,
        description="Export a native FreeCAD .FCStd document alongside STEP and STL.",
    )
    open_in_freecad_gui: bool = Field(
        default=False,
        description=(
            "Launch FreeCAD GUI visibly on the user's interactive desktop with Gesture mouse "
            "rotation, per-part colors, and isometric FitAll framing."
        ),
    )
    include_preview_images: bool = Field(
        default=False,
        description=(
            "Include rendered 3D shaded PNG preview images inline in the MCP tool response "
            "for multimodal visual inspection."
        ),
    )


class GenerateDesignData(BaseModel):
    design_id: str = ""
    recipe_id: str = ""
    status: str = ""
    verification_summary: dict[str, Any] = Field(default_factory=dict)
    manifest_relative_path: str | None = None
    report_relative_path: str | None = None
    package_relative_path: str | None = None
    fcstd_relative_path: str | None = None
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    previews: list[dict[str, Any]] = Field(default_factory=list)
    inline_previews_base64: list[dict[str, str]] = Field(default_factory=list)
    reference_comparison: dict[str, Any] | None = None
    printability: dict[str, Any] | None = None
    freecad_gui_session: dict[str, Any] | None = None


class GenerateDesignToolResult(BaseModel):
    tool: str = "cadforge_generate"
    request_id: str = ""
    ok: bool = True
    data: GenerateDesignData | None = None
    error: dict[str, Any] | None = None


def discover_sidecar_executable() -> Path | None:
    """Discover a local build123d-mcp sidecar executable from env, venv, PATH, or spike venv."""
    if os.environ.get("CADFORGE_DISABLE_AUTO_SIDECAR", "").strip() in {"1", "true", "yes"}:
        return None

    candidates: list[Path] = []
    for env_key in ("CADFORGE_GENERATION_SIDECAR_EXE", "OPENCAD_SIDECAR_EXECUTABLE"):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            candidates.append(Path(raw))

    exe_name = "build123d-mcp.exe" if os.name == "nt" else "build123d-mcp"
    py_dir = Path(sys.executable).resolve().parent
    candidates.append(py_dir / exe_name)

    which_hit = shutil.which("build123d-mcp")
    if which_hit:
        candidates.append(Path(which_hit))

    repo_root = Path(__file__).resolve().parents[4]
    bin_subdirs = ("Scripts", "bin") if os.name == "nt" else ("bin", "Scripts")
    for venv_name in (".venv", ".sidecar-venv", ".spike-venv"):
        for sub in bin_subdirs:
            candidates.append(repo_root / venv_name / sub / exe_name)
    for sub in bin_subdirs:
        candidates.append(
            repo_root.parent / "external" / "cad-generation" / ".spike-venv" / sub / exe_name
        )

    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate.resolve()
        except OSError:
            continue
    return None


def resolve_default_workspace(workspace_root: str | Path | None = None) -> Path:
    """Resolve and create a safe workspace directory for sidecar execution."""
    if workspace_root is not None:
        root = Path(workspace_root).resolve()
    else:
        env_ws = (
            os.environ.get("CADFORGE_WORKSPACE_ROOT", "").strip()
            or os.environ.get("OPENCAD_WORKSPACE_ROOT", "").strip()
        )
        if env_ws:
            root = Path(env_ws).resolve()
        else:
            root = (Path.cwd() / ".cadforge-workspace").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _enrich_recipe_entry(entry: dict[str, str]) -> dict[str, Any]:
    from opencad_generation.recipes import _REGISTRY
    from opencad_generation.reverse_engineer import build_example_design_spec

    recipe_id = entry["recipe_id"]
    recipe = _REGISTRY.get(recipe_id)
    mod_name = recipe_id.split("/")[0].replace("-", "_")
    defaults: dict[str, float] = {}
    try:
        mod = importlib.import_module(f"opencad_generation.recipes.{mod_name}")
        if hasattr(mod, "default_parameters"):
            defaults = dict(mod.default_parameters())
    except Exception:  # noqa: BLE001
        defaults = {}

    observable: list[str] = []
    kind = "part"
    if recipe is not None:
        kind = recipe.kind
        try:
            observable = list(recipe.observable_parts(defaults))
        except Exception:  # noqa: BLE001
            observable = list(recipe.parts)

    example_spec: dict[str, Any] = {}
    try:
        example_spec = build_example_design_spec(recipe_id)
    except Exception:  # noqa: BLE001
        example_spec = {}

    return {
        **entry,
        "kind": kind,
        "units": "mm",
        "default_parameters": defaults,
        "observable_parts": observable,
        "example_design_spec": example_spec,
    }


def generation_capabilities_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    backend: Any | None = None,
    workspace_root: str | Path | None = None,
) -> GenerationCapabilitiesToolResult:
    from opencad_generation.recipes import catalog

    try:
        inputs = GenerationCapabilitiesInput.model_validate(payload)
    except Exception as exc:
        return GenerationCapabilitiesToolResult(
            request_id=request_id,
            ok=False,
            error={"code": "INVALID_REQUEST", "message": str(exc)[:300]},
        )

    entries = [_enrich_recipe_entry(dict(item)) for item in catalog()]
    if inputs.recipe_id:
        needle = inputs.recipe_id.strip().lower()
        entries = [
            e
            for e in entries
            if e["recipe_id"].lower() == needle
            or needle in [f.strip().lower() for f in str(e.get("families", "")).split(",")]
        ]

    sidecar_exe = discover_sidecar_executable()
    sidecar_available = backend is not None or sidecar_exe is not None

    inspection_dict: dict[str, Any] | None = None
    if inputs.inspect_step_path:
        from opencad_generation.backend import Build123dMcpBackend
        from opencad_generation.errors import GenerationError
        from opencad_generation.reverse_engineer import inspect_cad_file
        from opencad_generation.service import sidecar_config_for

        ws_root = resolve_default_workspace(workspace_root)
        owned_backend = False
        active_backend = backend
        if active_backend is None:
            if sidecar_exe is None:
                return GenerationCapabilitiesToolResult(
                    request_id=request_id,
                    ok=False,
                    error={
                        "code": "GENERATION_BACKEND_UNAVAILABLE",
                        "message": "sidecar executable is not configured for CAD inspection",
                    },
                )
            active_backend = Build123dMcpBackend(sidecar_config_for(sidecar_exe, ws_root))
            owned_backend = True
        try:
            report = inspect_cad_file(
                Path(inputs.inspect_step_path),
                backend=active_backend,
                workspace_root=ws_root,
            )
            inspection_dict = report.model_dump()
        except GenerationError as exc:
            return GenerationCapabilitiesToolResult(
                request_id=request_id,
                ok=False,
                error={"code": exc.code.value, "message": exc.message[:300]},
            )
        except Exception as exc:  # noqa: BLE001
            return GenerationCapabilitiesToolResult(
                request_id=request_id,
                ok=False,
                error={"code": "INSPECTION_FAILED", "message": str(exc)[:300]},
            )
        finally:
            if owned_backend and active_backend is not None:
                active_backend.close()

    return GenerationCapabilitiesToolResult(
        request_id=request_id,
        ok=True,
        data=GenerationCapabilitiesData(
            recipes=entries,
            total=len(entries),
            sidecar_available=sidecar_available,
            declarative_csg_supported=True,
            inspection_report=inspection_dict,
        ),
    )


def _validate_design_spec_payload(payload: dict[str, Any]) -> Any:
    from opencad_designspec.spec import DesignSpec

    return DesignSpec.model_validate(payload)


def _synthesize_custom_csg_design_spec(
    validated_parts: list[Any],
    raw_spec: dict[str, Any] | None,
) -> Any:
    from opencad_designspec.spec import DesignSpec

    if raw_spec is not None:
        return DesignSpec.model_validate(raw_spec)

    part_ids = [p.part_id.lower() for p in validated_parts]
    first_id = part_ids[0] if part_ids else "custom_part"
    spec_dict = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "custom-csg-assembly",
        "units": "mm",
        "family": "custom_csg",
        "description": "Declarative multi-part CSG assembly",
        "parameters": [
            {
                "name": "scale_factor",
                "description": "Nominal scale reference (mm)",
                "minimum": 0.5,
                "maximum": 1000.0,
                "default": 1.0,
            }
        ],
        "components": [
            {
                "component_id": first_id[:31],
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": ["scale_factor"],
            }
        ],
        "assertions": [
            {"assertion": "component_present", "target_component": p.part_id[:31]}
            for p in validated_parts[:16]
        ],
        "outputs": {"step": True, "stl": True, "preview_svg": True},
    }
    return DesignSpec.model_validate(spec_dict)


def generate_design_public_tool(
    payload: dict[str, Any],
    *,
    request_id: str,
    service: Any | None = None,
    workspace_root: str | Path | None = None,
) -> GenerateDesignToolResult:
    from opencad_generation.backend import Build123dMcpBackend
    from opencad_generation.declarative_csg import (
        CsgPartSpec,
        compile_declarative_csg_to_build123d,
    )
    from opencad_generation.errors import GenerationError, GenerationErrorCode
    from opencad_generation.recipes import Recipe
    from opencad_generation.service import GenerationService, sidecar_config_for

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

    if inputs.design_spec is None and not inputs.csg_parts:
        return GenerateDesignToolResult(
            request_id=request_id,
            ok=False,
            error={
                "code": "INVALID_DESIGN",
                "message": "Either design_spec or csg_parts must be provided.",
            },
        )

    validated_csg_parts: list[CsgPartSpec] = []
    part_styles: dict[str, dict[str, Any]] = {}
    if inputs.csg_parts is not None:
        if not inputs.csg_parts:
            return GenerateDesignToolResult(
                request_id=request_id,
                ok=False,
                error={"code": "INVALID_DESIGN", "message": "csg_parts cannot be empty."},
            )
        try:
            for item in inputs.csg_parts:
                part_spec = CsgPartSpec.model_validate(item)
                validated_csg_parts.append(part_spec)
                part_styles[part_spec.part_id] = {
                    "color_rgb": list(part_spec.color_rgb),
                    "transparency": part_spec.transparency,
                }
        except Exception as exc:
            return GenerateDesignToolResult(
                request_id=request_id,
                ok=False,
                error={"code": "INVALID_DESIGN", "message": str(exc)[:300]},
            )

    try:
        if validated_csg_parts:
            spec = _synthesize_custom_csg_design_spec(validated_csg_parts, inputs.design_spec)
        else:
            assert inputs.design_spec is not None
            spec = _validate_design_spec_payload(inputs.design_spec)
    except Exception as exc:
        return GenerateDesignToolResult(
            request_id=request_id,
            ok=False,
            error={"code": "INVALID_DESIGN", "message": str(exc)[:300]},
        )

    ws_root = resolve_default_workspace(workspace_root)
    active_service = service
    owned_service = False
    if active_service is None:
        sidecar_exe = discover_sidecar_executable()
        if sidecar_exe is not None:
            backend = Build123dMcpBackend(sidecar_config_for(sidecar_exe, ws_root))
            active_service = GenerationService(backend)
            owned_service = True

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
        if validated_csg_parts:
            assembly_target = "custom_assembly"
            csg_source = compile_declarative_csg_to_build123d(
                validated_csg_parts, assembly_target=assembly_target
            )
            obs_parts = tuple(p.part_id for p in validated_csg_parts) + (assembly_target,)
            custom_recipe = Recipe(
                recipe_id="custom-csg/0.1",
                families=frozenset({spec.family}),
                build_source=lambda _s, _v: csg_source,
                assembly_target=assembly_target,
                parts=obs_parts,
                kind="assembly" if len(validated_csg_parts) > 1 else "part",
                description="Declarative multi-part CSG assembly",
            )
            resolved = (
                spec.validate_values(inputs.values) if inputs.values else spec.default_values()
            )
            result = active_service._generate_from_source(
                spec=spec,
                recipe=custom_recipe,
                resolved=resolved,
                workspace_root=ws_root,
                source_text=csg_source,
            )
        else:
            result = active_service.generate(
                spec,
                ws_root,
                values=inputs.values,
            )

        ref_comparison: dict[str, Any] | None = None
        if inputs.reference_step_path:
            from opencad_generation import recipes
            from opencad_generation.reverse_engineer import compare_with_reference_step

            target_name = (
                "custom_assembly" if validated_csg_parts else recipes.select(spec).assembly_target
            )
            backend_obj = getattr(active_service, "_backend", None)
            if backend_obj is not None:
                ref_comparison = compare_with_reference_step(
                    backend=backend_obj,
                    generated_name=target_name,
                    reference_step_path=Path(inputs.reference_step_path),
                    workspace_root=ws_root,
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
    finally:
        if owned_service and active_service is not None:
            active_service.close()

    pkg_rel = getattr(result, "package_relative_path", None)
    manifest_rel = getattr(result, "manifest_relative_path", None)
    if pkg_rel is None and isinstance(manifest_rel, str):
        manifest_name = Path(manifest_rel).name
        if manifest_name.endswith("_manifest.json"):
            run_stem = manifest_name.removesuffix("_manifest.json")
            pkg_rel = f"package/{run_stem}"

    artifacts_list = [
        a.model_dump() if hasattr(a, "model_dump") else dict(a)
        for a in getattr(result, "artifacts", ())
    ]
    previews_list = [
        p.model_dump() if hasattr(p, "model_dump") else dict(p)
        for p in getattr(result, "previews", ())
    ]

    # Locate generated STL and STEP artifacts on disk
    stl_rel = next((a["relative_path"] for a in artifacts_list if a.get("kind") == "stl"), None)
    step_rel = next((a["relative_path"] for a in artifacts_list if a.get("kind") == "step"), None)
    stl_abs = (ws_root / stl_rel).resolve() if isinstance(stl_rel, str) else None
    step_abs = (ws_root / step_rel).resolve() if isinstance(step_rel, str) else None

    # Fallback pure-Python 3D shaded PNG previews if sidecar OpenGL previews were skipped/empty
    if not previews_list and stl_abs is not None and stl_abs.is_file():
        try:
            from opencad_generation.manifest import sha256_file
            from opencad_generation.shaded_preview import render_stl_to_png

            stem_prefix = stl_abs.stem
            for view_name in ("isometric", "front", "top", "right"):
                png_rel = f"previews/{stem_prefix}_{view_name}.png"
                png_abs = ws_root / png_rel
                render_stl_to_png(stl_abs, png_abs, view=view_name)
                if png_abs.is_file():
                    previews_list.append(
                        {
                            "view": view_name,
                            "format": "png",
                            "relative_path": png_rel,
                            "size_bytes": png_abs.stat().st_size,
                            "sha256": sha256_file(png_abs),
                        }
                    )
        except Exception:  # noqa: BLE001
            pass

    inline_previews: list[dict[str, str]] = []
    if inputs.include_preview_images:
        for prev in previews_list:
            rel_p = prev.get("relative_path")
            if isinstance(rel_p, str):
                abs_p = (ws_root / rel_p).resolve()
                if abs_p.is_file() and abs_p.suffix.lower() == ".png":
                    inline_previews.append(
                        {
                            "view": str(prev.get("view", "isometric")),
                            "mime_type": "image/png",
                            "data_base64": base64.b64encode(abs_p.read_bytes()).decode("ascii"),
                        }
                    )

    printability_dict: dict[str, Any] | None = None
    if inputs.analyze_printability and stl_abs is not None and stl_abs.is_file():
        try:
            from opencad_generation.printability import analyze_stl_printability

            printability_dict = analyze_stl_printability(stl_abs).model_dump()
        except Exception:  # noqa: BLE001
            printability_dict = None

    fcstd_rel: str | None = None
    gui_session: dict[str, Any] | None = None
    if (
        (inputs.export_fcstd or inputs.open_in_freecad_gui)
        and step_abs is not None
        and step_abs.is_file()
    ):
        try:
            from opencad_freecad_adapter.gui_launcher import (
                convert_step_to_fcstd,
                launch_freecad_on_interactive_desktop,
            )
            from opencad_generation.manifest import sha256_file

            candidate_rel = f"artifacts/{step_abs.stem}.FCStd"
            candidate_abs = (ws_root / candidate_rel).resolve()
            if convert_step_to_fcstd(
                step_abs,
                candidate_abs,
                design_id=result.design_id,
                part_styles=part_styles,
            ):
                fcstd_rel = candidate_rel
                artifacts_list.append(
                    {
                        "kind": "fcstd",
                        "relative_path": fcstd_rel,
                        "size_bytes": candidate_abs.stat().st_size,
                        "sha256": sha256_file(candidate_abs),
                    }
                )
            if inputs.open_in_freecad_gui:
                target_for_gui = candidate_abs if fcstd_rel is not None else step_abs
                gui_session = launch_freecad_on_interactive_desktop(
                    target_for_gui, part_styles=part_styles
                )
        except Exception as exc:  # noqa: BLE001
            if inputs.open_in_freecad_gui:
                gui_session = {"launched": False, "reason": str(exc)[:200]}

    return GenerateDesignToolResult(
        request_id=request_id,
        ok=True,
        data=GenerateDesignData(
            design_id=result.design_id,
            recipe_id=result.recipe_id,
            status=result.status,
            verification_summary=result.verification.get("summary", {}),
            manifest_relative_path=result.manifest_relative_path,
            report_relative_path=getattr(result, "report_relative_path", None),
            package_relative_path=pkg_rel,
            fcstd_relative_path=fcstd_rel,
            artifacts=artifacts_list,
            previews=previews_list,
            inline_previews_base64=inline_previews,
            reference_comparison=ref_comparison,
            printability=printability_dict,
            freecad_gui_session=gui_session,
        ),
    )
