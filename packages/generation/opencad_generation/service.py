"""Application-level generation+verification service: DesignSpec in, proof out."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from opencad_designspec.spec import DesignSpec

from opencad_generation import recipes
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.manifest import (
    ArtifactRecord,
    build_manifest,
    sha256_file,
    sha256_text,
    write_manifest,
)
from opencad_generation.observations import GeometryObservations
from opencad_generation.paths import prepare_workspace, resolve_artifact_path
from opencad_generation.plan import compile_plan
from opencad_generation.recipes import Recipe
from opencad_generation.tolerance import VOLUME_RELATIVE_TOLERANCE


@dataclass(frozen=True)
class GenerationResult:
    status: str
    design_id: str
    recipe_id: str
    backend_name: str
    parameters: dict[str, float]
    verification: dict[str, Any]
    artifacts: tuple[ArtifactRecord, ...]
    warnings: tuple[str, ...]
    manifest_relative_path: str | None
    report_relative_path: str | None


class GenerationService:
    """Reusable orchestrator over one registered recipe set and one backend."""

    def __init__(self, backend: Any) -> None:
        self._backend = backend
        from opencad_generation.recipes import bracket as _bracket_recipe

        assert _bracket_recipe.RECIPE_ID
        from opencad_generation.recipes import table as _table_recipe

        assert _table_recipe.RECIPE_ID

    def ensure_started(self) -> None:
        if not self._backend.health():
            self._backend.start()
            self._backend.warmup()

    def close(self) -> None:
        self._backend.close()

    def generate(
        self,
        spec: DesignSpec,
        workspace_root: Path,
        values: dict[str, float] | None = None,
    ) -> GenerationResult:
        recipe = recipes.select(spec)
        resolved = spec.validate_values(values) if values is not None else spec.default_values()
        source_text = recipe.build_source(spec, resolved)

        root = prepare_workspace(Path(workspace_root))
        run_name = _timestamped_run_name(root, spec.design_id, _assembly_target(recipe))

        source_relative = f"source/{run_name}_source.py"
        source_path = resolve_artifact_path(root, source_relative)
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(source_text.encode("utf-8"))

        assembly_target = _assembly_target(recipe)
        step_relative = f"artifacts/{run_name}_{assembly_target}.step"
        stl_relative = f"artifacts/{run_name}_{assembly_target}.stl"
        step_absolute = resolve_artifact_path(root, step_relative)
        stl_absolute = resolve_artifact_path(root, stl_relative)
        report_relative = f"verification/{run_name}_report.json"
        manifest_relative = f"manifests/{run_name}_manifest.json"

        self.ensure_started()
        versions = getattr(self._backend, "versions", None)

        generation = self._backend.generate_parts(
            source_text,
            _expected_parts(recipe),
            (
                (assembly_target, step_absolute, "step"),
                (assembly_target, stl_absolute, "stl"),
            ),
            validation_target=assembly_target,
        )

        observation_targets = tuple(dict.fromkeys((*_expected_parts(recipe), assembly_target)))
        try:
            observations: GeometryObservations = self._backend.observe(
                observation_targets, hole_target=assembly_target
            )
        except GenerationError as exc:
            if exc.code in {
                GenerationErrorCode.SIDECAR_TIMEOUT,
                GenerationErrorCode.SIDECAR_DIED,
                GenerationErrorCode.BACKEND_UNAVAILABLE,
            }:
                raise GenerationError(
                    GenerationErrorCode.VERIFICATION_INFRASTRUCTURE_FAILED,
                    f"verification could not observe the generated geometry: {exc.message}",
                ) from exc
            raise
        del generation

        plan = compile_plan(spec, recipe.recipe_id, volume_target=assembly_target)
        from opencad_generation.evaluator import evaluate_plan
        from opencad_generation.report import build_report, serialize_report

        benchmark = _volume_benchmark_for(recipe, resolved, assembly_target)
        results = evaluate_plan(
            plan,
            observations,
            volume_benchmark=benchmark,
            relative_volume_tolerance=VOLUME_RELATIVE_TOLERANCE,
        )
        report = build_report(
            plan=plan,
            results=results,
            versions=versions,
            validity_note=observations.validity_note,
        )
        report_path = resolve_artifact_path(root, report_relative)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_bytes = serialize_report(report).encode("utf-8")
        report_path.write_bytes(report_bytes)

        artifacts = tuple(
            ArtifactRecord(
                kind=kind,
                relative_path=str(relative),
                size_bytes=absolute.stat().st_size,
                sha256=sha256_file(absolute),
            )
            for kind, relative, absolute in (
                ("step", step_relative, step_absolute),
                ("stl", stl_relative, stl_absolute),
            )
        )
        verification_block = {
            "report_schema": report["verification_schema"],
            "overall_status": report["overall_status"],
            "relative_path": report_relative,
            "sha256": sha256_bytes(report_bytes),
        }
        manifest = build_manifest(
            designspec_schema=spec.schema_version,
            design_id=spec.design_id,
            recipe_id=recipe.recipe_id,
            versions=versions,
            parameters=resolved,
            source_relative=source_relative,
            source_sha256=sha256_text(source_text),
            artifacts=artifacts,
            backend_valid=bool(observations.backend_valid),
            validation_summary=observations.validity_note,
            gate_depth_note="in_process_mode_gate_depth_recorded_in_validation_summary",
            measurements={"verification_summary": report["summary"]},
            timestamp_utc=_utc_now_compact(),
            verification=verification_block,
        )
        manifest_path = resolve_artifact_path(root, manifest_relative)
        write_manifest(manifest_path, manifest)

        overall = report["overall_status"]
        if overall == "pass":
            status = "GENERATED_AND_VERIFIED"
        elif overall == "fail":
            status = "GENERATED_BUT_VERIFICATION_FAILED"
        else:
            status = "GENERATED_BUT_VERIFICATION_INCOMPLETE"

        return GenerationResult(
            status=status,
            design_id=spec.design_id,
            recipe_id=recipe.recipe_id,
            backend_name=getattr(versions, "backend_name", "build123d-mcp"),
            parameters=dict(sorted(resolved.items())),
            verification={
                "overall_status": overall,
                "summary": report["summary"],
                "assertions": report["assertions"],
            },
            artifacts=artifacts,
            warnings=tuple(report["warnings"]),
            manifest_relative_path=manifest_relative,
            report_relative_path=report_relative,
        )


def _assembly_target(recipe: Recipe) -> str:
    if recipe.recipe_id == "table-v0.1":
        return "table"
    return _expected_parts(recipe)[-1]


def _expected_parts(recipe: Recipe) -> tuple[str, ...]:
    if recipe.recipe_id == "table-v0.1":
        from opencad_generation.recipes.table import expected_parts

        return expected_parts()
    from opencad_generation.recipes.bracket import expected_parts

    return expected_parts()


def _volume_benchmark_for(
    recipe: Recipe, values: dict[str, float], target: str
) -> tuple[str, float] | None:
    if recipe.recipe_id == "table-v0.1":
        from opencad_generation.recipes.table import expected_volume

        return (target, expected_volume(values))
    if recipe.recipe_id == "bracket-v0.1":
        from opencad_generation.recipes.bracket import expected_volume

        return (target, expected_volume(values))
    return None


def _timestamped_run_name(root: Path, design_id: str, assembly_target: str) -> str:
    stamp = _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%S")
    base = f"{design_id}-{stamp}"
    candidate = base
    suffix = 0
    while any(
        (root / folder / f"{candidate}{tail}").exists()
        for folder, tail in (
            ("source", "_source.py"),
            ("artifacts", f"_{assembly_target}.step"),
            ("manifests", "_manifest.json"),
            ("verification", "_report.json"),
        )
    ):
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


def _utc_now_compact() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(payload: bytes) -> str:
    import hashlib

    return hashlib.sha256(payload).hexdigest()


def sidecar_config_for(executable: Path, workspace_root: Path) -> Any:
    """Standard reviewed launch configuration for one owned sidecar."""
    from opencad_generation.sidecar import SidecarConfig

    return SidecarConfig(
        executable=Path(executable),
        working_directory=Path(workspace_root),
        extra_arguments=("--in-process", "--exec-timeout", "90"),
        request_timeout_s=300.0,
    )


__all__ = [
    "GenerationResult",
    "GenerationService",
    "sidecar_config_for",
]
