"""G-06 real assembly benchmark: 8 positive + 1 negative through the pinned sidecar."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
from opencad_generation.service import GenerationService, sidecar_config_for


def _table_spec(spacing_variant: bool) -> dict:
    inset_x, inset_y = (40.0, 35.0) if spacing_variant else (50.0, 50.0)
    length, width, height, top = (
        (1400.0, 800.0, 760.0, 25.0) if spacing_variant else (1200.0, 700.0, 750.0, 30.0)
    )
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "assembly-table",
        "units": "mm",
        "family": "table_assembly",
        "description": "Table as component assembly",
        "parameters": [
            {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
            for n, lo, hi, d in (
                ("length", 400.0, 2400.0, length),
                ("width", 300.0, 1200.0, width),
                ("height", 500.0, 900.0, height),
                ("top_thickness", 15.0, 60.0, top),
                ("leg_width", 30.0, 120.0, 60.0),
                ("leg_depth", 30.0, 120.0, 60.0),
                ("leg_inset_x", 20.0, 200.0, inset_x),
                ("leg_inset_y", 20.0, 150.0, inset_y),
            )
        ],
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
                "target_component": "tabletop",
                "length_mm": length,
                "width_mm": width,
                "height_mm": top,
            },
            {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
            {"assertion": "component_present", "target_component": "tabletop"},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def _fan_spec(canonical: bool) -> dict:
    dia = 300.0 if canonical else 220.0
    count = 5.0 if canonical else 3.0
    hub = 70.0 if canonical else 55.0
    guard = 330.0 if canonical else 240.0
    stand_h = 350.0 if canonical else 280.0
    spacing_deg = round(360.0 / count, 9)
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "demo-fan",
        "units": "mm",
        "family": "fan",
        "description": "Parametric axial fan assembly",
        "parameters": [
            {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
            for n, lo, hi, d in (
                ("fan_diameter", 150.0, 400.0, dia),
                ("blade_count", 3.0, 8.0, count),
                ("hub_diameter", 30.0, 150.0, hub),
                ("hub_depth", 8.0, 40.0, 18.0),
                ("shaft_diameter", 4.0, 30.0, 8.0),
                ("motor_housing_diameter", 40.0, 200.0, 90.0),
                ("motor_housing_thickness", 10.0, 60.0, 30.0),
                ("guard_diameter", guard, 500.0, guard),
                ("guard_ring_width", 2.0, 12.0, 6.0),
                ("guard_offset", 2.0, 30.0, 12.0),
                ("base_width", 60.0, 400.0, 160.0),
                ("base_depth", 60.0, 400.0, 160.0),
                ("base_thickness", 4.0, 30.0, 12.0),
                ("stand_height", 60.0, 600.0, stand_h),
                ("blade_thickness", 1.0, 8.0, 3.0),
            )
        ],
        "components": [
            {"component_id": "hub", "kind": "hub", "quantity": 1, "parameter_refs": []},
            {"component_id": "shaft", "kind": "shaft", "quantity": 1, "parameter_refs": []},
            {"component_id": "base", "kind": "base", "quantity": 1, "parameter_refs": []},
            {"component_id": "front_guard", "kind": "guard", "quantity": 1, "parameter_refs": []},
        ],
        "assertions": [
            {"assertion": "component_count", "name_prefix": "blade_", "count": int(count)},
            {"assertion": "angular_spacing", "target_prefix": "blade_", "degrees": spacing_deg},
            {"assertion": "part_center_radius", "target_component": "hub", "radius_mm": 0.0},
            {
                "assertion": "part_center_radius",
                "target_component": "front_guard",
                "radius_mm": 0.0,
            },
            {"assertion": "part_center_radius", "target_component": "rear_guard", "radius_mm": 0.0},
            {
                "assertion": "bounding_box",
                "target_component": "front_guard",
                "length_mm": guard,
                "width_mm": guard,
                "height_mm": 6.0,
            },
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def _enclosure_lid_spec(lid_t: float) -> dict:
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "bench-lid",
        "units": "mm",
        "family": "enclosure_lid",
        "description": "Enclosure with lid and corner bosses",
        "parameters": [
            {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
            for n, lo, hi, d in (
                ("outer_length", 40.0, 500.0, 120.0),
                ("outer_width", 30.0, 400.0, 80.0),
                ("outer_height", 15.0, 200.0, 35.0),
                ("wall_thickness", 1.0, 10.0, 2.5),
                ("floor_thickness", 1.0, 10.0, 2.0),
                ("lid_thickness", 1.0, 10.0, lid_t),
                ("boss_radius", 1.0, 12.0, 5.0),
            )
        ],
        "components": [
            {
                "component_id": "enclosure_body",
                "kind": "panel",
                "quantity": 1,
                "parameter_refs": [],
            },
            {"component_id": "lid", "kind": "lid", "quantity": 1, "parameter_refs": []},
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "target_component": "enclosure_body",
                "length_mm": 120.0,
                "width_mm": 80.0,
                "height_mm": 35.0,
            },
            {
                "assertion": "bounding_box",
                "target_component": "lid",
                "length_mm": 120.0,
                "width_mm": 80.0,
                "height_mm": lid_t,
            },
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def _shaft_pulley_spec(bore: float) -> dict:
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": "bench-shaft-pulley",
        "units": "mm",
        "family": "shaft_pulley",
        "description": "Concentric shaft-pulley pair",
        "parameters": [
            {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
            for n, lo, hi, d in (
                ("shaft_diameter", 4.0, 40.0, 12.0),
                ("shaft_length", 20.0, 300.0, 80.0),
                ("pulley_outer_diameter", 20.0, 300.0, 60.0),
                ("pulley_width", 6.0, 80.0, 20.0),
                ("pulley_bore_diameter", 4.0, 100.0, bore),
            )
        ],
        "components": [
            {"component_id": "shaft", "kind": "shaft", "quantity": 1, "parameter_refs": []},
            {"component_id": "pulley", "kind": "adapter", "quantity": 1, "parameter_refs": []},
        ],
        "assertions": [
            {
                "assertion": "bounding_box",
                "target_component": "shaft",
                "length_mm": 12.0,
                "width_mm": 12.0,
                "height_mm": 80.0,
            },
            {
                "assertion": "bounding_box",
                "target_component": "pulley",
                "length_mm": 60.0,
                "width_mm": 60.0,
                "height_mm": 20.0,
            },
            {"assertion": "part_center_radius", "target_component": "shaft", "radius_mm": 0.0},
            {"assertion": "part_center_radius", "target_component": "pulley", "radius_mm": 0.0},
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": False},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()

    workspace = Path(arguments.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, object] = {
        "schema": "cadforge.g06-smoke/0.1",
        "python": f"{__import__('sys').version_info.major}.{__import__('sys').version_info.minor}",
        "cases": {},
        "negative": {},
    }
    backend = Build123dMcpBackend(sidecar_config_for(Path(arguments.sidecar), workspace))
    service = GenerationService(backend)

    def run_case(label: str, spec_payload: dict, values: dict | None) -> dict:
        began = time.monotonic()
        spec = DesignSpec.model_validate(spec_payload)
        result = service.generate(spec, workspace, values=values)
        duration = round(time.monotonic() - began, 3)
        record = {
            "status": result.status,
            "overall_status": result.overall_status,
            "seconds": duration,
            "summary": result.verification["summary"],
            "manifest": (result.manifest_relative_path or "").replace("\\", "/"),
            "report": (result.report_relative_path or "").replace("\\", "/"),
            "previews": [p.view for p in result.previews],
            "artifacts": [
                {"kind": a.kind, "sha256": a.sha256, "size_bytes": a.size_bytes}
                for a in result.artifacts
            ],
            "failed_assertions": [
                a["kind"] for a in result.verification["assertions"] if a["status"] != "pass"
            ],
        }
        cases = evidence["cases"]
        assert isinstance(cases, dict)
        cases[label] = record
        return record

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

        run_case("table_canonical", _table_spec(False), None)
        table_alt_values = DesignSpec.model_validate(_table_spec(True)).validate_values({})
        del table_alt_values
        alt_table = DesignSpec.model_validate(_table_spec(True))
        run_case(
            "table_alternate",
            _table_spec(True),
            alt_table.validate_values(alt_table.default_values()),
        )

        run_case("enclosure_lid_canonical", _enclosure_lid_spec(3.0), None)
        run_case("enclosure_lid_alternate", _enclosure_lid_spec(4.5), None)

        run_case("fan_canonical", _fan_spec(True), None)
        fan_alt = _fan_spec(False)
        alt_spec = DesignSpec.model_validate(fan_alt)
        run_case("fan_alternate", fan_alt, alt_spec.default_values())

        run_case("shaft_pulley_canonical", _shaft_pulley_spec(12.05), None)
        run_case("shaft_pulley_alternate", _shaft_pulley_spec(16.0), None)

        # Negative: fan spec asserts wrong blade count (4 vs actual 5).
        negative = _fan_spec(True)
        negative["assertions"][0] = {
            "assertion": "component_count",
            "name_prefix": "blade_",
            "count": 4,
        }
        neg_result = run_case("negative_wrong_blade_count", negative, None)
        negative_entry = evidence["negative"]
        assert isinstance(negative_entry, dict)
        failed_kinds = set(neg_result.get("failed_assertions", []))
        negative_entry["wrong_blade_count_fail"] = (
            neg_result["status"] == "GENERATED_BUT_VERIFICATION_FAILED"
            and "component_count_prefix" in failed_kinds
        )

        evidence["sidecar_alive_after_runs"] = backend.health()
    finally:
        closed = time.monotonic()
        service.close()
        evidence["close_seconds"] = round(time.monotonic() - closed, 3)
        evidence["process_gone_after_close"] = not backend.health()

    output = Path(arguments.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")

    cases = evidence["cases"]
    assert isinstance(cases, dict)
    positive_labels = [k for k in cases if k != "negative_wrong_blade_count"]
    all_pass = all(cases[k]["status"] == "GENERATED_AND_VERIFIED" for k in positive_labels)
    neg_ok = cases.get("negative_wrong_blade_count", {}).get("status") == (
        "GENERATED_BUT_VERIFICATION_FAILED"
    )
    print(f"G06_SMOKE {'PASS' if all_pass and neg_ok else 'FAIL'} positives={len(positive_labels)}")
    return 0 if all_pass and neg_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
