"""Deterministic CADForge verification report (cadforge.verification-report/0.1)."""

from __future__ import annotations

import json
from typing import Any

from opencad_generation.evaluator import AssertionResult, aggregate
from opencad_generation.plan import VerificationPlan

VERIFICATION_REPORT_SCHEMA = "cadforge.verification-report/0.1"


def build_report(
    *,
    plan: VerificationPlan,
    results: tuple[AssertionResult, ...],
    versions: Any,
    validity_note: str,
) -> dict[str, Any]:
    ordered = sorted(results, key=lambda result: result.assertion_id)
    return {
        "verification_schema": VERIFICATION_REPORT_SCHEMA,
        "design_id": plan.design_id,
        "recipe_id": plan.recipe_id,
        "overall_status": aggregate(results),
        "assertions": [result.model_dump() for result in ordered],
        "summary": {
            "total": len(results),
            "passed": sum(1 for r in results if r.status == "pass"),
            "failed": sum(1 for r in results if r.status == "fail"),
            "not_evaluable": sum(1 for r in results if r.status == "not_evaluable"),
        },
        "warnings": _warnings_from(ordered),
        "measurement_provenance": {
            "backend_name": getattr(versions, "backend_name", None),
            "upstream_pin": getattr(versions, "upstream_pin", None),
            "build123d_version": getattr(versions, "build123d_version", None),
            "ocp_version": getattr(versions, "ocp_version", None),
            "validity_note": validity_note,
        },
    }


def _warnings_from(results: list[AssertionResult]) -> list[str]:
    warnings: list[str] = []
    for result in results:
        if result.status == "not_evaluable":
            warnings.append(f"{result.assertion_id}: {result.evidence_source}")
    return warnings


def serialize_report(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
