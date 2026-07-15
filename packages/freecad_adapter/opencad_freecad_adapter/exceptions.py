"""Adapter exception types."""


class BridgeConfigurationError(ValueError):
    """Raised when local bridge settings would violate the security model."""
