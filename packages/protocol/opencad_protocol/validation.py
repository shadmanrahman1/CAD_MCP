"""Small stdlib validation helpers for the shared bridge protocol."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any


class ProtocolValidationError(ValueError):
    """Raised when protocol payloads fail strict validation."""


PLACEHOLDER_STRINGS = {"unknown", "none", "null", "n/a", "na", "-"}
VERSION_PATTERN = re.compile(r"^\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9_.]+)?$")
CAPABILITY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*$")


def ensure_mapping(payload: Any, model_name: str) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise ProtocolValidationError(f"{model_name} must be an object")
    return payload


def reject_unknown_fields(payload: Mapping[str, Any], allowed: set[str], model_name: str) -> None:
    unknown = set(payload) - allowed
    if unknown:
        raise ProtocolValidationError(
            f"{model_name} contains unknown fields: {', '.join(sorted(unknown))}"
        )


def require_string(
    payload: Mapping[str, Any],
    key: str,
    *,
    min_length: int = 1,
    max_length: int | None = None,
) -> str:
    value = payload.get(key)
    if not isinstance(value, str):
        raise ProtocolValidationError(f"{key} must be a string")
    if len(value.strip()) < min_length:
        raise ProtocolValidationError(f"{key} is too short")
    if max_length is not None and len(value) > max_length:
        raise ProtocolValidationError(f"{key} is too long")
    return value


def require_bool(payload: Mapping[str, Any], key: str) -> bool:
    value = payload.get(key)
    if not isinstance(value, bool):
        raise ProtocolValidationError(f"{key} must be a boolean")
    return value


def require_dict(payload: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = payload.get(key)
    if not isinstance(value, dict):
        raise ProtocolValidationError(f"{key} must be an object")
    return value


def optional_dict(payload: Mapping[str, Any], key: str) -> dict[str, Any] | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ProtocolValidationError(f"{key} must be an object or null")
    return value


def require_nonnegative_int(payload: Mapping[str, Any], key: str) -> int:
    value = payload.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProtocolValidationError(f"{key} must be a non-negative integer")
    return value


def require_string_tuple(payload: Mapping[str, Any], key: str) -> tuple[str, ...]:
    value = payload.get(key)
    if not isinstance(value, list | tuple):
        raise ProtocolValidationError(f"{key} must be a list of strings")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ProtocolValidationError(f"{key} must contain only nonblank strings")
        result.append(item)
    return tuple(result)


def clean_required_string(value: str, key: str) -> str:
    if not isinstance(value, str):
        raise ProtocolValidationError(f"{key} must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ProtocolValidationError(f"{key} must be a nonblank string")
    if cleaned.lower() in PLACEHOLDER_STRINGS:
        raise ProtocolValidationError(f"{key} must not be a placeholder value")
    return cleaned


def clean_version_string(value: str, key: str) -> str:
    cleaned = clean_required_string(value, key)
    if not VERSION_PATTERN.fullmatch(cleaned):
        raise ProtocolValidationError(f"{key} must be a valid version string")
    return cleaned


def clean_capabilities(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list | tuple):
        raise ProtocolValidationError("capabilities must be a list of strings")
    result: list[str] = []
    for item in value:
        cleaned = clean_required_string(item, "capability")
        if not CAPABILITY_PATTERN.fullmatch(cleaned):
            raise ProtocolValidationError("capability must be a valid capability name")
        result.append(cleaned)
    if not result:
        raise ProtocolValidationError("capabilities must not be empty")
    return tuple(result)
