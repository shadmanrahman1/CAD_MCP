"""CADForge DesignSpec: the model-neutral structured design contract."""

from __future__ import annotations

from opencad_designspec.limits import DESIGN_SPEC_SCHEMA_VERSION, DESIGN_SPEC_UNIT
from opencad_designspec.spec import (
    BoundingBoxAssertion,
    ComponentCountAssertion,
    ComponentSpec,
    CylindricalDiameterPresentAssertion,
    DesignSpec,
    HoleCenterRadiusAssertion,
    HoleCountAssertion,
    HoleDiameterAssertion,
    HoleSpacingAssertion,
    OutputRequirements,
    ParameterDefinition,
    WallThicknessAssertion,
)

__all__ = [
    "DESIGN_SPEC_SCHEMA_VERSION",
    "DESIGN_SPEC_UNIT",
    "BoundingBoxAssertion",
    "ComponentCountAssertion",
    "ComponentSpec",
    "CylindricalDiameterPresentAssertion",
    "DesignSpec",
    "HoleCenterRadiusAssertion",
    "HoleCountAssertion",
    "HoleDiameterAssertion",
    "HoleSpacingAssertion",
    "OutputRequirements",
    "ParameterDefinition",
    "WallThicknessAssertion",
]
