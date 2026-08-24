"""Bounded, sanitized RepairContext and strict RepairProposal contracts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from opencad_protocol.validation import (
    ProtocolValidationError,
    ensure_mapping,
    reject_unknown_fields,
    require_string,
)

REPAIR_PROPOSAL_SCHEMA = "cadforge.repair-proposal/0.1"
MAX_REPAIR_SOURCE_BYTES = 65536


@dataclass(frozen=True)
class FailedAssertionView:
    assertion_id: str
    kind: str
    target: str
    expected: dict[str, Any]
    actual: dict[str, Any] | None
    absolute_error: float | None

    def model_dump(self) -> dict[str, Any]:
        return {
            "assertion_id": self.assertion_id,
            "kind": self.kind,
            "target": self.target,
            "expected": self.expected,
            "actual": self.actual,
            "absolute_error": self.absolute_error,
        }


@dataclass(frozen=True)
class RepairContext:
    """Structured diagnostics for one failed attempt; no machine state."""

    design_id: str
    design_spec_sha256: str
    recipe_id: str
    attempt_id: str
    parent_source_sha256: str
    source_text: str
    failed_assertions: tuple[FailedAssertionView, ...]
    verification_overall: str
    preview_relative_paths: tuple[str, ...]
    backend_name: str
    build123d_version: str
    ocp_version: str

    def model_dump(self) -> dict[str, Any]:
        return {
            "schema": "cadforge.repair-context/0.1",
            "design_id": self.design_id,
            "design_spec_sha256": self.design_spec_sha256,
            "recipe_id": self.recipe_id,
            "attempt_id": self.attempt_id,
            "parent_source_sha256": self.parent_source_sha256,
            "source_text": self.source_text,
            "failed_assertions": [item.model_dump() for item in self.failed_assertions],
            "verification_overall": self.verification_overall,
            "preview_relative_paths": list(self.preview_relative_paths),
            "backend": {
                "name": self.backend_name,
                "build123d_version": self.build123d_version,
                "ocp_version": self.ocp_version,
            },
        }

    def to_json(self) -> str:
        return json.dumps(self.model_dump(), ensure_ascii=True, indent=2, sort_keys=True)


@dataclass(frozen=True)
class RepairProposal:
    attempt_id: str
    design_spec_sha256: str
    parent_source_sha256: str
    replacement_source: str
    schema: str = REPAIR_PROPOSAL_SCHEMA

    @classmethod
    def model_validate(cls, payload: Any) -> RepairProposal:
        mapping = ensure_mapping(payload, "RepairProposal")
        reject_unknown_fields(
            mapping,
            {
                "schema",
                "attempt_id",
                "design_spec_sha256",
                "parent_source_sha256",
                "replacement_source",
            },
            "RepairProposal",
        )
        if require_string(mapping, "schema") != REPAIR_PROPOSAL_SCHEMA:
            raise ProtocolValidationError("repair proposal schema is unsupported")
        replacement = require_string(mapping, "replacement_source")
        encoded = len(replacement.encode("utf-8"))
        if not 0 < encoded <= MAX_REPAIR_SOURCE_BYTES:
            raise ProtocolValidationError(
                f"replacement source must be within {MAX_REPAIR_SOURCE_BYTES} bytes"
            )
        proposal = cls(
            attempt_id=require_string(mapping, "attempt_id"),
            design_spec_sha256=require_string(mapping, "design_spec_sha256"),
            parent_source_sha256=require_string(mapping, "parent_source_sha256"),
            replacement_source=replacement,
        )
        return proposal

    def model_dump(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "attempt_id": self.attempt_id,
            "design_spec_sha256": self.design_spec_sha256,
            "parent_source_sha256": self.parent_source_sha256,
            "replacement_source": self.replacement_source,
        }


def validate_proposal_for_context(proposal: RepairProposal, context: RepairContext) -> None:
    """Fail-closed guards; stale/malformed/no-op proposals are rejected."""
    if not isinstance(proposal, RepairProposal):
        raise ProtocolValidationError("repair proposal payload is invalid")
    if proposal.schema != REPAIR_PROPOSAL_SCHEMA:
        raise ProtocolValidationError("repair proposal schema is unsupported")
    encoded = len(proposal.replacement_source.encode("utf-8"))
    if not 0 < encoded <= MAX_REPAIR_SOURCE_BYTES:
        raise ProtocolValidationError(
            f"replacement source must be within {MAX_REPAIR_SOURCE_BYTES} bytes"
        )
    if proposal.attempt_id != context.attempt_id:
        raise ProtocolValidationError("repair proposal targets a different attempt (stale context)")
    if proposal.design_spec_sha256 != context.design_spec_sha256:
        raise ProtocolValidationError(
            "repair proposal design fingerprint does not match the attempt"
        )
    if proposal.parent_source_sha256 != context.parent_source_sha256:
        raise ProtocolValidationError(
            "repair proposal parent source hash does not match the attempt"
        )
    from opencad_generation.hashing import sha256_text

    if sha256_text(proposal.replacement_source) == context.parent_source_sha256:
        raise ProtocolValidationError("repair proposal is a no-op replacement")
