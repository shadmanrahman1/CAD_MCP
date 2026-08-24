"""Attempt lineage records and index (cadforge.attempt-record/0.1)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ATTEMPT_RECORD_SCHEMA = "cadforge.attempt-record/0.1"
ATTEMPT_INDEX_SCHEMA = "cadforge.attempt-index/0.1"


def new_attempt_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass(frozen=True)
class PreviewRecord:
    view: str
    fmt: str
    relative_path: str
    size_bytes: int
    sha256: str

    def model_dump(self) -> dict[str, Any]:
        return {
            "view": self.view,
            "format": self.fmt,
            "relative_path": self.relative_path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
        }


@dataclass(frozen=True)
class AttemptRecord:
    attempt_id: str
    parent_attempt_id: str | None
    design_id: str
    design_spec_sha256: str
    recipe_id: str
    status: str
    source_relative_path: str
    source_sha256: str
    artifacts: tuple[dict[str, Any], ...]
    verification_report_relative_path: str | None
    verification_report_sha256: str | None
    verification_overall: str | None
    previews: tuple[PreviewRecord, ...] = field(default=())
    failure_classification: str | None = None
    repair_proposal_sha256: str | None = None
    backend_name: str | None = None
    upstream_pin: str | None = None

    def model_dump(self) -> dict[str, Any]:
        return {
            "schema": ATTEMPT_RECORD_SCHEMA,
            "attempt_id": self.attempt_id,
            "parent_attempt_id": self.parent_attempt_id,
            "design_id": self.design_id,
            "design_spec_sha256": self.design_spec_sha256,
            "recipe_id": self.recipe_id,
            "status": self.status,
            "source": {
                "relative_path": self.source_relative_path,
                "sha256": self.source_sha256,
            },
            "artifacts": list(self.artifacts),
            "verification": {
                "report_relative_path": self.verification_report_relative_path,
                "report_sha256": self.verification_report_sha256,
                "overall_status": self.verification_overall,
            },
            "previews": [preview.model_dump() for preview in self.previews],
            "failure_classification": self.failure_classification,
            "repair_proposal_sha256": self.repair_proposal_sha256,
            "backend": {
                "name": self.backend_name,
                "upstream_pin": self.upstream_pin,
            },
        }


def write_attempt_record(path: Path, record: AttemptRecord) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(record.model_dump(), ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    path.write_bytes(payload.encode("utf-8"))
    import hashlib

    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_attempt_index(
    path: Path,
    *,
    design_id: str,
    design_spec_sha256: str,
    entries: list[dict[str, Any]],
) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    index = {
        "schema": ATTEMPT_INDEX_SCHEMA,
        "design_id": design_id,
        "design_spec_sha256": design_spec_sha256,
        "attempts": entries,
    }
    payload = json.dumps(index, ensure_ascii=True, indent=2, sort_keys=True) + "\n"
    path.write_bytes(payload.encode("utf-8"))
    import hashlib

    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
