"""G-04 bounded repair loop, lineage, and preview association tests."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.observations import (
    BoundingBoxObservation,
    GeometryObservations,
    HoleObservation,
    VolumeObservation,
)
from opencad_generation.repair import (
    RepairContext,
    RepairProposal,
    validate_proposal_for_context,
)
from opencad_generation.service import GenerationService


def _bracket_spec(spacing: float) -> dict:
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "bracket-bench",
        "units": "mm",
        "family": "bracket",
        "description": "Two-hole mounting bracket benchmark",
        "parameters": [
            {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
            for n, lo, hi, d in (
                ("length", 40.0, 400.0, 100.0),
                ("width", 20.0, 200.0, 60.0),
                ("thickness", 2.0, 50.0, 10.0),
                ("hole_diameter", 1.0, 20.0, 5.0),
                ("hole_center_spacing", 10.0, 90.0, spacing),
            )
        ],
        "components": [
            {
                "component_id": "bracket",
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": ["length"],
            }
        ],
        "assertions": [
            {"assertion": "bounding_box", "length_mm": 100.0, "width_mm": 60.0, "height_mm": 10.0},
            {"assertion": "wall_thickness", "thickness_mm": 10.0},
            {"assertion": "hole_count", "count": 2},
            {"assertion": "hole_diameter", "diameter_mm": 5.0},
            {"assertion": "hole_spacing", "spacing_mm": spacing},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }


def _observations_for_spacing(spacing: float) -> GeometryObservations:
    volume = 100.0 * 60.0 * 10.0 - 2 * 3.141592653589793 * (2.5**2) * 10.0
    half = spacing / 2.0
    return GeometryObservations(
        bounding_boxes={"bracket": BoundingBoxObservation("bracket", 100.0, 60.0, 10.0)},
        volumes={"bracket": VolumeObservation("bracket", volume)},
        holes=(
            HoleObservation("bracket", 5.0, -half, 0.0, 5.0),
            HoleObservation("bracket", 5.0, half, 0.0, 5.0),
        ),
        part_names=("bracket",),
        backend_valid=True,
        validity_note="gate_passes_gate=true; mesh_check=exact",
    )


def _spacing_of_source(source: str) -> float:
    match = re.search(r"HOLE_CENTER_SPACING = ([0-9.]+)", source)
    assert match is not None
    return float(match.group(1))


class FakeRepairBackend:
    """Generates bracket geometry whose spacing comes from the SOURCE text."""

    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.last_source = ""
        self.fail_preview = False
        from opencad_generation.backend import BackendVersions

        self.versions = BackendVersions(
            backend_name="build123d-mcp",
            upstream_pin="af2abe9a11831bb37fba5bb99577d7435f7194f3",
            build123d_version="0.11.1",
            ocp_version="7.9.3.1.1",
        )

    def start(self) -> None:
        self.started = True

    def warmup(self) -> None:
        return None

    def health(self) -> bool:
        return self.started and not self.closed

    def close(self) -> None:
        self.closed = True

    def generate_parts(
        self,
        source: str,
        expected_parts: tuple[str, ...],
        exports: tuple[tuple[str, Path, str], ...],
        validation_target: str | None = None,
    ) -> Any:
        self.last_source = source

        class _Gen:
            pass

        for _, path, _fmt in exports:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.encode("utf-8"))
        return _Gen()

    def observe(self, targets: tuple[str, ...], hole_target: str) -> GeometryObservations:
        return _observations_for_spacing(_spacing_of_source(self.last_source))

    def render(self, object_name: str, view: str, destination: Path) -> Path:
        if self.fail_preview:
            raise GenerationError(GenerationErrorCode.PREVIEW_FAILURE, "renderer offline")
        produced = destination.with_suffix(".png")
        produced.parent.mkdir(parents=True, exist_ok=True)
        produced.write_bytes(b"preview:" + view.encode())
        return produced


class SpacingToExpectedProvider:
    """Deterministic strategy: set construction spacing to the REQUIRED value."""

    def __init__(self) -> None:
        self.calls = 0

    def provide(self, context: RepairContext) -> RepairProposal | None:
        self.calls += 1
        spacing_failure = next(
            (item for item in context.failed_assertions if item.kind == "hole_center_spacing"),
            None,
        )
        if spacing_failure is None:
            return None
        required = float(spacing_failure.expected["value_mm"])
        replacement = re.sub(
            r"HOLE_CENTER_SPACING = [0-9.]+",
            f"HOLE_CENTER_SPACING = {required}",
            context.source_text,
        )
        return RepairProposal.model_validate(
            {
                "schema": "cadforge.repair-proposal/0.1",
                "attempt_id": context.attempt_id,
                "design_spec_sha256": context.design_spec_sha256,
                "parent_source_sha256": context.parent_source_sha256,
                "replacement_source": replacement,
            }
        )


class DriftingProvider:
    """Emits DISTINCT still-wrong sources to prove honest budget exhaustion."""

    def __init__(self) -> None:
        self.calls = 0

    def provide(self, context: RepairContext) -> RepairProposal | None:
        self.calls += 1
        current = _spacing_of_source(context.source_text)
        drifted = round(current + 0.5, 3)
        if abs(drifted - 70.0) < 1e-9:
            drifted = 69.75
        replacement = re.sub(
            r"HOLE_CENTER_SPACING = [0-9.]+",
            f"HOLE_CENTER_SPACING = {drifted}",
            context.source_text,
        )
        return RepairProposal.model_validate(
            {
                "schema": "cadforge.repair-proposal/0.1",
                "attempt_id": context.attempt_id,
                "design_spec_sha256": context.design_spec_sha256,
                "parent_source_sha256": context.parent_source_sha256,
                "replacement_source": replacement,
            }
        )


def _service() -> tuple[GenerationService, FakeRepairBackend]:
    backend = FakeRepairBackend()
    return GenerationService(backend), backend


def test_first_try_pass_requires_no_repair(tmp_path: Path) -> None:
    service, backend = _service()
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    provider = SpacingToExpectedProvider()

    class Counting(SpacingToExpectedProvider):
        pass

    workflow = service.run_with_repair(spec, tmp_path / "ws", repair_provider=provider)
    assert workflow.state == "VERIFIED_FIRST_ATTEMPT"
    assert provider.calls == 0
    assert len(workflow.attempts) == 1
    assert workflow.final_result is not None
    assert workflow.final_result.status == "GENERATED_AND_VERIFIED"
    previews = workflow.final_result.previews
    assert {p.view for p in previews} == {"isometric", "front", "top", "right"}
    for preview in previews:
        absolute = tmp_path / "ws" / preview.relative_path
        assert absolute.is_file()
        assert hashlib.sha256(absolute.read_bytes()).hexdigest() == preview.sha256
    del backend


def test_repair_success_preserves_intent_and_lineage(tmp_path: Path) -> None:
    service, _backend = _service()
    spec_payload = _bracket_spec(spacing=70.0)
    spec = DesignSpec.model_validate(spec_payload)
    values = spec.validate_values(spec.default_values() | {"hole_center_spacing": 68.0})

    workflow = service.run_with_repair(
        spec, tmp_path / "ws", values=values, repair_provider=SpacingToExpectedProvider()
    )

    assert workflow.state == "VERIFIED_AFTER_REPAIR"
    assert len(workflow.attempts) == 2
    first, second = workflow.attempts
    assert first["status"] == "GENERATED_BUT_VERIFICATION_FAILED"
    assert second["status"] == "GENERATED_AND_VERIFIED"

    root = tmp_path / "ws"
    first_record = json.loads((root / first["record_relative_path"]).read_bytes())
    second_record = json.loads((root / second["record_relative_path"]).read_bytes())
    assert second_record["parent_attempt_id"] == first["attempt_id"]
    assert first_record["design_spec_sha256"] == second_record["design_spec_sha256"], (
        "DesignSpec fingerprint must be identical across repaired attempts"
    )
    assert first_record["source"]["sha256"] != second_record["source"]["sha256"], (
        "repair must change the generated source"
    )

    final_result = workflow.final_result
    assert final_result is not None
    report_path = root / (final_result.report_relative_path or "")
    final_report = json.loads(report_path.read_bytes())
    assert final_report["overall_status"] == "pass"


def test_budget_exhaustion_is_honest_terminal_failure(tmp_path: Path) -> None:
    service, _backend = _service()
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    values = spec.validate_values(spec.default_values() | {"hole_center_spacing": 68.0})

    provider = DriftingProvider()
    workflow = service.run_with_repair(
        spec, tmp_path / "ws", values=values, repair_provider=provider, max_repairs=2
    )

    assert workflow.state == "REPAIR_BUDGET_EXHAUSTED"
    assert len(workflow.attempts) == 3
    assert all(a["status"] != "GENERATED_AND_VERIFIED" for a in workflow.attempts)
    hashes = [a["record_sha256"] for a in workflow.attempts]
    assert len(set(hashes)) == 3


def test_no_proposal_is_honest_terminal_state(tmp_path: Path) -> None:
    service, _backend = _service()
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    values = spec.validate_values(spec.default_values() | {"hole_center_spacing": 68.0})

    class NoProvider:
        def provide(self, context: RepairContext) -> None:
            return None

    workflow = service.run_with_repair(
        spec, tmp_path / "ws", values=values, repair_provider=NoProvider(), max_repairs=2
    )
    assert workflow.state == "REPAIR_NO_PROPOSAL"
    assert len(workflow.attempts) == 1


def test_stale_proposal_is_rejected_without_execution(tmp_path: Path) -> None:
    service, _backend = _service()
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    values = spec.validate_values(spec.default_values() | {"hole_center_spacing": 68.0})

    stale_holder: list[RepairContext] = []

    class CaptureFirstContext(SpacingToExpectedProvider):
        def provide(self, context: RepairContext) -> RepairProposal | None:
            if not stale_holder:
                stale_holder.append(context)
            return None

    service.run_with_repair(
        spec,
        tmp_path / "ws1",
        values=values,
        repair_provider=CaptureFirstContext(),
        max_repairs=1,
    )
    assert len(stale_holder) == 1
    stale_context = stale_holder[0]
    stale_proposal = RepairProposal.model_validate(
        {
            "schema": "cadforge.repair-proposal/0.1",
            "attempt_id": stale_context.attempt_id,
            "design_spec_sha256": stale_context.design_spec_sha256,
            "parent_source_sha256": stale_context.parent_source_sha256,
            "replacement_source": stale_context.source_text.replace(
                "HOLE_CENTER_SPACING = 68.0", "HOLE_CENTER_SPACING = 70.0"
            ),
        }
    )

    executed: list[bool] = []

    class StaleProposer:
        def provide(self, context: RepairContext) -> RepairProposal | None:
            executed.append(context.attempt_id != stale_context.attempt_id)
            return stale_proposal

    workflow = service.run_with_repair(
        spec,
        tmp_path / "ws2",
        values=values,
        repair_provider=StaleProposer(),
        max_repairs=2,
    )
    assert workflow.state == "REPAIR_PROPOSAL_REJECTED"
    assert "stale" in (workflow.reason or "").lower()
    assert executed == [True]
    assert len(workflow.attempts) == 1


def test_no_op_replacement_rejected(tmp_path: Path) -> None:
    service, _backend = _service()
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    values = spec.validate_values(spec.default_values() | {"hole_center_spacing": 68.0})

    class NoOpProvider(SpacingToExpectedProvider):
        def provide(self, context: RepairContext) -> RepairProposal | None:
            proposal = super().provide(context)
            assert proposal is not None
            noop = RepairProposal(
                attempt_id=proposal.attempt_id,
                design_spec_sha256=proposal.design_spec_sha256,
                parent_source_sha256=proposal.parent_source_sha256,
                replacement_source=context.source_text,
            )
            with pytest.raises(Exception, match="no-op"):
                validate_proposal_for_context(noop, context)
            return noop

    workflow = service.run_with_repair(
        spec, tmp_path / "ws", values=values, repair_provider=NoOpProvider(), max_repairs=2
    )
    assert workflow.state == "REPAIR_PROPOSAL_REJECTED"
    assert "no-op" in (workflow.reason or "")


def test_preview_failure_never_changes_verification_truth(tmp_path: Path) -> None:
    service, backend = _service()
    backend.fail_preview = True
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    result = service.generate(spec, tmp_path / "ws")
    assert result.status == "GENERATED_AND_VERIFIED"
    assert result.previews == ()
    assert any("PREVIEW_FAILURE" in warning for warning in result.warnings)


def test_repair_execution_failure_records_lineage(tmp_path: Path) -> None:
    from opencad_generation.errors import GenerationError, GenerationErrorCode

    service, backend = _service()
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    values = spec.validate_values(spec.default_values() | {"hole_center_spacing": 68.0})

    class BrokenSourceProvider(SpacingToExpectedProvider):
        def provide(self, context: RepairContext) -> RepairProposal | None:
            proposal = super().provide(context)
            assert proposal is not None
            return RepairProposal(
                attempt_id=proposal.attempt_id,
                design_spec_sha256=proposal.design_spec_sha256,
                parent_source_sha256=proposal.parent_source_sha256,
                replacement_source="x = ((('broken",
            )

    original_generate = backend.generate_parts

    def fail_on_broken(source: str, expected, exports, validation_target=None):  # noqa: ANN001
        if "((('broken" in source:
            raise GenerationError(GenerationErrorCode.SOURCE_SYNTAX, "syntax error in repair")
        return original_generate(source, expected, exports, validation_target)

    backend.generate_parts = fail_on_broken  # type: ignore[method-assign]

    workflow = service.run_with_repair(
        spec, tmp_path / "ws", values=values, repair_provider=BrokenSourceProvider(), max_repairs=2
    )
    assert workflow.state == "REPAIR_EXECUTION_FAILURE"
    assert len(workflow.attempts) == 2
    failed_entry = workflow.attempts[-1]
    assert failed_entry["status"] == "GENERATION_FAILED"
    root = tmp_path / "ws"
    failed_record = json.loads((root / failed_entry["record_relative_path"]).read_bytes())
    assert failed_record["failure_classification"] == "REPAIR_EXECUTION_FAILURE"
    source_file = root / failed_record["source"]["relative_path"]
    assert source_file.is_file()
    assert failed_record["source"]["sha256"] == hashlib.sha256(source_file.read_bytes()).hexdigest()


def test_oversized_proposal_rejected_by_workflow(tmp_path: Path) -> None:
    service, _backend = _service()
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    values = spec.validate_values(spec.default_values() | {"hole_center_spacing": 68.0})

    class HugeProposalProvider(SpacingToExpectedProvider):
        def provide(self, context: RepairContext) -> RepairProposal | None:
            from opencad_generation.repair import MAX_REPAIR_SOURCE_BYTES

            proposal = super().provide(context)
            assert proposal is not None
            huge = RepairProposal(
                attempt_id=proposal.attempt_id,
                design_spec_sha256=proposal.design_spec_sha256,
                parent_source_sha256=proposal.parent_source_sha256,
                replacement_source="x" * (MAX_REPAIR_SOURCE_BYTES + 1),
            )
            return huge

    workflow = service.run_with_repair(
        spec, tmp_path / "ws", values=values, repair_provider=HugeProposalProvider(), max_repairs=2
    )
    assert workflow.state == "REPAIR_PROPOSAL_REJECTED"
    assert "within" in (workflow.reason or "")


def test_intent_mutation_is_structurally_impossible() -> None:
    spec = DesignSpec.model_validate(_bracket_spec(spacing=70.0))
    from opencad_generation.hashing import design_spec_sha256

    hash_a = design_spec_sha256(spec)
    tampered_payload = dict(_bracket_spec(spacing=70.0))
    tampered_payload["assertions"] = [
        a for a in tampered_payload["assertions"] if a.get("assertion") != "hole_spacing"
    ] + [{"assertion": "hole_spacing", "spacing_mm": 68.0}]
    tampered = DesignSpec.model_validate(tampered_payload)
    assert design_spec_sha256(tampered) != hash_a
    proposal_payload = {
        "schema": "cadforge.repair-proposal/0.1",
        "attempt_id": "abc123",
        "design_spec_sha256": hash_a,
        "parent_source_sha256": "x" * 64,
        "replacement_source": "ok",
        "new_spacing": 68.0,
    }
    with pytest.raises(Exception, match="unknown field|Unknown field"):
        RepairProposal.model_validate(proposal_payload)
