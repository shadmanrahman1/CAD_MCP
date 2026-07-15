"""Security constants and helpers for the bridge protocol."""

MAX_PAYLOAD_BYTES = 65_536

FORBIDDEN_METHOD_MARKERS = (
    "python",
    "execute",
    "shell",
    "file",
    "filesystem",
    "macro",
    "save",
    "export",
    "open_document",
)


def is_forbidden_method(method: str) -> bool:
    lowered = method.lower()
    return any(marker in lowered for marker in FORBIDDEN_METHOD_MARKERS)
