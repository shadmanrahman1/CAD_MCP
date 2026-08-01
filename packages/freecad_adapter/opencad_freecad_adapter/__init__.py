"""Client-side adapter for the local FreeCAD bridge."""

from opencad_freecad_adapter.bridge_client import BridgeClient, BridgeInspectionResult
from opencad_freecad_adapter.exceptions import BridgeCallError
from opencad_freecad_adapter.settings import BridgeSettings, get_bridge_settings

__all__ = [
    "BridgeCallError",
    "BridgeClient",
    "BridgeInspectionResult",
    "BridgeSettings",
    "get_bridge_settings",
]
