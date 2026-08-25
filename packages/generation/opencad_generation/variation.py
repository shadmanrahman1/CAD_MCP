"""Deterministic variation plan generation for robustness testing."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum

from opencad_designspec.spec import DesignSpec


class SamplingPolicy(str, Enum):
    CANONICAL = "canonical"
    ONE_AT_A_TIME = "one_at_a_time"
    BOUNDARY = "boundary"
    DISCRETE = "discrete"


@dataclass(frozen=True)
class ParameterDomainEntry:
    """One parameter's valid test range derived from DesignSpec bounds."""

    name: str
    minimum: float
    maximum: float
    canonical: float
    discrete_step: float | None = None


@dataclass(frozen=True)
class VariationCase:
    case_id: str
    variant_label: str
    parameters: dict[str, float]


@dataclass(frozen=True)
class VariationPlan:
    recipe_id: str
    policy: SamplingPolicy
    cases: tuple[VariationCase, ...]

    @property
    def case_ids(self) -> tuple[str, ...]:
        return tuple(case.case_id for case in self.cases)


def _case_fingerprint(recipe_id: str, params: dict[str, float]) -> str:
    payload = json.dumps(
        {"recipe": recipe_id, "params": params},
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _make_case(recipe_id: str, label: str, params: dict[str, float]) -> VariationCase:
    return VariationCase(
        case_id=_case_fingerprint(recipe_id, params),
        variant_label=label,
        parameters=dict(sorted(params.items())),
    )


def build_variation_plan(
    spec: DesignSpec,
    recipe_id: str,
    *,
    policy: SamplingPolicy = SamplingPolicy.ONE_AT_A_TIME,
    interior_fraction: float = 0.25,
) -> VariationPlan:
    """Compile a deterministic set of variation cases from a validated spec."""
    if not 0.0 < interior_fraction < 0.5:
        raise ValueError("interior_fraction must be in (0, 0.5)")
    definitions = {p.name: p for p in spec.parameters}
    canonical = {name: d.default for name, d in definitions.items()}
    cases: list[VariationCase] = [_make_case(recipe_id, "canonical", dict(canonical))]

    if policy == SamplingPolicy.CANONICAL:
        return VariationPlan(recipe_id=recipe_id, policy=policy, cases=tuple(cases))

    for param_def in sorted(spec.parameters, key=lambda pd: pd.name):
        lo = param_def.minimum
        hi = param_def.maximum
        mid_lo = round(lo + (hi - lo) * interior_fraction, 6)
        mid_hi = round(hi - (hi - lo) * interior_fraction, 6)

        for label, value in (
            ("min", lo),
            ("mid_low", mid_lo),
            ("mid_high", mid_hi),
            ("max", hi),
        ):
            variant = dict(canonical)
            variant[param_def.name] = value
            case_label = f"{param_def.name}:{label}"
            cases.append(_make_case(recipe_id, case_label, variant))

    if policy == SamplingPolicy.BOUNDARY or policy == SamplingPolicy.ONE_AT_A_TIME:
        return VariationPlan(recipe_id=recipe_id, policy=policy, cases=tuple(cases))

    return VariationPlan(recipe_id=recipe_id, policy=policy, cases=tuple(cases))
