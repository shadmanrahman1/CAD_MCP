"""DesignSpec v0.1 bounds, identifier rules, and closed vocabularies."""

from __future__ import annotations

import re

DESIGN_SPEC_SCHEMA_VERSION = "cadforge.design-spec/0.1"
DESIGN_SPEC_UNIT = "mm"

MAX_DESIGN_ID_LENGTH = 64
MAX_PARAMETER_NAME_LENGTH = 32
MAX_DESCRIPTION_CHARS = 500
MAX_PARAMETERS = 24
MAX_COMPONENTS = 32
MAX_ASSERTIONS = 64
MAX_COMPONENT_QUANTITY = 64
MAX_LINEAR_MM = 10_000_000.0

DESIGN_ID = re.compile(r"^[a-z][a-z0-9_-]{2,63}$")
PARAMETER_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
COMPONENT_ID = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")

DesignFamily = str

FAMILIES: frozenset[str] = frozenset(
    {
        "table",
        "shelf",
        "bracket",
        "mounting_plate",
        "spacer",
        "adapter",
        "spacer_adapter",
        "phone_case",
        "enclosure",
        "electronics_enclosure",
        "device_stand",
        "flange",
        "pulley",
        "fan",
        "table_assembly",
        "enclosure_lid",
        "shaft_pulley",
        "cyberdeck",
        "cyberdeck_enclosure",
        "custom_csg",
    }
)

COMPONENT_KINDS: frozenset[str] = frozenset(
    {
        "panel",
        "rectangular_post",
        "cylindrical_post",
        "shell_wall",
        "lip",
        "cutout_hole",
        "hole_pattern",
        "ring_flange",
        "boss",
        "adapter",
        "blade",
        "leg",
        "lid",
        "guard",
        "shaft",
        "hub",
        "motor_housing",
        "base",
        "heatsink",
        "bezel",
    }
)
