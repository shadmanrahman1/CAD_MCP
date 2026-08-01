"""Deterministic human and JSON rendering for setup-doctor reports."""

from __future__ import annotations

from opencad_mcp.setup.models import DoctorReport


def render_json(report: DoctorReport) -> str:
    """Render the strict report as the only JSON-mode stdout payload."""

    return report.model_dump_json(by_alias=True, indent=2)


def render_human(report: DoctorReport, *, verbose: bool) -> str:
    lines = [
        f"CADForge doctor {report.product_version} — {report.overall.value}",
        "Mode: diagnostic, read-only, local, telemetry-free",
        "",
    ]
    for result in report.checks:
        lines.append(f"[{result.status.value.upper():14}] {result.check_id}: {result.summary}")
        if result.observed is not None:
            lines.append(f"  observed: {result.observed}")
        if result.expected is not None:
            lines.append(f"  expected: {result.expected}")
        if result.remediation is not None:
            lines.append(f"  remediation: {result.remediation}")
        if verbose:
            for item in result.evidence:
                lines.append(f"  evidence: {item}")
            lines.append(f"  duration_ms: {result.duration_ms}")
    lines.extend(
        [
            "",
            "No changes were made. CADForge doctor has no repair mode.",
            f"Run ID: {report.run_id}",
        ]
    )
    return "\n".join(lines)
