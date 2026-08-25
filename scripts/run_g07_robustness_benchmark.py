"""G-07 parametric robustness benchmark: real parameter sweeps per recipe."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
from opencad_generation.errors import GenerationError
from opencad_generation.service import GenerationService, sidecar_config_for
from opencad_generation.variation import SamplingPolicy, build_variation_plan

FAMILY_PARAMS: dict[str, list[tuple]] = {
    "phone_case": [
        ("phone_width", 50.0, 100.0, 76.0),
        ("phone_height", 120.0, 200.0, 160.0),
        ("phone_depth", 5.0, 15.0, 8.0),
        ("clearance", 0.01, 2.0, 0.4),
        ("wall_thickness", 1.0, 6.0, 2.0),
        ("back_thickness", 1.0, 6.0, 2.0),
        ("lip_height", 0.4, 4.0, 1.2),
    ],
    "electronics_enclosure": [
        ("outer_length", 40.0, 500.0, 120.0),
        ("outer_width", 30.0, 400.0, 80.0),
        ("outer_height", 15.0, 200.0, 35.0),
        ("wall_thickness", 1.0, 10.0, 2.5),
        ("floor_thickness", 1.0, 10.0, 2.0),
    ],
    "flange": [
        ("outer_diameter", 30.0, 400.0, 100.0),
        ("bore_diameter", 10.0, 300.0, 40.0),
        ("thickness", 2.0, 50.0, 10.0),
        ("bolt_hole_diameter", 2.0, 20.0, 8.0),
        ("bolt_circle_diameter", 20.0, 380.0, 75.0),
        ("bolt_hole_count", 2.0, 24.0, 4.0),
    ],
    "pulley": [
        ("outer_diameter", 20.0, 300.0, 60.0),
        ("width", 6.0, 80.0, 20.0),
        ("bore_diameter", 4.0, 100.0, 12.0),
        ("groove_depth", 1.0, 20.0, 4.0),
        ("groove_width", 2.0, 60.0, 8.0),
    ],
    "spacer_adapter": [
        ("outer_diameter", 6.0, 200.0, 20.0),
        ("inner_diameter", 3.0, 190.0, 10.0),
        ("length", 5.0, 300.0, 25.0),
    ],
    "device_stand": [
        ("base_length", 50.0, 300.0, 90.0),
        ("base_width", 40.0, 250.0, 70.0),
        ("base_thickness", 3.0, 20.0, 6.0),
        ("back_height", 40.0, 300.0, 110.0),
        ("back_thickness", 3.0, 25.0, 8.0),
        ("slot_width", 20.0, 200.0, 60.0),
        ("slot_depth", 2.0, 10.0, 5.0),
        ("slot_height", 6.0, 60.0, 14.0),
    ],
    "mounting_plate": [
        ("length", 40.0, 400.0, 120.0),
        ("width", 20.0, 300.0, 80.0),
        ("thickness", 2.0, 30.0, 5.0),
        ("hole_diameter", 1.0, 15.0, 6.0),
        ("hole_inset_x", 5.0, 60.0, 12.0),
        ("hole_inset_y", 5.0, 40.0, 10.0),
    ],
    "bracket": [
        ("length", 40.0, 400.0, 100.0),
        ("width", 20.0, 200.0, 60.0),
        ("thickness", 2.0, 50.0, 10.0),
        ("hole_diameter", 1.0, 15.0, 5.0),
        ("hole_center_spacing", 10.0, 90.0, 70.0),
    ],
}

FAMILY_ASSERTIONS: dict[str, list[dict]] = {
    "phone_case": [{"assertion": "component_present", "target_component": "case_body"}],
    "electronics_enclosure": [
        {"assertion": "component_present", "target_component": "enclosure_body"}
    ],
    "spacer_adapter": [{"assertion": "component_present", "target_component": "spacer"}],
    "pulley": [{"assertion": "component_present", "target_component": "pulley"}],
    "device_stand": [{"assertion": "component_present", "target_component": "stand_base"}],
    "mounting_plate": [{"assertion": "component_present", "target_component": "plate"}],
    "bracket": [{"assertion": "component_present", "target_component": "bracket"}],
}

FAMILY_COMPONENTS: dict[str, list[dict]] = {
    "phone_case": [
        {"component_id": "case_body", "kind": "panel", "quantity": 1, "parameter_refs": []}
    ],
    "electronics_enclosure": [
        {"component_id": "enclosure_body", "kind": "panel", "quantity": 1, "parameter_refs": []}
    ],
    "mounting_plate": [
        {"component_id": "plate", "kind": "panel", "quantity": 1, "parameter_refs": []}
    ],
    "spacer_adapter": [
        {"component_id": "spacer", "kind": "adapter", "quantity": 1, "parameter_refs": []}
    ],
    "pulley": [{"component_id": "pulley", "kind": "adapter", "quantity": 1, "parameter_refs": []}],
    "device_stand": [
        {"component_id": "stand_base", "kind": "panel", "quantity": 1, "parameter_refs": []},
        {"component_id": "back_panel", "kind": "panel", "quantity": 1, "parameter_refs": []},
    ],
    "bracket": [{"component_id": "bracket", "kind": "panel", "quantity": 1, "parameter_refs": []}],
}


def _make_spec(family: str, params_override: dict[str, float] | None = None) -> dict:
    params = FAMILY_PARAMS.get(family)
    if params is None:
        raise ValueError(f"no benchmark params for family {family!r}")
    assertions = FAMILY_ASSERTIONS.get(family, [])
    components = FAMILY_COMPONENTS.get(family, [])
    payload = {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": f"robustness-{family}",
        "units": "mm",
        "family": family,
        "description": f"Robustness sweep for {family}",
        "parameters": [
            {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
            for n, lo, hi, d in params
        ],
        "components": components,
        "assertions": assertions,
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }
    if params_override:
        for p in payload["parameters"]:
            if p["name"] in params_override:
                p["default"] = params_override[p["name"]]
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--policy", default="one_at_a_time", help="Sampling policy")
    parser.add_argument(
        "--families",
        default="spacer_adapter,pulley,mounting_plate,bracket",
        help="Comma-separated families to sweep (default: fast subset)",
    )
    arguments = parser.parse_args()

    workspace = Path(arguments.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    families = [f.strip() for f in arguments.families.split(",") if f.strip()]
    sampling_policy = SamplingPolicy(arguments.policy)

    evidence: dict[str, object] = {
        "schema": "cadforge.g07-robustness-benchmark/0.1",
        "python": f"{__import__('sys').version_info.major}.{__import__('sys').version_info.minor}",
        "recipes": {},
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

        for family in families:
            spec_payload = _make_spec(family)
            spec = DesignSpec.model_validate(spec_payload)
            plan = build_variation_plan(spec, f"{family}/0.1", policy=sampling_policy)
            recipe_results: list[dict[str, Any]] = []

            for case in plan.cases:
                began = time.monotonic()
                try:
                    result = service.generate(spec, workspace, values=case.parameters)
                    status = result.status
                    overall = result.overall_status
                    failed_kinds = [
                        a["kind"]
                        for a in result.verification.get("assertions", [])
                        if a["status"] != "pass"
                    ]
                    duration = round(time.monotonic() - began, 3)
                    classification = (
                        "PASS"
                        if status == "GENERATED_AND_VERIFIED"
                        else "VERIFICATION_FAILED"
                        if "FAILED" in status
                        else "NOT_EVALUABLE"
                        if "INCOMPLETE" in status
                        else "OTHER"
                    )
                except GenerationError as exc:
                    duration = round(time.monotonic() - began, 3)
                    if exc.code.value == "RECIPE_INFEASIBLE":
                        classification = "FEASIBILITY_REJECTED"
                    else:
                        classification = f"ERROR_{exc.code.value}"
                    status = "REJECTED"
                    failed_kinds = [exc.message[:200]]
                    overall = None
                    status = f"ERROR_{type(exc).__name__}"
                    overall = None
                    failed_kinds = [str(exc)[:200]]
                    duration = round(time.monotonic() - began, 3)

                recipe_results.append(
                    {
                        "case_id": case.case_id,
                        "variant_label": case.variant_label,
                        "parameters": dict(sorted(case.parameters.items())),
                        "status": status,
                        "classification": classification,
                        "overall_status": overall,
                        "duration_s": duration,
                        "failed_assertions": failed_kinds,
                    }
                )

            recipes = evidence["recipes"]
            assert isinstance(recipes, dict)
            passed = sum(1 for r in recipe_results if r["status"] == "GENERATED_AND_VERIFIED")
            passed = sum(1 for r in recipe_results if r["status"] == "GENERATED_AND_VERIFIED")
            feas_rejected = sum(
                1 for r in recipe_results if r.get("classification") == "FEASIBILITY_REJECTED"
            )
            genuine_fails = sum(
                1 for r in recipe_results if r["classification"] in ("VERIFICATION_FAILED", "OTHER")
            )
            recipes[family] = {
                "total_cases": len(recipe_results),
                "passed": passed,
                "feasibility_rejected": feas_rejected,
                "genuinely_failed": genuine_fails,
                "pass_rate_of_buildable": round(passed / (passed + genuine_fails), 4)
                if (passed + genuine_fails) > 0
                else 0.0,
                "cases": recipe_results,
            }

        evidence["sidecar_alive_after_runs"] = backend.health()
    finally:
        closed = time.monotonic()
        service.close()
        evidence["close_seconds"] = round(time.monotonic() - closed, 3)
        evidence["process_gone_after_close"] = not backend.health()

    output = Path(arguments.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")

    recipes_obj = evidence["recipes"]
    assert isinstance(recipes_obj, dict)
    total_cases = sum(r["total_cases"] for r in recipes_obj.values() if isinstance(r, dict))
    total_pass = sum(r["passed"] for r in recipes_obj.values() if isinstance(r, dict))
    total_cases = sum(r["total_cases"] for r in recipes_obj.values() if isinstance(r, dict))
    total_pass = sum(r["passed"] for r in recipes_obj.values() if isinstance(r, dict))
    total_feas = sum(
        r.get("feasibility_rejected", 0) for r in recipes_obj.values() if isinstance(r, dict)
    )
    verdict = "PASS" if total_pass + total_feas == total_cases else "FAIL"
    print(
        f"G07_ROBUSTNESS {verdict} cases={total_cases} pass={total_pass} feas_rejected={total_feas}"
    )
    return 0 if total_pass == total_cases else 1


if __name__ == "__main__":
    raise SystemExit(main())
