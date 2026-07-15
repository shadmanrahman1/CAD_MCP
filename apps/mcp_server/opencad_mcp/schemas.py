"""Strict schemas exposed by the MCP server."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HealthCheckResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    service: Literal["opencad-forge-mcp"] = "opencad-forge-mcp"
    status: Literal["ok"] = "ok"
    version: str = Field(min_length=1)
    mcp_sdk_version: str = Field(min_length=1)
    freecad_required: Literal[False] = False
    capabilities: tuple[Literal["health_check"], ...] = ("health_check",)
    generated_at: datetime
