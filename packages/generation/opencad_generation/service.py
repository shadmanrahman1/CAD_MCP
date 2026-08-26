"""Application-level generation+verification service with bounded repair."""

from __future__ import annotations

import datetime as _dt
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from opencad_designspec.spec import DesignSpec
from opencad_protocol.validation import ProtocolValidationError

from opencad_generation import recipes
from opencad_generation.attempts import (
    AttemptRecord,
    PreviewRecord,
    new_attempt_id,
    write_attempt_index,
    write_attempt_record,
)
from opencad_generation.design_package import (
    PACKAGE_MANIFEST_NAME,
    generate_readme,
    write_package_manifest,
)
from opencad_generation.design_package import (
    build_inventory as build_inventory_safe,
)
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.hashing import design_spec_sha256, sha256_canonical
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
from opencad_generation.protocols import RepairProvider
from opencad_generation.recipes import Recipe
from opencad_generation.repair import (
    FailedAssertionView,
    RepairContext,
    RepairProposal,
    validate_proposal_for_context,
)

PREVIEW_VIEWS: dict[str, str] = {
    "isometric": "iso",
    "front": "front",
    "top": "top",
    "right": "side",
}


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
    attempt_id: str | None = None
    source_relative_path: str | None = None
    source_sha256: str | None = None
    previews: tuple[PreviewRecord, ...] = ()
    overall_status: str | None = None
    report_sha256: str | None = None


@dataclass(frozen=True)
class RepairWorkflowResult:
    state: str
    reason: str | None
    design_spec_sha256: str
    attempts: tuple[dict[str, Any], ...]
    final_result: GenerationResult | None
    attempts_index_relative_path: str | None


