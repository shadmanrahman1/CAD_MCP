"""G-03 real generation+verification smoke against the pinned sidecar.

Fixtures: default table, alternate table, correct bracket, wrong-spacing
bracket (expected 70 vs geometry 68), unsupported-assertion spec, plus a
bounded repeated-verification run. Produces sanitized evidence only.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
from opencad_generation.recipes.bracket import default_parameters as bracket_defaults
from opencad_generation.service import GenerationService, sidecar_config_for


def _table_spec() -> dict:
    parameters = [
        {
            "name": name,
            "description": name,
            "minimum": minimum,
            "maximum": maximum,
            "default": default,
        }
        for name, minimum, maximum, default in (
            ("length", 400.0, 2400.0, 1200.0),
            ("width", 300.0, 1200.0, 700.0),
            ("height", 500.0, 900.0, 750.0),
            ("top_thickness", 15.0, 60.0, 30.0),
            ("leg_width", 30.0, 120.0, 60.0),
            ("leg_depth", 30.0, 120.0, 60.0),
            ("leg_inset_x", 20.0, 200.0, 50.0),
            ("leg_inset_y", 20.0, 150.0, 50.0),
        )
    ]
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "kitchen-table-01",
        "units": "mm",
        "family": "table",
        "description": "Rectangular table with four inset square legs",
        "parameters": parameters,
        "components": [
            {
                "component_id": "tabletop",
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": ["length"],
            },
            {
                "component_id": "legs",
                "kind": "rectangular_post",
                "quantity": 4,
                "parameter_refs": [],
            },
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "length_mm": 1200.0,
                "width_mm": 700.0,
                "height_mm": 750.0,
            },
            {"assertion": "wall_thickness", "thickness_mm": 30.0},
            {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def _bracket_spec(spacing: float) -> dict:
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "bracket-bench",
        "units": "mm",
        "family": "bracket",
        "description": "Two-hole mounting bracket benchmark",
        "parameters": [
            {
                "name": "length",
                "description": "x",
                "minimum": 40.0,
                "maximum": 400.0,
                "default": 100.0,
            },
            {
                "name": "width",
                "description": "y",
                "minimum": 20.0,
                "maximum": 200.0,
                "default": 60.0,
            },
            {
                "name": "thickness",
                "description": "z",
                "minimum": 2.0,
                "maximum": 50.0,
                "default": 10.0,
            },
            {
                "name": "hole_diameter",
                "description": "d",
                "minimum": 1.0,
                "maximum": 20.0,
                "default": 5.0,
            },
            {
                "name": "hole_center_spacing",
                "description": "s",
                "minimum": 10.0,
                "maximum": 90.0,
                "default": spacing,
            },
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


def _unsupported_spec() -> dict:
    payload = _bracket_spec(70.0)
    payload["assertions"].append(
        {"assertion": "surface_finish", "ra_um": 0.8}  # type: ignore[dict-item]
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()

    workspace = Path(arguments.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, object] = {
        "schema": "cadforge.g03-smoke/0.1",
        "python": f"{__import__('sys').version_info.major}.{__import__('sys').version_info.minor}",
        "runs": [],
    }
    backend = Build123dMcpBackend(sidecar_config_for(Path(arguments.sidecar), workspace))
    service = GenerationService(backend)
    table = DesignSpec.model_validate(_table_spec())

    def record(label: str, result: object, seconds: float) -> None:
        assert isinstance(result, object)
        entry: dict[str, object] = {
            "label": label,
            "generation_seconds": round(seconds, 3),
        }
        if isinstance(result, Exception):
            code: object = getattr(result, "code", "")
            code_text = (
                str(code.value) if hasattr(code, "value") else str(code)  # type: ignore[attr-defined]
            )
            entry.update(
                {
                    "raised": type(result).__name__,
                    "code": code_text,
                    "message": str(result)[:200],
                }
            )
        else:
            status = getattr(result, "status", None)
            entry["result_status"] = str(status)
            verification = getattr(result, "verification", None)
            if isinstance(verification, dict):
                entry["overall_status"] = verification.get("overall_status")
                entry["summary"] = verification.get("summary")
                fails = [
                    {
                        "assertion_id": a["assertion_id"],
                        "kind": a["kind"],
                        "expected": a["expected"],
                        "actual": a["actual"],
                        "absolute_error": a["absolute_error"],
                    }
                    for a in verification.get("assertions", [])
                    if a["status"] != "pass"
                ]
                entry["non_passing_assertions"] = fails
            manifest_relative = getattr(result, "manifest_relative_path", None)
            if manifest_relative:
                entry["manifest_relative_path"] = manifest_relative.replace("\\", "/")
            report_relative = getattr(result, "report_relative_path", None)
            if report_relative:
                entry["report_relative_path"] = report_relative.replace("\\", "/")
        runs = evidence["runs"]
        assert isinstance(runs, list)
        runs.append(entry)

    try:
        started = time.monotonic()
        backend.start()
        evidence["startup_seconds"] = round(time.monotonic() - started, 3)
        versions = backend.versions
        warmed = time.monotonic()
        backend.warmup()
        evidence["warmup_seconds"] = round(time.monotonic() - warmed, 3)
        evidence["backend_name"] = versions.backend_name if versions else None
        evidence["upstream_pin"] = versions.upstream_pin if versions else None
        evidence["build123d_version"] = versions.build123d_version if versions else None
        evidence["ocp_version"] = versions.ocp_version if versions else None

        began = time.monotonic()
        default_table = service.generate(table, workspace)
        record("table_default", default_table, time.monotonic() - began)

        alt_values = table.validate_values(
            table.default_values()
            | {"length": 1400.0, "width": 800.0, "height": 760.0, "top_thickness": 25.0}
        )
        alt_payload = _table_spec()
        alt_payload["assertions"][0].update(
            {"length_mm": 1400.0, "width_mm": 800.0, "height_mm": 760.0}
        )
        alt_payload["assertions"][1] = {"assertion": "wall_thickness", "thickness_mm": 25.0}
        alt_table = DesignSpec.model_validate(alt_payload)
        began = time.monotonic()
        record(
            "table_alternate",
            service.generate(alt_table, workspace, values=alt_values),
            time.monotonic() - began,
        )

        good_bracket = DesignSpec.model_validate(_bracket_spec(70.0))
        began = time.monotonic()
        record(
            "bracket_correct", service.generate(good_bracket, workspace), time.monotonic() - began
        )

        wrong_spec = DesignSpec.model_validate(_bracket_spec(70.0))
        wrong_values = wrong_spec.validate_values(
            dict(bracket_defaults()) | {"hole_center_spacing": 68.0}
        )
        began = time.monotonic()
        record(
            "bracket_wrong_spacing_70_vs_68",
            service.generate(wrong_spec, workspace, values=wrong_values),
            time.monotonic() - began,
        )

        unsupported_payload = _unsupported_spec()
        try:
            DesignSpec.model_validate(unsupported_payload)
            record("unsupported_assertion_rejected_at_schema", {"schema_rejected": False}, 0.0)
        except Exception as exc:
            record("unsupported_assertion_rejected_at_schema", exc, 0.0)

        for index in range(3):
            began = time.monotonic()
            repeated = service.generate(good_bracket, workspace)
            record(f"repeat_bracket_{index}", repeated, time.monotonic() - began)

        evidence["sidecar_alive_after_runs"] = backend.health()
    finally:
        closed = time.monotonic()
        service.close()
        evidence["close_seconds"] = round(time.monotonic() - closed, 3)
        evidence["process_gone_after_close"] = not backend.health()

    output = Path(arguments.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")

    runs_raw = evidence["runs"]
    assert isinstance(runs_raw, list)
    runs = [run for run in runs_raw if isinstance(run, dict)]
    expected = {
        "table_default": "GENERATED_AND_VERIFIED",
        "table_alternate": "GENERATED_AND_VERIFIED",
        "bracket_correct": "GENERATED_AND_VERIFIED",
        "bracket_wrong_spacing_70_vs_68": "GENERATED_BUT_VERIFICATION_FAILED",
        "unsupported_assertion_rejected_at_schema": "SCHEMA_REJECTED",
    }
    passed = True
    for run in runs:
        label = str(run.get("label"))
        wanted = expected.get(label)
        if wanted is None:
            continue
        got = run.get("result_status") or (
            "SCHEMA_REJECTED"
            if run.get("raised") == "ProtocolValidationError"
            else run.get("raised")
        )
        if got != wanted:
            passed = False
            print(f"FAIL {label}: {got!r} != {wanted!r}")
    for index in range(3):
        run = runs[-3 + index]
        if run.get("result_status") != "GENERATED_AND_VERIFIED":
            passed = False
    print(f"G03_SMOKE {'PASS' if passed else 'FAIL'} runs={len(runs)}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
