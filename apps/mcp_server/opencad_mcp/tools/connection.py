"""Connection-status MCP tool."""

from typing import Any

from opencad_freecad_adapter import BridgeClient, get_bridge_settings
from opencad_freecad_adapter.exceptions import BridgeConfigurationError
from opencad_protocol.errors import BridgeErrorCode, ErrorDetails
from opencad_protocol.handshake import DisconnectedConnectionStatus


def get_connection_status_tool() -> dict[str, Any]:
    try:
        settings = get_bridge_settings()
    except (BridgeConfigurationError, ValueError) as exc:
        return DisconnectedConnectionStatus(
            error=ErrorDetails(
                code=BridgeErrorCode.INVALID_REQUEST,
                retryable=False,
                message=str(exc),
            )
        ).model_dump(mode="json")

    status = BridgeClient(settings).get_connection_status()
    return status.model_dump(mode="json")