class GenerationService:
    """Reusable orchestrator over one registered recipe set and one backend."""

    def __init__(self, backend: Any) -> None:
        self._backend = backend
        self._state_lock = threading.Lock()
        self._current_workspace_root: Path | None = None
        self._preview_warnings: tuple[str, ...] = ()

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
        run_name = _timestamped_run_name(root, spec.design_id, recipe.assembly_target)
        result = self._generate_from_source(
            spec=spec,
            recipe=recipe,
            resolved=resolved,
            workspace_root=root,
            source_text=source_text,
            run_hint=run_name,
        )
        self._build_design_package(
            spec=spec,
            recipe=recipe,
            resolved=resolved,
            root=root,
            run_name=run_name,
            result=result,
            status=result.status,
            report_summary=result.verification.get("summary", {}),
        )
        return result

    def run_with_repair(
        self,
        spec: DesignSpec,
        workspace_root: Path,
        values: dict[str, float] | None = None,
        *,
        repair_provider: RepairProvider,
        max_repairs: int = 2,
    ) -> RepairWorkflowResult:
        if max_repairs < 0 or max_repairs > 5:
            raise GenerationError(
                GenerationErrorCode.REPAIR_PROPOSAL_INVALID,
                "repair budget outside the reviewed policy range",
            )
        recipe = recipes.select(spec)
        resolved = spec.validate_values(values) if values is not None else spec.default_values()
        initial_source = recipe.build_source(spec, resolved)
        root = prepare_workspace(Path(workspace_root))
        spec_hash = design_spec_sha256(spec)

        attempts: list[dict[str, Any]] = []
        records: list[tuple[AttemptRecord, GenerationResult]] = []
        parent_id: str | None = None
        proposal: RepairProposal | None = None
        proposal_sha: str | None = None
        state: str | None = None
        reason: str | None = None

        for slot in range(max_repairs + 1):
            is_initial = slot == 0
            source_text = (
                initial_source
                if is_initial
                else (proposal.replacement_source if proposal is not None else "")
            )
            attempt_id = new_attempt_id()
            run_name = _timestamped_run_name(root, spec.design_id, recipe.assembly_target)
            try:
                result = self._generate_from_source(
                    spec=spec,
                    recipe=recipe,
                    resolved=resolved,
                    workspace_root=root,
                    source_text=source_text,
                    run_hint=run_name,
                    attempt_id=attempt_id,
                    parent_attempt_id=parent_id,
                    repair_proposal_sha256=None if is_initial else proposal_sha,
                )
            except GenerationError as exc:
                if is_initial:
                    raise
                failed_result = GenerationResult(
                    status="GENERATION_FAILED",
                    design_id=spec.design_id,
                    recipe_id=recipe.recipe_id,
                    backend_name="build123d-mcp",
                    parameters=dict(sorted(resolved.items())),
                    verification={
                        "overall_status": "failed",
                        "summary": {},
                        "assertions": [],
                    },
                    artifacts=(),
                    warnings=(f"{exc.code.value}: {exc.message}",),
                    manifest_relative_path=None,
                    report_relative_path=None,
                    attempt_id=attempt_id,
                    source_relative_path=f"source/{run_name}_source.py",
                    source_sha256=sha256_text(source_text),
                    previews=(),
                    overall_status="failed",
                )
                record = self._attempt_record(
                    result=failed_result,
                    attempt_id=attempt_id,
                    parent_attempt_id=parent_id,
                    spec=spec,
                    spec_hash=spec_hash,
                    recipe=recipe,
                    repair_proposal_sha256=None if is_initial else proposal_sha,
                    execution_failure=exc,
                )
                record_sha = write_attempt_record(
                    resolve_artifact_path(root, f"attempts/{attempt_id}.json"), record
                )
                attempts.append(
                    {
                        "attempt_id": attempt_id,
                        "parent_attempt_id": parent_id,
                        "record_relative_path": f"attempts/{attempt_id}.json",
                        "record_sha256": record_sha,
                        "status": record.status,
                    }
                )
                state = "REPAIR_EXECUTION_FAILURE"
                reason = f"{exc.code.value}: {exc.message}"
                break

            record = self._attempt_record(
                result=result,
                attempt_id=attempt_id,
                parent_attempt_id=parent_id,
                spec=spec,
                spec_hash=spec_hash,
                recipe=recipe,
                repair_proposal_sha256=None if is_initial else proposal_sha,
            )
            record_sha = write_attempt_record(
                resolve_artifact_path(root, f"attempts/{attempt_id}.json"), record
            )
            attempts.append(
                {
                    "attempt_id": attempt_id,
                    "parent_attempt_id": parent_id,
                    "record_relative_path": f"attempts/{attempt_id}.json",
                    "record_sha256": record_sha,
                    "status": record.status,
                }
            )
            records.append((record, result))

            if result.status == "GENERATED_AND_VERIFIED":
                state = "VERIFIED_FIRST_ATTEMPT" if is_initial else "VERIFIED_AFTER_REPAIR"
                break
            failure_class = (
                "VERIFICATION_NOT_EVALUABLE"
                if result.overall_status == "not_verified"
                else "VERIFICATION_FAILURE"
            )
            if slot == max_repairs:
                state = "REPAIR_BUDGET_EXHAUSTED"
                reason = failure_class
                break

            context = self._build_context(
                result=result, record=record, spec_hash=spec_hash, recipe=recipe
            )
            try:
                proposal = repair_provider.provide(context)
            except ProtocolValidationError as exc:
                state = "REPAIR_PROPOSAL_REJECTED"
                reason = str(exc)
                break
            except Exception as exc:  # noqa: BLE001 - provider must not crash the loop
                state = "REPAIR_PROPOSAL_REJECTED"
                reason = f"provider raised {type(exc).__name__}"
                break
            if proposal is None:
                state = "REPAIR_NO_PROPOSAL"
                reason = failure_class
                break
            try:
                validate_proposal_for_context(proposal, context)
            except ProtocolValidationError as exc:
                state = "REPAIR_PROPOSAL_REJECTED"
                reason = str(exc)
                break

            proposal_sha = sha256_canonical(proposal.model_dump())
            self._persist_proposal(root, attempt_id, proposal, proposal_sha)
            parent_id = attempt_id

        assert state is not None
        index_relative: str | None = None
        final_record, final_result = records[-1] if records else (None, None)
        if attempts:
            index_relative = "attempts/index.json"
            index_sha = write_attempt_index(
                resolve_artifact_path(root, index_relative),
                design_id=spec.design_id,
                design_spec_sha256=spec_hash,
                entries=list(attempts),
            )
            if final_result is not None and final_result.manifest_relative_path:
                self._attach_attempt_index(
                    root, final_result.manifest_relative_path, index_relative, index_sha
                )
        del final_record
        return RepairWorkflowResult(
            state=state,
            reason=reason,
            design_spec_sha256=spec_hash,
            attempts=tuple(attempts),
            final_result=final_result,
            attempts_index_relative_path=index_relative,
        )

    def _persist_proposal(
        self, root: Path, attempt_id: str, proposal: RepairProposal, proposal_sha: str
    ) -> None:
        path = resolve_artifact_path(root, f"proposals/{attempt_id}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = (
            json.dumps(
                proposal.model_dump(), ensure_ascii=True, sort_keys=True, separators=(",", ":")
            )
            + "\n"
        )
        path.write_bytes(payload.encode("utf-8"))
        assert sha256_canonical(proposal.model_dump()) == proposal_sha

    def _attach_attempt_index(
        self, root: Path, manifest_relative: str, index_relative: str, index_sha: str
    ) -> None:
        import json

        manifest_path = resolve_artifact_path(root, manifest_relative)
        manifest = json.loads(manifest_path.read_bytes().decode("utf-8"))
        manifest["attempt_index"] = {
            "relative_path": index_relative,
            "sha256": index_sha,
        }
        write_manifest(manifest_path, manifest)

    def _build_context(
        self,
        *,
        result: GenerationResult,
        record: AttemptRecord,
        spec_hash: str,
        recipe: Recipe,
    ) -> RepairContext:
        failed = [
            FailedAssertionView(
                assertion_id=item["assertion_id"],
                kind=item["kind"],
                target=item["target"],
                expected=item["expected"],
                actual=item["actual"],
                absolute_error=item["absolute_error"],
            )
            for item in result.verification.get("assertions", [])
            if item["status"] != "pass"
        ]
        versions = getattr(self._backend, "versions", None)
        return RepairContext(
            design_id=result.design_id,
            design_spec_sha256=spec_hash,
            recipe_id=recipe.recipe_id,
            attempt_id=result.attempt_id or "",
            parent_source_sha256=result.source_sha256 or "",
            source_text=self._load_source_text(result.source_relative_path),
            failed_assertions=tuple(failed),
            verification_overall=result.overall_status or "",
            preview_relative_paths=tuple(p.relative_path for p in result.previews),
            backend_name=getattr(versions, "backend_name", ""),
            build123d_version=getattr(versions, "build123d_version", ""),
            ocp_version=getattr(versions, "ocp_version", ""),
        )

    def _load_source_text(self, relative: str | None) -> str:
        if relative is None:
            return ""
        root = self._current_workspace_root
        if root is None:
            return ""
        return resolve_artifact_path(root, relative).read_text(encoding="utf-8")

    def _attempt_record(
        self,
        *,
        result: GenerationResult,
        attempt_id: str,
        parent_attempt_id: str | None,
        spec: DesignSpec,
        spec_hash: str,
        recipe: Recipe,
        repair_proposal_sha256: str | None,
        execution_failure: Exception | None = None,
    ) -> AttemptRecord:
        failure_class = None
        if execution_failure is not None:
            failure_class = "REPAIR_EXECUTION_FAILURE"
        elif result.status != "GENERATED_AND_VERIFIED":
            failure_class = (
                "VERIFICATION_NOT_EVALUABLE"
                if result.overall_status == "not_verified"
                else "VERIFICATION_FAILURE"
            )
        return AttemptRecord(
            attempt_id=attempt_id,
            parent_attempt_id=parent_attempt_id,
            design_id=result.design_id,
            design_spec_sha256=spec_hash,
            recipe_id=recipe.recipe_id,
            status=result.status,
            source_relative_path=result.source_relative_path or "",
            source_sha256=result.source_sha256 or "",
            artifacts=tuple(a.model_dump() for a in result.artifacts),
            verification_report_relative_path=result.report_relative_path,
            verification_report_sha256=result.report_sha256,
            verification_overall=result.overall_status,
            previews=tuple(result.previews),
            failure_classification=failure_class,
            repair_proposal_sha256=repair_proposal_sha256,
            backend_name=result.backend_name,
            upstream_pin=getattr(getattr(self._backend, "versions", None), "upstream_pin", None),
        )

    def _generate_from_source(
        self,
        *,
        spec: DesignSpec,
        recipe: Recipe,
        resolved: dict[str, float],
        workspace_root: Path,
        source_text: str,
        run_hint: str | None = None,
        attempt_id: str | None = None,
        parent_attempt_id: str | None = None,
        repair_proposal_sha256: str | None = None,
    ) -> GenerationResult:
        del parent_attempt_id, repair_proposal_sha256
        root = prepare_workspace(workspace_root)
        self._current_workspace_root = root
        attempt_id = attempt_id or new_attempt_id()
        run_name = run_hint or _timestamped_run_name(root, spec.design_id, recipe.assembly_target)

        source_relative = f"source/{run_name}_source.py"
        source_path = resolve_artifact_path(root, source_relative)
        source_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(source_text.encode("utf-8"))

        assembly_target = recipe.assembly_target
        step_relative = f"artifacts/{run_name}_{assembly_target}.step"
        stl_relative = f"artifacts/{run_name}_{assembly_target}.stl"
        step_absolute = resolve_artifact_path(root, step_relative)
        stl_absolute = resolve_artifact_path(root, stl_relative)
        report_relative = f"verification/{run_name}_report.json"
        manifest_relative = f"manifests/{run_name}_manifest.json"

        self.ensure_started()
        versions = getattr(self._backend, "versions", None)

        self._backend.generate_parts(
            source_text,
            recipe.observable_parts(resolved),
            (
                (assembly_target, step_absolute, "step"),
                (assembly_target, stl_absolute, "stl"),
            ),
            validation_target=assembly_target,
        )
        observation_targets = tuple(
            dict.fromkeys((*recipe.observable_parts(resolved), assembly_target))
        )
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

        plan = compile_plan(spec, recipe.recipe_id, volume_target=assembly_target)
        from opencad_generation.evaluator import evaluate_plan
        from opencad_generation.report import build_report, serialize_report

        benchmark = (
            (assembly_target, recipe.volume_of(resolved)) if recipe.volume_of is not None else None
        )
        results = evaluate_plan(
            plan,
            observations,
            volume_benchmark=benchmark,
            relative_volume_tolerance=_volume_tolerance(),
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
        previews = self._render_previews(
            root=root, run_name=run_name, assembly_target=assembly_target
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
            assembly=(
                recipe.assembly_metadata_of(resolved)
                if recipe.assembly_metadata_of is not None
                else None
            ),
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
            warnings=tuple(report["warnings"]) + tuple(self._preview_warnings),
            manifest_relative_path=manifest_relative,
            report_relative_path=report_relative,
            attempt_id=attempt_id,
            source_relative_path=source_relative,
            source_sha256=sha256_text(source_text),
            previews=previews,
            overall_status=overall,
            report_sha256=sha256_bytes(report_bytes),
        )

    def _build_design_package(
        self,
        *,
        spec: DesignSpec,
        recipe: Recipe,
        resolved: dict[str, float],
        root: Path,
        run_name: str,
        result: GenerationResult,
        status: str,
        report_summary: dict[str, Any],
    ) -> None:
        import shutil

        from opencad_designspec.spec import DesignSpec as _DS

        from opencad_generation.design_package import (
            canonical_json_bytes,
        )

        del _DS

        versions = getattr(self._backend, "versions", None)
        pkg_dir = resolve_artifact_path(root, f"package/{run_name}")
        pkg_dir.mkdir(parents=True, exist_ok=True)

        file_copies = [
            (result.source_relative_path or "", "source/model.py"),
        ]
        for artifact in result.artifacts:
            ext_map = {"step": "exports/design.step", "stl": "exports/design.stl"}
            if artifact.kind in ext_map:
                file_copies.append(
                    (artifact.relative_path.replace("\\", "/"), ext_map[artifact.kind])
                )
        if result.report_relative_path:
            file_copies.append(
                (result.report_relative_path.replace("\\", "/"), "verification/report.json")
            )
        for src_rel, dest_rel in file_copies:
            if not src_rel:
                continue
            src_abs = resolve_artifact_path(root, src_rel)
            dst_abs = pkg_dir / dest_rel
            dst_abs.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(src_abs), str(dst_abs))

        designspec_canon = canonical_json_bytes(spec.model_dump())
        ds_dir = pkg_dir / "design"
        ds_dir.mkdir(parents=True, exist_ok=True)
        (ds_dir / "designspec.json").write_bytes(designspec_canon)

        for preview in result.previews:
            prev_src = resolve_artifact_path(root, preview.relative_path)
            prev_dst = pkg_dir / "previews" / Path(preview.relative_path).name
            prev_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(prev_src), str(prev_dst))

        readme_text = generate_readme(
            design_id=spec.design_id,
            family=spec.family,
            description=spec.description,
            parameters=resolved,
            status=status,
            assertion_summary=report_summary,
            export_files=[
                {"relative_path": a.relative_path, "size_bytes": a.size_bytes}
                for a in result.artifacts
                if a.kind == "step"
            ],
            preview_views=[p.view for p in result.previews],
        )
        readme_path = pkg_dir / "README.md"
        readme_path.write_bytes(readme_text.encode("utf-8"))

        inventory: list[dict[str, str]] = [
            {"role": "designspec", "relative_path": "design/designspec.json"},
            {"role": "source", "relative_path": "source/model.py"},
        ]
        for artifact in result.artifacts:
            role = {"step": "step", "stl": "stl"}.get(artifact.kind, "artifact")
            pkg_rel = f"exports/design.{artifact.kind}"
            inventory.append({"role": role, "relative_path": pkg_rel})
        if result.report_relative_path:
            inventory.append(
                {"role": "verification_report", "relative_path": "verification/report.json"}
            )
        for preview in result.previews:
            preview_name = Path(preview.relative_path).name
            inventory.append({"role": "preview", "relative_path": f"previews/{preview_name}"})
        inventory.append({"role": "readme", "relative_path": "README.md"})
        final_inventory = build_inventory_safe(pkg_dir, inventory)

        write_package_manifest(
            pkg_dir / PACKAGE_MANIFEST_NAME,
            design_id=spec.design_id,
            recipe_id=recipe.recipe_id,
            recipe_version=recipe.recipe_id.split("/")[-1] if "/" in recipe.recipe_id else "0.1",
            status=status,
            build123d_version=getattr(versions, "build123d_version", "") if versions else "",
            ocp_version=getattr(versions, "ocp_version", "") if versions else "",
            upstream_pin=getattr(versions, "upstream_pin", "") if versions else "",
            inventory=final_inventory,
            warnings=list(result.warnings),
        )

    def _render_previews(
        self, *, root: Path, run_name: str, assembly_target: str
    ) -> tuple[PreviewRecord, ...]:
        rendered: list[PreviewRecord] = []
        warnings: list[str] = []
        for cadforge_view, upstream_direction in PREVIEW_VIEWS.items():
            requested = resolve_artifact_path(root, f"previews/{run_name}_{cadforge_view}.png")
            try:
                produced = self._backend.render(assembly_target, upstream_direction, requested)
            except GenerationError as exc:
                warnings.append(f"{cadforge_view}: {exc.code.value}")
                continue
            except (OSError, ValueError) as exc:
                warnings.append(f"{cadforge_view}: preview render failed ({type(exc).__name__})")
                continue
            try:
                produced_relative = produced.relative_to(root).as_posix()
                rendered.append(
                    PreviewRecord(
                        view=cadforge_view,
                        fmt=produced.suffix.lstrip(".").lower(),
                        relative_path=produced_relative,
                        size_bytes=produced.stat().st_size,
                        sha256=sha256_file(produced),
                    )
                )
            except (OSError, ValueError) as exc:
                warnings.append(f"{cadforge_view}: preview artifact invalid ({type(exc).__name__})")
        with self._state_lock:
            self._preview_warnings = tuple(warnings)
        return tuple(rendered)

    @property
    def preview_warnings(self) -> tuple[str, ...]:
        return self._preview_warnings


def _volume_tolerance() -> float:
    from opencad_generation.tolerance import VOLUME_RELATIVE_TOLERANCE

    return VOLUME_RELATIVE_TOLERANCE


def _timestamped_run_name(root: Path, design_id: str, assembly_target: str) -> str:
    stamp = _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%S")
    base = f"{design_id}-{stamp}"
    candidate = base
    suffix = 0
    tails = ("_source.py", "_report.json", "_manifest.json", f"_{assembly_target}.step")
    while any(
        (root / folder / f"{candidate}{tail}").exists()
        for folder, tail in (
            ("source", tails[0]),
            ("verification", tails[1]),
            ("manifests", tails[2]),
            ("artifacts", tails[3]),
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
    "RepairWorkflowResult",
    "sidecar_config_for",
]
