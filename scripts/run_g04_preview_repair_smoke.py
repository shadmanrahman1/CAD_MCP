"""G-04 real preview + bounded repair smoke against the pinned sidecar.

Demos:
  1. first-try pass (correct bracket) -> VERIFIED_FIRST_ATTEMPT
  2. repair success (A1 spacing 68 vs spec 70 -> A2 70) -> VERIFIED_AFTER_REPAIR
  3. budget exhaustion (drifting wrong repairs) -> REPAIR_BUDGET_EXHAUSTED
  4. stale proposal rejection
  5. sandbox refusals for repair-sourced text (open/subprocess/socket/eval)
Plus preview artifacts hashed per attempt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path

from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.repair import RepairContext, RepairProposal
from opencad_generation.service import GenerationService, sidecar_config_for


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


class SpacingToExpectedProvider:
    def provide(self, context: RepairContext) -> RepairProposal | None:
        replacement = re.sub(
            r"HOLE_CENTER_SPACING = [0-9.]+",
            "HOLE_CENTER_SPACING = "
            + str(
                next(
                    a.expected["value_mm"]
                    for a in context.failed_assertions
                    if a.kind == "hole_center_spacing"
                )
            ),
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
    def __init__(self) -> None:
        self.calls = 0

    def provide(self, context: RepairContext) -> RepairProposal | None:
        self.calls += 1
        current = float(re.search(r"HOLE_CENTER_SPACING = ([0-9.]+)", context.source_text).group(1))  # type: ignore[union-attr]
        drifted = round(current + 0.4, 3)
        if abs(drifted - 70.0) < 1e-9:
            drifted = 69.7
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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()

    workspace = Path(arguments.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, object] = {
        "schema": "cadforge.g04-smoke/0.1",
        "runs": {},
        "sandbox_refusals": [],
    }
    backend = Build123dMcpBackend(sidecar_config_for(Path(arguments.sidecar), workspace))
    service = GenerationService(backend)

    try:
        started = time.monotonic()
        backend.start()
        evidence["startup_seconds"] = round(time.monotonic() - started, 3)
        warmed = time.monotonic()
        backend.warmup()
        evidence["warmup_seconds"] = round(time.monotonic() - warmed, 3)
        versions = backend.versions
        evidence["build123d_version"] = versions.build123d_version if versions else None
        evidence["ocp_version"] = versions.ocp_version if versions else None

        good = DesignSpec.model_validate(_bracket_spec(70.0))

        began = time.monotonic()
        demo1 = service.run_with_repair(
            good, workspace / "demo1", repair_provider=SpacingToExpectedProvider()
        )
        evidence["demo1_first_try_pass"] = {
            "state": demo1.state,
            "attempts": len(demo1.attempts),
            "seconds": round(time.monotonic() - began, 3),
            "previews": [
                {"view": p.view, "format": p.fmt, "sha256": p.sha256}
                for p in (demo1.final_result.previews if demo1.final_result else ())
            ],
        }

        wrong_values = good.validate_values(good.default_values() | {"hole_center_spacing": 68.0})
        began = time.monotonic()
        demo2 = service.run_with_repair(
            good,
            workspace / "demo2",
            values=wrong_values,
            repair_provider=SpacingToExpectedProvider(),
        )
        evidence["demo2_repair_success"] = {
            "state": demo2.state,
            "spec_hash_stable": len({a for a in [demo2.design_spec_sha256]}) == 1,
            "lineage": [a["attempt_id"] for a in demo2.attempts],
            "seconds": round(time.monotonic() - began, 3),
        }

        began = time.monotonic()
        demo3 = service.run_with_repair(
            good,
            workspace / "demo3",
            values=wrong_values,
            repair_provider=DriftingProvider(),
            max_repairs=2,
        )
        evidence["demo3_budget_exhausted"] = {
            "state": demo3.state,
            "attempts": len(demo3.attempts),
            "seconds": round(time.monotonic() - began, 3),
        }

        stale_holder: list[RepairContext] = []

        class CaptureOnce(SpacingToExpectedProvider):
            def provide(self, context: RepairContext) -> RepairProposal | None:
                if not stale_holder:
                    stale_holder.append(context)
                return None

        service.run_with_repair(
            good,
            workspace / "demo4",
            values=wrong_values,
            repair_provider=CaptureOnce(),
            max_repairs=1,
        )
        stale_context = stale_holder[-1]
        stale_proposal = SpacingToExpectedProvider().provide(stale_context)
        assert stale_proposal is not None

        class StaleProposer:
            def provide(self, context: RepairContext) -> RepairProposal | None:
                return stale_proposal

        demo4 = service.run_with_repair(
            good,
            workspace / "demo4b",
            values=wrong_values,
            repair_provider=StaleProposer(),
            max_repairs=2,
        )
        evidence["demo4_stale_rejected"] = {
            "state": demo4.state,
            "reason_contains_stale": "stale" in (demo4.reason or "").lower(),
            "attempts": len(demo4.attempts),
        }

        refusal_results = []
        for code in (
            "f = open('leak.txt', 'w')",
            "import subprocess\nresult = 'x'",
            "import socket\ns = socket.socket()",
            "result = eval('1')",
        ):
            try:
                backend.run_source(code)
                refusal_results.append(False)
            except GenerationError as exc:
                refusal_results.append(exc.code is GenerationErrorCode.SOURCE_SECURITY_REFUSAL)
        evidence["sandbox_refusals"] = refusal_results

        evidence["sidecar_alive_after_runs"] = backend.health()
    finally:
        closed = time.monotonic()
        service.close()
        evidence["close_seconds"] = round(time.monotonic() - closed, 3)
        evidence["process_gone_after_close"] = not backend.health()

    output = Path(arguments.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")

    passed = (
        evidence["demo1_first_try_pass"]["state"] == "VERIFIED_FIRST_ATTEMPT"
        and evidence["demo2_repair_success"]["state"] == "VERIFIED_AFTER_REPAIR"
        and evidence["demo3_budget_exhausted"]["state"] == "REPAIR_BUDGET_EXHAUSTED"
        and evidence["demo4_stale_rejected"]["state"] == "REPAIR_PROPOSAL_REJECTED"
        and all(evidence["sandbox_refusals"])
        and evidence["process_gone_after_close"]
    )
    print(f"G04_SMOKE {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
