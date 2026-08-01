"""Strict alpha-bundle manifest contracts and archive path validation."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import Field, model_validator

from opencad_mcp.setup.installer import ComponentId, DestinationCategory, validate_relative_path
from opencad_mcp.setup.models import StrictModel

BUNDLE_SCHEMA_VERSION = "cadforge.alpha-bundle/0.7.1"


class SupportedRuntime(StrictModel):
    operating_system: Literal["Windows 10/11 64-bit"] = "Windows 10/11 64-bit"
    python: Literal[">=3.11,<3.12"] = ">=3.11,<3.12"
    freecad_validated: Literal["1.1.1"] = "1.1.1"
    freecad_supported_unvalidated: Literal["1.1.x"] = "1.1.x"
    bridge: Literal["0.1.0"] = "0.1.0"
    protocol: Literal["0.1"] = "0.1"
    mcp_sdk: Literal[">=1.28,<1.30"] = ">=1.28,<1.30"


class BundleComponent(StrictModel):
    component: ComponentId
    path: str = Field(min_length=1, max_length=512)
    media_type: str = Field(min_length=1, max_length=128)
    size_bytes: int = Field(ge=0, le=1_000_000_000)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    version: str = Field(min_length=1, max_length=64)
    destination: DestinationCategory
    required: bool

    @model_validator(mode="after")
    def validate_path(self) -> Self:
        if self.path != validate_relative_path(self.path):
            raise ValueError("bundle component path is not canonical")
        return self


class AlphaBundleManifest(StrictModel):
    schema_version: Literal["cadforge.alpha-bundle/0.7.1"] = Field(
        default=BUNDLE_SCHEMA_VERSION,
        alias="schema",
    )
    bundle_name: str = Field(pattern=r"^cadforge-alpha-0\.7\.1$", max_length=64)
    milestone: Literal["006F.1"] = "006F.1"
    product_version: Literal["0.7.1"] = "0.7.1"
    source_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    source_tag: str | None = Field(default=None, max_length=128)
    source_dirty: bool = False
    build_timestamp: datetime
    supported: SupportedRuntime = SupportedRuntime()
    components: tuple[BundleComponent, ...] = Field(min_length=1, max_length=4096)
    known_limitations: tuple[str, ...] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def validate_inventory(self) -> Self:
        paths = [component.path.casefold() for component in self.components]
        if len(paths) != len(set(paths)):
            raise ValueError("bundle manifest contains a Windows case collision")
        return self
