from datetime import datetime

import pytest
from opencad_mcp.health import build_health_check
from opencad_mcp.schemas import HealthCheckResponse
from opencad_mcp.server import health_check_tool
from pydantic import ValidationError


def test_health_check_is_freecad_independent() -> None:
    response = build_health_check()

    assert response.service == "opencad-forge-mcp"
    assert response.status == "ok"
    assert response.freecad_required is False
    assert response.capabilities == ("health_check",)
    assert isinstance(response.generated_at, datetime)


def test_health_check_tool_returns_schema_payload() -> None:
    payload = health_check_tool()
    response = HealthCheckResponse.model_validate(payload)

    assert response.status == "ok"
    assert payload["freecad_required"] is False


def test_health_check_response_rejects_unknown_fields() -> None:
    payload = build_health_check().model_dump()
    payload["unexpected"] = "not allowed"

    with pytest.raises(ValidationError):
        HealthCheckResponse.model_validate(payload)
