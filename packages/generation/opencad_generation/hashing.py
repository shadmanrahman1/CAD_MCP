"""Canonical hashing helpers for generation provenance."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from opencad_designspec.spec import DesignSpec


def canonical_json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )


def sha256_canonical(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def design_spec_sha256(spec: DesignSpec) -> str:
    """Stable DesignSpec fingerprint; identical across repair attempts."""
    return sha256_canonical(spec.model_dump())


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
