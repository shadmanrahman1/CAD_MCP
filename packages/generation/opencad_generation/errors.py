"""Typed generation error taxonomy; messages are safe for external surfaces."""

from __future__ import annotations

from enum import Enum


class GenerationErrorCode(str, Enum):
    SIDECAR_LAUNCH_FAILED = "SIDECAR_LAUNCH_FAILED"
    SIDECAR_HTTP_REJECTED = "SIDECAR_HTTP_REJECTED"
    SIDECAR_STARTUP_TIMEOUT = "SIDECAR_STARTUP_TIMEOUT"
    SIDECAR_DIED = "SIDECAR_DIED"
    SIDECAR_TIMEOUT = "SIDECAR_TIMEOUT"
    BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
    WORKSPACE_ESCAPE = "WORKSPACE_ESCAPE"
    RECIPE_INFEASIBLE = "RECIPE_INFEASIBLE"
    RECIPE_NOT_FOUND = "RECIPE_NOT_FOUND"
    SOURCE_SYNTAX = "SOURCE_SYNTAX"
    SOURCE_SECURITY_REFUSAL = "SOURCE_SECURITY_REFUSAL"
    SOURCE_EXECUTION_FAILED = "SOURCE_EXECUTION_FAILED"
    ARTIFACT_MISSING = "ARTIFACT_MISSING"
    MEASUREMENT_PARSE_FAILED = "MEASUREMENT_PARSE_FAILED"
    DIMENSION_MISMATCH = "DIMENSION_MISMATCH"
    VERIFICATION_INFRASTRUCTURE_FAILED = "VERIFICATION_INFRASTRUCTURE_FAILED"
    PREVIEW_FAILURE = "PREVIEW_FAILURE"
    REPAIR_PROPOSAL_INVALID = "REPAIR_PROPOSAL_INVALID"
    REPAIR_STALE_CONTEXT = "REPAIR_STALE_CONTEXT"


class GenerationError(Exception):
    """One sanitized generation failure carrying a typed code."""

    def __init__(self, code: GenerationErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:
        return f"{self.code.value}: {self.message}"
