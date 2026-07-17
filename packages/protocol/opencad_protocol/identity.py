"""Session-scoped opaque identity contracts for read-only inspection.

006B defines identity syntax and lifecycle only; it does not implement a runtime
identity map. IDs are generated server-side and are valid only inside the active
bridge identity session:

- label changes do not change object identity;
- closing a document makes its document/object IDs stale;
- reopening the same file creates new document/object IDs;
- restarting the bridge creates a new identity session;
- deleted objects become stale;
- snapshot creation always creates a new snapshot ID.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, ClassVar, Self

from opencad_protocol.limits import (
    MAX_ID_LENGTH,
    MAX_IDENTITY_SESSION_ID_LENGTH,
    OPAQUE_ID_TOKEN_LENGTH,
)
from opencad_protocol.validation import ProtocolValidationError, require_string

_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{22}$")
_MEMORY_ADDRESS_PATTERN = re.compile(r"0x[0-9A-Fa-f]{4,}")


@dataclass(frozen=True, order=True)
class _PrefixedSessionId:
    value: str

    prefix: ClassVar[str]
    model_name: ClassVar[str]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "value",
            _clean_prefixed_id(self.value, self.prefix, self.model_name),
        )

    @classmethod
    def model_validate(cls, payload: Any) -> Self:
        if isinstance(payload, cls):
            return payload
        return cls(require_string({"value": payload}, "value", max_length=MAX_ID_LENGTH))

    @classmethod
    def model_validate_json(cls, payload: str) -> Self:
        try:
            decoded = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ProtocolValidationError(f"{cls.model_name} JSON is invalid") from exc
        return cls.model_validate(decoded)

    def model_dump(self, mode: str | None = None) -> str:
        return self.value

    def __str__(self) -> str:
        return self.value


class DocumentSessionId(_PrefixedSessionId):
    """Opaque document identity scoped to one bridge identity session."""

    prefix = "doc_"
    model_name = "DocumentSessionId"


class ObjectSessionId(_PrefixedSessionId):
    """Opaque object identity scoped to one bridge identity session."""

    prefix = "obj_"
    model_name = "ObjectSessionId"


class InspectionSnapshotId(_PrefixedSessionId):
    """Opaque immutable snapshot identity scoped to one bridge identity session."""

    prefix = "snap_"
    model_name = "InspectionSnapshotId"


@dataclass(frozen=True, order=True)
class IdentitySessionId:
    """Opaque bridge identity-session ID.

    This ID names the in-memory identity namespace. It is not globally
    persistent and changes on bridge restart.
    """

    value: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "value",
            _clean_prefixed_id(
                self.value,
                "ids_",
                "IdentitySessionId",
                max_length=MAX_IDENTITY_SESSION_ID_LENGTH,
            ),
        )

    @classmethod
    def model_validate(cls, payload: Any) -> Self:
        if isinstance(payload, cls):
            return payload
        return cls(
            require_string(
                {"value": payload},
                "value",
                max_length=MAX_IDENTITY_SESSION_ID_LENGTH,
            )
        )

    @classmethod
    def model_validate_json(cls, payload: str) -> Self:
        try:
            decoded = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ProtocolValidationError("IdentitySessionId JSON is invalid") from exc
        return cls.model_validate(decoded)

    def model_dump(self, mode: str | None = None) -> str:
        return self.value

    def __str__(self) -> str:
        return self.value


def _clean_prefixed_id(
    value: str,
    prefix: str,
    model_name: str,
    *,
    max_length: int = MAX_ID_LENGTH,
) -> str:
    if not isinstance(value, str):
        raise ProtocolValidationError(f"{model_name} must be a string")
    if value != value.strip() or any(character.isspace() for character in value):
        raise ProtocolValidationError(f"{model_name} must not contain whitespace")
    if not value.startswith(prefix):
        raise ProtocolValidationError(f"{model_name} must start with {prefix}")
    if len(value) > max_length:
        raise ProtocolValidationError(f"{model_name} is too long")
    if _MEMORY_ADDRESS_PATTERN.search(value):
        raise ProtocolValidationError(f"{model_name} must not contain a memory address")

    token = value[len(prefix) :]
    if len(token) != OPAQUE_ID_TOKEN_LENGTH:
        raise ProtocolValidationError(
            f"{model_name} token must be exactly {OPAQUE_ID_TOKEN_LENGTH} characters"
        )
    if not _TOKEN_PATTERN.fullmatch(token):
        raise ProtocolValidationError(
            f"{model_name} token must be fixed-length base64url-safe ASCII"
        )
    return value
