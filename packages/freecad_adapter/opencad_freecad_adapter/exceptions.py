"""Adapter exception types."""

from opencad_protocol.errors import ErrorDetails


class BridgeConfigurationError(ValueError):
    """Raised when local bridge settings would violate the security model."""


class BridgeCallError(RuntimeError):
    """A typed, sanitized failure returned by or enforced around the bridge."""

    def __init__(self, error: ErrorDetails) -> None:
        super().__init__(error.message)
        self.error = error
