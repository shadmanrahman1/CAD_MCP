"""Settings for connecting to the local FreeCAD bridge."""

from __future__ import annotations

import os
from dataclasses import dataclass

from opencad_freecad_adapter.exceptions import BridgeConfigurationError

DEFAULT_BRIDGE_HOST = "127.0.0.1"
DEFAULT_BRIDGE_PORT = 9787
DEFAULT_BRIDGE_TIMEOUT_SECONDS = 2.0


@dataclass(frozen=True)
class BridgeSettings:
    host: str = DEFAULT_BRIDGE_HOST
    port: int = DEFAULT_BRIDGE_PORT
    session_token: str = ""
    timeout_seconds: float = DEFAULT_BRIDGE_TIMEOUT_SECONDS

    def __post_init__(self) -> None:
        ensure_loopback_host(self.host)
        if not (1 <= self.port <= 65535):
            raise BridgeConfigurationError("bridge port must be between 1 and 65535")
        if not self.session_token.strip():
            raise BridgeConfigurationError("bridge session token is required")
        if self.timeout_seconds <= 0:
            raise BridgeConfigurationError("bridge timeout must be positive")


def ensure_loopback_host(host: str) -> None:
    if host != DEFAULT_BRIDGE_HOST:
        raise BridgeConfigurationError("OpenCAD bridge must bind/connect only to 127.0.0.1")


def get_bridge_settings() -> BridgeSettings:
    return BridgeSettings(
        host=os.environ.get("OPENCAD_BRIDGE_HOST", DEFAULT_BRIDGE_HOST),
        port=int(os.environ.get("OPENCAD_BRIDGE_PORT", str(DEFAULT_BRIDGE_PORT))),
        session_token=os.environ.get("OPENCAD_BRIDGE_TOKEN", ""),
        timeout_seconds=float(
            os.environ.get("OPENCAD_BRIDGE_TIMEOUT_SECONDS", str(DEFAULT_BRIDGE_TIMEOUT_SECONDS))
        ),
    )
