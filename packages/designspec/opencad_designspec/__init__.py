"""CADForge DesignSpec: the model-neutral structured design contract."""

from __future__ import annotations

from opencad_designspec.limits import DESIGN_SPEC_SCHEMA_VERSION, DESIGN_SPEC_UNIT
from opencad_designspec.spec import (
    AngularSpacingAssertion,
    BoundingBoxAssertion,
    ComponentCountAssertion,
    ComponentPresentAssertion,
    ComponentSpec,
    CylindricalDiameterPresentAssertion,
    DesignSpec,
    HoleCenterRadiusAssertion,
    HoleCountAssertion,
    HoleDiameterAssertion,
    HoleSpacingAssertion,
    OutputRequirements,
    ParameterDefinition,
    PartCenterRadiusAssertion,
    WallThicknessAssertion,
)

__all__ = [
    "DESIGN_SPEC_SCHEMA_VERSION",
    "DESIGN_SPEC_UNIT",
    "AngularSpacingAssertion",
    "BoundingBoxAssertion",
    "ComponentCountAssertion",
    "ComponentPresentAssertion",
    "ComponentSpec",
    "CylindricalDiameterPresentAssertion",
    "DesignSpec",
    "HoleCenterRadiusAssertion",
    "HoleCountAssertion",
    "HoleDiameterAssertion",
    "HoleSpacingAssertion",
    "OutputRequirements",
    "ParameterDefinition",
    "PartCenterRadiusAssertion",
    "WallThicknessAssertion",
]
