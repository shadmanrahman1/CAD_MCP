"""Application-level generation service: DesignSpec in, verified artifacts out."""

from __future__ import annotations

import datetime as _dt
from collections.abc import Mapping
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
from opencad_generation.paths import prepare_workspace, resolve_artifact_path
from opencad_generation.recipes.table import expected_parts as table_expected_parts
from opencad_generation.recipes.table import expected_volume
from opencad_generation.sidecar import SidecarConfig

DIMENSION_TOLERANCE_MM = 1e-6
VOLUME_RELATIVE_TOLERANCE = 1e-6


@dataclass(frozen=True)
class GenerationResult:
    status: str
    design_id: str
    recipe_id: str
    backend_name: str
    parameters: dict[str, float]
    measurements: dict[str, Any]
    validation: dict[str, Any]
    artifacts: tuple[ArtifactRecord, ...]
    warnings: tuple[str, ...]
    manifest_relative_path: str | None


class GenerationService:
    """Reusable orchestrator over one registered recipe set and one backend."""

    def __init__(self, backend: Any) -> None:
        self._backend = backend
        from opencad_generation.recipes import table as _table_recipe

        assert _table_recipe.RECIPE_ID  # force registration at service construction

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
        run_name = _timestamped_run_name(root, spec.design_id)

        source_relative = f"source/{run_name}_source.py"
        source_path = resolve_artifact_path(root, source_relative)
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(source_text.encode("utf-8"))

        step_relative = f"artifacts/{run_name}_table.step"
        stl_relative = f"artifacts/{run_name}_table.stl"
        step_absolute = resolve_artifact_path(root, step_relative)
        stl_absolute = resolve_artifact_path(root, stl_relative)
        manifest_relative = f"manifests/{run_name}_manifest.json"

        self.ensure_started()
        versions = getattr(self._backend, "versions", None)
        generation = self._backend.generate_parts(
            source_text,
            table_expected_parts(),
            (("table", step_absolute, "step"), ("table", stl_absolute, "stl")),
            validation_target="table",
        )

        measurements = _measure_table(resolved, generation)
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
        validation = {
            "backend_valid": bool(generation.backend_valid),
            "summary": generation.validation_summary,
            "gate_depth": generation.gate_depth_note,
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
            backend_valid=validation["backend_valid"],
            validation_summary=validation["summary"],
            gate_depth_note=validation["gate_depth"],
            measurements=measurements,
            timestamp_utc=_utc_now_compact(),
        )
        manifest_path = resolve_artifact_path(root, manifest_relative)
        write_manifest(manifest_path, manifest)

        return GenerationResult(
            status="generated",
            design_id=spec.design_id,
            recipe_id=recipe.recipe_id,
            backend_name=getattr(versions, "backend_name", "build123d-mcp"),
            parameters=dict(sorted(resolved.items())),
            measurements=measurements,
            validation=validation,
            artifacts=artifacts,
            warnings=(generation.gate_depth_note,),
            manifest_relative_path=manifest_relative,
        )


def _measure_table(values: Mapping[str, float], generation: Any) -> dict[str, Any]:
    length = values["length"]
    width = values["width"]
    height = values["height"]
    top = values["top_thickness"]

    table_dims = generation.measurements_by_part.get("table", {})
    tabletop_dims = generation.measurements_by_part.get("tabletop", {})
    checks: dict[str, float] = {
        "length_mm": length,
        "width_mm": width,
        "height_mm": height,
        "top_thickness_mm": top,
    }
    measured: dict[str, float | None] = {
        "length_mm": table_dims.get("length"),
        "width_mm": table_dims.get("width"),
        "height_mm": table_dims.get("height"),
        "top_thickness_mm": tabletop_dims.get("height"),
    }
    for key, expected_value in checks.items():
        actual = measured[key]
        if actual is None:
            raise GenerationError(
                GenerationErrorCode.MEASUREMENT_PARSE_FAILED,
                f"backend did not expose a measurable {key}",
            )
        if abs(actual - float(expected_value)) > DIMENSION_TOLERANCE_MM:
            raise GenerationError(
                GenerationErrorCode.DIMENSION_MISMATCH,
                f"{key} measured {actual!r} but {expected_value!r} was requested",
            )

    leg_count = sum(1 for name in generation.part_names if name.startswith("leg_"))
    volume = generation.volume_by_part.get("table")
    expected_volume_value = expected_volume(dict(values))
    if volume is None or abs(volume - expected_volume_value) > max(
        1e-6 * expected_volume_value, 1e-4
    ):
        raise GenerationError(
            GenerationErrorCode.DIMENSION_MISMATCH,
            "aggregate solid volume does not match the analytic expectation",
        )
    return {
        "overall": {
            "length_mm": measured["length_mm"],
            "width_mm": measured["width_mm"],
            "height_mm": measured["height_mm"],
        },
        "top_thickness_mm": measured["top_thickness_mm"],
        "leg_count": leg_count,
        "volume_table_mm3": volume,
        "expected_volume_mm3": expected_volume_value,
        "tolerance_dimension_mm": DIMENSION_TOLERANCE_MM,
        "tolerance_volume_relative": VOLUME_RELATIVE_TOLERANCE,
    }


def _timestamped_run_name(root: Path, design_id: str) -> str:
    stamp = _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%S")
    base = f"{design_id}-{stamp}"
    candidate = base
    suffix = 0
    while any(
        (root / folder / f"{candidate}{tail}").exists()
        for folder, tail in (
            ("source", "_source.py"),
            ("artifacts", "_table.step"),
            ("manifests", "_manifest.json"),
        )
    ):
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


def _utc_now_compact() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


__all__ = [
    "DIMENSION_TOLERANCE_MM",
    "GenerationResult",
    "GenerationService",
]


def sidecar_config_for(executable: Path, workspace_root: Path) -> SidecarConfig:
    """Standard reviewed launch configuration for one owned sidecar."""
    return SidecarConfig(
        executable=Path(executable),
        working_directory=Path(workspace_root),
        extra_arguments=("--in-process", "--exec-timeout", "90"),
        request_timeout_s=300.0,
    )
