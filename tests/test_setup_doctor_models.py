from __future__ import annotations

import json

import pytest
from opencad_mcp.setup.models import (
    CHECK_IDS,
    CheckId,
    CheckResult,
    CheckStatus,
    DoctorReport,
    ExitCode,
    Severity,
    clean_text,
)
from opencad_mcp.setup.render import render_human, render_json
from pydantic import ValidationError


def result(
    check_id: CheckId,
    *,
    status: CheckStatus = CheckStatus.HEALTHY,
    severity: Severity = Severity.INFO,
) -> CheckResult:
    return CheckResult(
        check_id=check_id,
        component="test",
        status=status,
        severity=severity,
        summary="bounded result",
        observed="observed",
        expected="expected",
        evidence=("one",),
        remediation=None,
        duration_ms=1,
        retryable=False,
        user_action_required=False,
    )


def report(*results: CheckResult) -> DoctorReport:
    return DoctorReport.from_results(
        run_id="doc_0123456789abcdef",
        generated_at="2026-08-01T00:00:00Z",
        results=results,
    )


def test_check_catalogue_is_frozen_and_ordered() -> None:
    assert CHECK_IDS == (
        "system.platform",
        "freecad.discovery",
        "freecad.version",
        "freecad.runtime",
        "addon.discovery",
        "addon.version",
        "addon.integrity",
        "addon.duplicates",
        "bridge.endpoint",
        "bridge.port",
        "bridge.authentication",
        "bridge.protocol",
        "bridge.version",
        "mcp.package",
        "mcp.entrypoint",
        "mcp.startup",
        "mcp.discovery",
        "versions.alignment",
        "bundle.integrity",
    )


def test_check_result_is_strict_and_closed_world() -> None:
    payload = result(CHECK_IDS[0]).model_dump()
    payload["unknown"] = True
    with pytest.raises(ValidationError):
        CheckResult.model_validate(payload)


@pytest.mark.parametrize("value", ["x" * 513, "token\x00value", "line\nvalue"])
def test_clean_text_bounds_and_removes_control_characters(value: str) -> None:
    cleaned = clean_text(value)
    assert len(cleaned) <= 512
    assert "\x00" not in cleaned
    assert "\n" not in cleaned


@pytest.mark.parametrize(
    ("statuses", "strict", "expected"),
    [
        ((CheckStatus.HEALTHY,), False, ExitCode.USABLE),
        ((CheckStatus.HEALTHY, CheckStatus.NOT_APPLICABLE), False, ExitCode.USABLE),
        ((CheckStatus.WARNING,), False, ExitCode.USABLE_WITH_WARNINGS),
        ((CheckStatus.BLOCKED,), False, ExitCode.NOT_USABLE),
        ((CheckStatus.FAILED,), False, ExitCode.NOT_USABLE),
        ((CheckStatus.WARNING,), True, ExitCode.NOT_USABLE),
    ],
)
def test_exit_code_policy(
    statuses: tuple[CheckStatus, ...], strict: bool, expected: ExitCode
) -> None:
    built = report(
        *(result(CHECK_IDS[index], status=status) for index, status in enumerate(statuses))
    )
    assert built.exit_code(strict=strict) is expected


def test_report_rejects_duplicate_or_out_of_order_check_ids() -> None:
    with pytest.raises(ValueError, match="ordered"):
        report(result(CHECK_IDS[1]), result(CHECK_IDS[0]))
    with pytest.raises(ValueError, match="duplicate"):
        report(result(CHECK_IDS[0]), result(CHECK_IDS[0]))


def test_human_and_json_render_the_same_underlying_order() -> None:
    built = report(result(CHECK_IDS[0]), result(CHECK_IDS[1], status=CheckStatus.WARNING))
    human = render_human(built, verbose=True)
    payload = json.loads(render_json(built))

    assert human.index(CHECK_IDS[0]) < human.index(CHECK_IDS[1])
    assert [item["check_id"] for item in payload["checks"]] == list(CHECK_IDS[:2])
    assert payload["overall"] == "warning"
    assert render_json(built) == render_json(built)


def test_nonverbose_human_output_excludes_evidence() -> None:
    built = report(result(CHECK_IDS[0]))
    assert "evidence:" not in render_human(built, verbose=False)
    assert "evidence:" in render_human(built, verbose=True)
