"""G-05 recipe library benchmark: 9 families x canonical/alternate parameter sets.

Runs every validated case end-to-end through one warm managed sidecar
lifecycle and records sanitized evidence with per-case durations, statuses,
artifact hashes, and preview hashes.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
from opencad_generation.service import GenerationService, sidecar_config_for


def _spec(
    family: str, design_id: str, params: list[tuple], assertions: list[dict], components: list[dict]
) -> dict:
    return {
        "schema_version": "cadforge.design-spec/0.1",
        "design_id": design_id,
        "units": "mm",
        "family": family,
        "description": f"{family} benchmark case",
        "parameters": [
            {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
            for n, lo, hi, d in params
        ],
        "components": components,
        "assertions": assertions,
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def _cases() -> list[dict]:
    plate_components = [
        {"component_id": "plate", "kind": "panel", "quantity": 1, "parameter_refs": []}
    ]
    flange_components = [
        {"component_id": "flange", "kind": "ring_flange", "quantity": 1, "parameter_refs": []}
    ]
    table_components = [
        {"component_id": "tabletop", "kind": "panel", "quantity": 1, "parameter_refs": ["length"]},
        {"component_id": "legs", "kind": "rectangular_post", "quantity": 4, "parameter_refs": []},
    ]
    bracket_components = [
        {"component_id": "bracket", "kind": "panel", "quantity": 1, "parameter_refs": ["length"]}
    ]
    spacer_components = [
        {"component_id": "spacer", "kind": "adapter", "quantity": 1, "parameter_refs": []}
    ]
    pulley_components = [
        {"component_id": "pulley", "kind": "adapter", "quantity": 1, "parameter_refs": []}
    ]
    stand_components = [
        {"component_id": "stand_base", "kind": "panel", "quantity": 1, "parameter_refs": []},
        {"component_id": "back_panel", "kind": "panel", "quantity": 1, "parameter_refs": []},
    ]
    enclosure_components = [
        {"component_id": "enclosure_body", "kind": "panel", "quantity": 1, "parameter_refs": []}
    ]
    case_components = [
        {"component_id": "case_body", "kind": "panel", "quantity": 1, "parameter_refs": []}
    ]

    cases: list[dict] = []

    def add(
        family: str,
        design_id: str,
        params: list[tuple],
        defaults: dict[str, float],
        alternate: dict[str, float],
        assertions: list[dict],
        components: list[dict],
    ):
        base_defaults = {n: d for n, _lo, _hi, d in params}
        cases.append(
            {
                "family": family,
                "canonical": {
                    "payload": _spec(family, design_id + "-canon", params, assertions, components),
                    "values": None,
                },
                "alternate": {
                    "payload": _spec(family, design_id + "-alt", params, assertions, components),
                    "values": {**base_defaults, **defaults, **alternate},
                },
            }
        )

    table_params = [
        ("length", 400.0, 2400.0, 1200.0),
        ("width", 300.0, 1200.0, 700.0),
        ("height", 500.0, 900.0, 750.0),
        ("top_thickness", 15.0, 60.0, 30.0),
        ("leg_width", 30.0, 120.0, 60.0),
        ("leg_depth", 30.0, 120.0, 60.0),
        ("leg_inset_x", 20.0, 200.0, 50.0),
        ("leg_inset_y", 20.0, 150.0, 50.0),
    ]
    table_assertions = [
        {"assertion": "bounding_box", "length_mm": 1200.0, "width_mm": 700.0, "height_mm": 750.0},
        {"assertion": "wall_thickness", "thickness_mm": 30.0},
        {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
    ]
    table_alt_values = {
        "length": 1400.0,
        "width": 800.0,
        "height": 760.0,
        "top_thickness": 25.0,
    }
    add(
        "table",
        "bench-table",
        table_params,
        {},
        table_alt_values,
        table_assertions,
        table_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = [
        {
            "assertion": "bounding_box",
            "length_mm": 1400.0,
            "width_mm": 800.0,
            "height_mm": 760.0,
        },
        {"assertion": "wall_thickness", "thickness_mm": 25.0},
        {"assertion": "component_count", "name_prefix": "leg_", "count": 4},
    ]

    bracket_params = [
        ("length", 40.0, 400.0, 100.0),
        ("width", 20.0, 200.0, 60.0),
        ("thickness", 2.0, 50.0, 10.0),
        ("hole_diameter", 1.0, 20.0, 5.0),
        ("hole_center_spacing", 10.0, 90.0, 70.0),
    ]
    bracket_assertions = [
        {"assertion": "bounding_box", "length_mm": 100.0, "width_mm": 60.0, "height_mm": 10.0},
        {"assertion": "wall_thickness", "thickness_mm": 10.0},
        {"assertion": "hole_count", "count": 2},
        {"assertion": "hole_diameter", "diameter_mm": 5.0},
        {"assertion": "hole_spacing", "spacing_mm": 70.0},
    ]
    add("bracket", "bench-bracket", bracket_params, {}, {}, bracket_assertions, bracket_components)

    spacer_params = [
        ("outer_diameter", 6.0, 200.0, 20.0),
        ("inner_diameter", 3.0, 190.0, 10.0),
        ("length", 5.0, 300.0, 25.0),
    ]
    spacer_assertions = [
        {"assertion": "bounding_box", "length_mm": 20.0, "width_mm": 20.0, "height_mm": 25.0},
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "spacer",
            "diameter_mm": 10.0,
            "minimum_count": 1,
        },
    ]
    spacer_assertions_alt = [
        {"assertion": "bounding_box", "length_mm": 30.0, "width_mm": 30.0, "height_mm": 40.0},
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "spacer",
            "diameter_mm": 16.0,
            "minimum_count": 1,
        },
    ]
    add(
        "spacer_adapter",
        "bench-spacer",
        spacer_params,
        {},
        {"outer_diameter": 30.0, "inner_diameter": 16.0, "length": 40.0},
        spacer_assertions,
        spacer_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = spacer_assertions_alt

    plate_params = [
        ("length", 40.0, 400.0, 120.0),
        ("width", 20.0, 300.0, 80.0),
        ("thickness", 2.0, 30.0, 5.0),
        ("hole_diameter", 1.0, 15.0, 6.0),
        ("hole_inset_x", 5.0, 60.0, 12.0),
        ("hole_inset_y", 5.0, 40.0, 10.0),
    ]
    plate_assertions = [
        {"assertion": "bounding_box", "length_mm": 120.0, "width_mm": 80.0, "height_mm": 5.0},
        {"assertion": "wall_thickness", "thickness_mm": 5.0},
        {"assertion": "hole_count", "count": 4},
        {"assertion": "hole_diameter", "diameter_mm": 6.0},
    ]
    plate_assertions_alt = [
        {"assertion": "bounding_box", "length_mm": 160.0, "width_mm": 100.0, "height_mm": 8.0},
        {"assertion": "wall_thickness", "thickness_mm": 8.0},
        {"assertion": "hole_count", "count": 4},
        {"assertion": "hole_diameter", "diameter_mm": 8.0},
    ]
    alt_plate = {"length": 160.0, "width": 100.0, "thickness": 8.0, "hole_diameter": 8.0}
    add(
        "mounting_plate",
        "bench-plate",
        plate_params,
        {},
        alt_plate,
        plate_assertions,
        plate_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = plate_assertions_alt

    flange_params = [
        ("outer_diameter", 30.0, 400.0, 100.0),
        ("bore_diameter", 10.0, 300.0, 40.0),
        ("thickness", 2.0, 50.0, 10.0),
        ("bolt_hole_diameter", 2.0, 20.0, 8.0),
        ("bolt_circle_diameter", 20.0, 380.0, 75.0),
        ("bolt_hole_count", 2.0, 24.0, 4.0),
    ]
    flange_assertions = [
        {"assertion": "bounding_box", "length_mm": 100.0, "width_mm": 100.0, "height_mm": 10.0},
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "flange",
            "diameter_mm": 40.0,
            "minimum_count": 1,
        },
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "flange",
            "diameter_mm": 8.0,
            "minimum_count": 4,
        },
        {"assertion": "hole_count", "count": 5},
        {
            "assertion": "hole_center_radius",
            "target_component": "flange",
            "radius_mm": 37.5,
            "minimum_radius_mm": 25.0,
        },
    ]
    alt_flange = {"bolt_hole_count": 6.0, "outer_diameter": 140.0, "bolt_circle_diameter": 110.0}
    add(
        "flange",
        "bench-flange",
        flange_params,
        {},
        alt_flange,
        flange_assertions,
        flange_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = [
        {"assertion": "bounding_box", "length_mm": 140.0, "width_mm": 140.0, "height_mm": 10.0},
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "flange",
            "diameter_mm": 40.0,
            "minimum_count": 1,
        },
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "flange",
            "diameter_mm": 8.0,
            "minimum_count": 6,
        },
        {"assertion": "hole_count", "count": 7},
        {
            "assertion": "hole_center_radius",
            "target_component": "flange",
            "radius_mm": 55.0,
            "minimum_radius_mm": 25.0,
        },
    ]

    pulley_params = [
        ("outer_diameter", 20.0, 300.0, 60.0),
        ("width", 6.0, 80.0, 20.0),
        ("bore_diameter", 4.0, 100.0, 12.0),
        ("groove_depth", 1.0, 20.0, 4.0),
        ("groove_width", 2.0, 60.0, 8.0),
    ]
    pulley_assertions = [
        {"assertion": "bounding_box", "length_mm": 60.0, "width_mm": 60.0, "height_mm": 20.0},
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "pulley",
            "diameter_mm": 12.0,
            "minimum_count": 1,
        },
    ]
    pulley_assertions_alt = [
        {"assertion": "bounding_box", "length_mm": 90.0, "width_mm": 90.0, "height_mm": 26.0},
        {
            "assertion": "cylindrical_diameter_present",
            "target_component": "pulley",
            "diameter_mm": 16.0,
            "minimum_count": 1,
        },
    ]
    alt_pulley = {"outer_diameter": 90.0, "width": 26.0, "bore_diameter": 16.0}
    add(
        "pulley",
        "bench-pulley",
        pulley_params,
        {},
        alt_pulley,
        pulley_assertions,
        pulley_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = pulley_assertions_alt

    stand_params = [
        ("base_length", 50.0, 300.0, 90.0),
        ("base_width", 40.0, 250.0, 70.0),
        ("base_thickness", 3.0, 20.0, 6.0),
        ("back_height", 40.0, 300.0, 110.0),
        ("back_thickness", 3.0, 25.0, 8.0),
        ("slot_width", 20.0, 200.0, 60.0),
        ("slot_depth", 2.0, 10.0, 5.0),
        ("slot_height", 6.0, 60.0, 14.0),
    ]
    stand_assertions = [
        {
            "assertion": "bounding_box",
            "target_component": "stand_base",
            "length_mm": 90.0,
            "width_mm": 70.0,
            "height_mm": 6.0,
        }
    ]
    alt_stand = {"base_length": 120.0, "base_width": 90.0, "back_height": 150.0, "slot_width": 70.0}
    add(
        "device_stand",
        "bench-stand",
        stand_params,
        {},
        alt_stand,
        stand_assertions,
        stand_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = [
        {
            "assertion": "bounding_box",
            "target_component": "stand_base",
            "length_mm": 120.0,
            "width_mm": 90.0,
            "height_mm": 6.0,
        }
    ]

    enclosure_params = [
        ("outer_length", 40.0, 500.0, 120.0),
        ("outer_width", 30.0, 400.0, 80.0),
        ("outer_height", 15.0, 200.0, 35.0),
        ("wall_thickness", 1.0, 10.0, 2.5),
        ("floor_thickness", 1.0, 10.0, 2.0),
    ]
    enclosure_assertions = [
        {
            "assertion": "bounding_box",
            "target_component": "cavity",
            "length_mm": 115.0,
            "width_mm": 75.0,
            "height_mm": 35.0,
        }
    ]
    alt_enclosure = {"outer_length": 150.0, "outer_width": 100.0, "outer_height": 45.0}
    add(
        "electronics_enclosure",
        "bench-enclosure",
        enclosure_params,
        {},
        alt_enclosure,
        enclosure_assertions,
        enclosure_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = [
        {
            "assertion": "bounding_box",
            "target_component": "cavity",
            "length_mm": 145.0,
            "width_mm": 95.0,
            "height_mm": 45.0,
        }
    ]

    case_params = [
        ("phone_width", 50.0, 100.0, 76.0),
        ("phone_height", 120.0, 200.0, 160.0),
        ("phone_depth", 5.0, 15.0, 8.0),
        ("clearance", 0.01, 2.0, 0.4),
        ("wall_thickness", 1.0, 6.0, 2.0),
        ("back_thickness", 1.0, 6.0, 2.0),
        ("lip_height", 0.4, 4.0, 1.2),
        ("camera_width", 10.0, 60.0, 26.0),
        ("camera_height", 10.0, 60.0, 26.0),
        ("camera_offset_y", 20.0, 70.0, 55.0),
    ]
    case_assertions = [
        {
            "assertion": "bounding_box",
            "target_component": "device_pocket",
            "length_mm": 76.8,
            "width_mm": 160.8,
            "height_mm": 12.0,
        }
    ]
    alt_case = {
        "phone_width": 68.0,
        "phone_height": 145.0,
        "phone_depth": 9.5,
        "camera_offset_y": 45.0,
    }
    add(
        "phone_case",
        "bench-phone-case",
        case_params,
        {},
        alt_case,
        case_assertions,
        case_components,
    )
    cases[-1]["alternate"]["payload"]["assertions"] = [
        {
            "assertion": "bounding_box",
            "target_component": "device_pocket",
            "length_mm": 68.8,
            "width_mm": 145.8,
            "height_mm": 13.5,
        }
    ]

    return cases


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()

    workspace = Path(arguments.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, object] = {
        "schema": "cadforge.g05-benchmark/0.1",
        "python": f"{__import__('sys').version_info.major}.{__import__('sys').version_info.minor}",
        "cases": [],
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

        for case in _cases():
            family = case["family"]
            for variant in ("canonical", "alternate"):
                entry = case[variant]
                spec = DesignSpec.model_validate(entry["payload"])
                values = entry["values"]
                began = time.monotonic()
                result = service.generate(spec, workspace, values=values)
                duration = round(time.monotonic() - began, 3)
                record = {
                    "family": family,
                    "variant": variant,
                    "status": result.status,
                    "overall_status": result.overall_status,
                    "generation_seconds": duration,
                    "summary": result.verification["summary"],
                    "artifacts": [
                        {
                            "kind": a.kind,
                            "relative_path": a.relative_path.replace("\\", "/"),
                            "size_bytes": a.size_bytes,
                            "sha256": a.sha256,
                        }
                        for a in result.artifacts
                    ],
                    "previews": [p.model_dump() for p in result.previews],
                    "manifest_relative_path": (result.manifest_relative_path or "").replace(
                        "\\", "/"
                    ),
                    "report_relative_path": (result.report_relative_path or "").replace("\\", "/"),
                }
                runs = evidence["cases"]
                assert isinstance(runs, list)
                runs.append(record)

        evidence["sidecar_alive_after_runs"] = backend.health()
    finally:
        closed = time.monotonic()
        service.close()
        evidence["close_seconds"] = round(time.monotonic() - closed, 3)
        evidence["process_gone_after_close"] = not backend.health()

    output = Path(arguments.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")

    runs_raw = evidence["cases"]
    assert isinstance(runs_raw, list)
    runs = [r for r in runs_raw if isinstance(r, dict)]
    ok = all(
        r.get("status") == "GENERATED_AND_VERIFIED" and r.get("overall_status") == "pass"
        for r in runs
    )
    print(f"G05_BENCHMARK {'PASS' if ok else 'FAIL'} cases={len(runs)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
