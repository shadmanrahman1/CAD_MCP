"""Client-side adapter for the local FreeCAD bridge."""

from opencad_freecad_adapter.bridge_client import BridgeClient
from opencad_freecad_adapter.settings import BridgeSettings, get_bridge_settings

__all__ = ["BridgeClient", "BridgeSettings", "get_bridge_settings"]
