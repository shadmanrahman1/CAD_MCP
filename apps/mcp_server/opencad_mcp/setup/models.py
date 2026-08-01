"""Strict public result models for ``cadforge doctor``."""

from __future__ import annotations

import re
from datetime import datetime
from enum import Enum, IntEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from opencad_mcp import __version__

DOCTOR_SCHEMA_VERSION = "cadforge.doctor/0.7.1"
MAX_TEXT_LENGTH = 512
MAX_EVIDENCE_ITEMS = 8

CHECK_IDS = (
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

CheckId = Literal[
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
]


class StrictModel(BaseModel):
    """Closed-world base used by every setup schema."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class CheckStatus(str, Enum):
    HEALTHY = "healthy"
    WARNING = "warning"
    FAILED = "failed"
    BLOCKED = "blocked"
    NOT_APPLICABLE = "not_applicable"


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class OverallStatus(str, Enum):
    HEALTHY = "healthy"
    WARNING = "warning"
    FAILED = "failed"
    BLOCKED = "blocked"


class ExitCode(IntEnum):
    """Stable doctor process exit codes."""

    USABLE = 0
    USABLE_WITH_WARNINGS = 1
    NOT_USABLE = 2
    USAGE_ERROR = 64
    INTERNAL_ERROR = 70


def clean_text(value: object, *, max_length: int = MAX_TEXT_LENGTH) -> str:
    """Return a single-line bounded representation of untrusted diagnostic text."""

    text = str(value)
    text = "".join(
        " " if ord(character) < 32 or ord(character) == 127 else character for character in text
    )
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "unavailable"
    if len(text) > max_length:
        return text[: max_length - 3] + "..."
    return text


class CheckResult(StrictModel):
    check_id: CheckId
    component: str = Field(min_length=1, max_length=64)
    status: CheckStatus
    severity: Severity
    summary: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    observed: str | None = Field(default=None, max_length=MAX_TEXT_LENGTH)
    expected: str | None = Field(default=None, max_length=MAX_TEXT_LENGTH)
    evidence: tuple[str, ...] = Field(default=(), max_length=MAX_EVIDENCE_ITEMS)
    remediation: str | None = Field(default=None, max_length=MAX_TEXT_LENGTH)
    duration_ms: int = Field(ge=0, le=600_000)
    retryable: bool
    user_action_required: bool

    @model_validator(mode="after")
    def validate_bounded_text(self) -> Self:
        fields = (self.component, self.summary, self.observed, self.expected, self.remediation)
        if any(value is not None and value != clean_text(value) for value in fields):
            raise ValueError("diagnostic text must be sanitized and single-line")
        if any(item != clean_text(item) for item in self.evidence):
            raise ValueError("diagnostic evidence must be sanitized and single-line")
        return self


class DoctorReport(StrictModel):
    schema_version: Literal["cadforge.doctor/0.7.1"] = Field(
        default=DOCTOR_SCHEMA_VERSION,
        alias="schema",
    )
    product: Literal["CADForge"] = "CADForge"
    product_version: str = Field(default=__version__, min_length=1, max_length=32)
    milestone: Literal["006F.1"] = "006F.1"
    run_id: str = Field(pattern=r"^doc_[0-9a-f]{16,32}$", max_length=36)
    generated_at: datetime
    mode: Literal["read_only"] = "read_only"
    overall: OverallStatus
    checks: tuple[CheckResult, ...] = Field(min_length=1, max_length=len(CHECK_IDS))

    @classmethod
    def from_results(
        cls,
        *,
        run_id: str,
        generated_at: str | datetime,
        results: tuple[CheckResult, ...] | list[CheckResult],
    ) -> DoctorReport:
        ordered = tuple(results)
        identifiers = tuple(item.check_id for item in ordered)
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("doctor results contain duplicate check IDs")
        expected_order = tuple(check_id for check_id in CHECK_IDS if check_id in identifiers)
        if identifiers != expected_order:
            raise ValueError("doctor results must be ordered by the frozen check catalogue")
        statuses = {item.status for item in ordered}
        if CheckStatus.FAILED in statuses:
            overall = OverallStatus.FAILED
        elif CheckStatus.BLOCKED in statuses:
            overall = OverallStatus.BLOCKED
        elif CheckStatus.WARNING in statuses:
            overall = OverallStatus.WARNING
        else:
            overall = OverallStatus.HEALTHY
        timestamp = generated_at
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        return cls(
            run_id=run_id,
            generated_at=timestamp,
            overall=overall,
            checks=ordered,
        )

    def exit_code(self, *, strict: bool = False) -> ExitCode:
        if self.overall in {OverallStatus.FAILED, OverallStatus.BLOCKED}:
            return ExitCode.NOT_USABLE
        if self.overall is OverallStatus.WARNING:
            return ExitCode.NOT_USABLE if strict else ExitCode.USABLE_WITH_WARNINGS
        return ExitCode.USABLE
