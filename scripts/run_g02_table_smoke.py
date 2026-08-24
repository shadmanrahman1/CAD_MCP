"""Run the real G-02 table generation smoke against the pinned sidecar.

Produces sanitized evidence: relative workspace paths only, no machine paths.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from opencad_designspec import DesignSpec
from opencad_generation.backend import Build123dMcpBackend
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
            {"component_id": "top", "kind": "panel", "quantity": 1, "parameter_refs": ["length"]},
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
            }
        ],
        "outputs": {"step": True, "stl": False, "preview_svg": True},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sidecar", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--output", required=True)
    arguments = parser.parse_args()

    workspace = Path(arguments.workspace)
    evidence: dict[str, object] = {
        "schema": "cadforge.g02-smoke/0.1",
        "python": f"{__import__('sys').version_info.major}.{__import__('sys').version_info.minor}",
        "runs": [],
    }
    backend = Build123dMcpBackend(sidecar_config_for(Path(arguments.sidecar), workspace))
    service = GenerationService(backend)
    spec = DesignSpec.model_validate(_table_spec())

    try:
        started = time.monotonic()
        backend.start()
        startup_s = time.monotonic() - started
        versions = backend.versions
        warmed = time.monotonic()
        backend.warmup()
        warmup_s = time.monotonic() - warmed

        second = spec.validate_values(
            spec.default_values()
            | {"length": 1400.0, "width": 800.0, "height": 760.0, "top_thickness": 25.0}
        )

        for label, values, repeats in (
            ("default_table", None, 10),
            ("second_parameter_set", second, 1),
        ):
            for index in range(repeats):
                began = time.monotonic()
                result = service.generate(spec, workspace, values=values)
                duration = time.monotonic() - began
                run_record: dict[str, object] = {
                    "label": label,
                    "index": index,
                    "status": result.status,
                    "generation_seconds": round(duration, 3),
                    "parameters": result.parameters,
                    "measurements": result.measurements,
                    "validation": result.validation,
                    "artifacts": [
                        {
                            "kind": artifact.kind,
                            "relative_path": artifact.relative_path.replace("\\", "/"),
                            "size_bytes": artifact.size_bytes,
                            "sha256": artifact.sha256,
                        }
                        for artifact in result.artifacts
                    ],
                    "manifest_relative_path": (result.manifest_relative_path or "").replace(
                        "\\", "/"
                    ),
                }
                evidence_runs = evidence["runs"]
                assert isinstance(evidence_runs, list)
                evidence_runs.append(run_record)

        evidence["backend_name"] = versions.backend_name if versions else None
        evidence["upstream_pin"] = versions.upstream_pin if versions else None
        evidence["build123d_version"] = versions.build123d_version if versions else None
        evidence["ocp_version"] = versions.ocp_version if versions else None
        evidence["startup_seconds"] = round(startup_s, 3)
        evidence["warmup_seconds"] = round(warmup_s, 3)
        evidence["sidecar_alive_after_runs"] = backend.health()
    finally:
        closed_started = time.monotonic()
        service.close()
        evidence["close_seconds"] = round(time.monotonic() - closed_started, 3)
        evidence["process_gone_after_close"] = not backend.health()

    output = Path(arguments.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(evidence, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")

    runs = evidence["runs"]
    assert isinstance(runs, list)
    passed = all(isinstance(run, dict) and run.get("status") == "generated" for run in runs)
    print(f"G02_SMOKE {'PASS' if passed else 'FAIL'} runs={len(runs)}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
