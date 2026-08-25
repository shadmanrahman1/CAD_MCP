"""Robustness runner and deterministic report generation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from opencad_generation.variation import VariationPlan


@dataclass(frozen=True)
class RobustnessCaseResult:
    case_id: str
    variant_label: str
    parameters: dict[str, float]
    status: str
    overall_status: str | None
    duration_s: float
    failed_assertions: list[str]

    def model_dump(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "variant_label": self.variant_label,
            "parameters": self.parameters,
            "status": self.status,
            "overall_status": self.overall_status,
            "duration_s": self.duration_s,
            "failed_assertions": self.failed_assertions,
        }


@dataclass(frozen=True)
class RobustnessReport:
    recipe_id: str
    policy_name: str
    required_count: int
    pass_count: int
    fail_count: int
    not_evaluable_count: int
    cases: tuple[dict[str, Any], ...]
    median_duration_s: float
    max_duration_s: float
    pass_rate: float


ROBUSTNESS_REPORT_SCHEMA = "cadforge.robustness-report/0.1"


def build_report(
    plan: VariationPlan,
    results: list[RobustnessCaseResult],
) -> RobustnessReport:
    passed = sum(1 for r in results if r.status == "GENERATED_AND_VERIFIED")
    failed = sum(1 for r in results if "VERIFICATION_FAILED" in (r.status or ""))
    not_eval = sum(1 for r in results if "INCOMPLETE" in (r.status or ""))
    durations = [r.duration_s for r in results if r.duration_s > 0]
    median = sorted(durations)[len(durations) // 2] if durations else 0.0
    mx = max(durations) if durations else 0.0
    rate = passed / len(results) if results else 0.0
    return RobustnessReport(
        recipe_id=plan.recipe_id,
        policy_name=plan.policy.value,
        required_count=len(results),
        pass_count=passed,
        fail_count=failed,
        not_evaluable_count=not_eval,
        cases=tuple(r.model_dump() for r in sorted(results, key=lambda x: x.case_id)),
        median_duration_s=round(median, 3),
        max_duration_s=round(mx, 3),
        pass_rate=rate,
    )
