"""FreeCAD-independent health-check logic."""

from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version

from opencad_mcp import __version__
from opencad_mcp.schemas import HealthCheckResponse


def installed_version(package_name: str) -> str:
    """Return an installed package version, or a stable marker when unavailable."""
    try:
        return version(package_name)
    except PackageNotFoundError:
        return "unknown"


def build_health_check() -> HealthCheckResponse:
    return HealthCheckResponse(
        version=__version__,
        mcp_sdk_version=installed_version("mcp"),
        generated_at=datetime.now(UTC),
    )
