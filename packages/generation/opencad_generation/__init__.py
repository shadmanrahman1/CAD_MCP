"""CADForge generation: reusable DesignSpec-driven geometry via build123d-mcp."""

from __future__ import annotations

from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.manifest import MANIFEST_SCHEMA
from opencad_generation.reverse_engineer import (
    CadInspectionReport,
    build_example_design_spec,
    compare_with_reference_step,
    draft_design_spec_from_observation,
    inspect_cad_file,
)
from opencad_generation.service import GenerationResult, GenerationService
from opencad_generation.sidecar import SidecarConfig, SidecarProcessController

GENERATION_SCHEMA_VERSION = MANIFEST_SCHEMA

__all__ = [
    "GENERATION_SCHEMA_VERSION",
    "CadInspectionReport",
    "GenerationError",
    "GenerationErrorCode",
    "GenerationResult",
    "GenerationService",
    "SidecarConfig",
    "SidecarProcessController",
    "build_example_design_spec",
    "compare_with_reference_step",
    "draft_design_spec_from_observation",
    "inspect_cad_file",
]
