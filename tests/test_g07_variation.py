"""G-07 variation plan generation and robustness framework tests."""

from __future__ import annotations

import pytest
from opencad_designspec import DesignSpec
from opencad_generation.variation import (
    SamplingPolicy,
    build_variation_plan,
)


def _spec(family: str = "phone_case") -> DesignSpec:
    return DesignSpec.model_validate(
        {
            "schema_version": "cadforge.design-spec/0.1",
            "design_id": "robustness-probe",
            "units": "mm",
            "family": family,
            "description": "probe",
            "parameters": [
                {"name": n, "description": n, "minimum": lo, "maximum": hi, "default": d}
                for n, lo, hi, d in (
                    ("width", 50.0, 100.0, 76.0),
                    ("height", 120.0, 200.0, 160.0),
                    ("depth", 5.0, 15.0, 8.0),
                )
            ],
            "components": [],
            "assertions": [{"assertion": "hole_count", "count": 0}],
            "outputs": {"step": True, "stl": False, "preview_svg": False},
        }
    )


def test_canonical_plan_produces_exactly_one_case() -> None:
    plan = build_variation_plan(_spec(), "test/0.1", policy=SamplingPolicy.CANONICAL)
    assert len(plan.cases) == 1
    assert plan.cases[0].variant_label == "canonical"
    assert plan.cases[0].parameters["width"] == 76.0


def test_oat_produces_4_cases_per_parameter() -> None:
    spec = _spec()
    plan = build_variation_plan(spec, "test/0.1", policy=SamplingPolicy.ONE_AT_A_TIME)
    # 3 params × 4 values (min/mid_low/mid_high/max) + 1 canonical
    assert len(plan.cases) == 1 + 3 * 4
    labels = [case.variant_label for case in plan.cases]
    assert labels[0] == "canonical"
    for param_name in ("depth", "height", "width"):
        for label in ("max", "mid_high", "mid_low", "min"):
            assert f"{param_name}:{label}" in labels


def test_oat_cases_vary_one_param_at_a_time() -> None:
    spec = _spec()
    plan = build_variation_plan(spec, "t", policy=SamplingPolicy.ONE_AT_A_TIME)
    canonical = plan.cases[0].parameters
    for case in plan.cases[1:]:
        changed = [k for k in canonical if case.parameters[k] != canonical[k]]
        assert len(changed) <= 1, f"case {case.case_id} changed {changed}"


def test_case_ids_are_deterministic() -> None:
    plan_a = build_variation_plan(_spec(), "t", policy=SamplingPolicy.CANONICAL)
    plan_b = build_variation_plan(_spec(), "t", policy=SamplingPolicy.CANONICAL)
    assert [c.case_id for c in plan_a.cases] == [c.case_id for c in plan_b.cases]


def test_case_ids_differ_for_different_params() -> None:
    spec = _spec()
    plan = build_variation_plan(spec, "t", policy=SamplingPolicy.ONE_AT_A_TIME)
    ids = [c.case_id for c in plan.cases]
    assert len(set(ids)) == len(ids), "case IDs must be unique"


def test_boundary_values_match_spec_bounds() -> None:
    spec = _spec()
    plan = build_variation_plan(spec, "t", policy=SamplingPolicy.BOUNDARY)
    width_cases = [c for c in plan.cases if c.variant_label.startswith("width:")]
    values = {c.parameters["width"] for c in width_cases}
    assert min(values) == pytest.approx(50.0)
    assert max(values) == pytest.approx(100.0)


def test_invalid_interior_fraction_rejected() -> None:
    with pytest.raises(ValueError, match="interior_fraction"):
        build_variation_plan(_spec(), "t", interior_fraction=0.0)
    with pytest.raises(ValueError, match="interior_fraction"):
        build_variation_plan(_spec(), "t", interior_fraction=-0.1)
