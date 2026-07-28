"""Canonical JSON-line encoding shared by preparation and socket writes."""

from __future__ import annotations

import json
from typing import Any, Protocol


class ResponseModel(Protocol):
    def model_dump(self, mode: str | None = None) -> dict[str, Any]: ...


def encode_response_line(envelope: ResponseModel) -> bytes:
    """Encode one canonical ASCII-safe UTF-8 response line."""

    return (
        json.dumps(
            envelope.model_dump(mode="json"),
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
        + b"\n"
    )
