"""CADForge generation artifact manifest (cadforge.generation-manifest/0.1)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MANIFEST_SCHEMA = "cadforge.generation-manifest/0.1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ArtifactRecord:
    kind: str
    relative_path: str
    size_bytes: int
    sha256: str

    def model_dump(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "relative_path": self.relative_path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
        }


def build_manifest(
    *,
    designspec_schema: str,
    design_id: str,
    recipe_id: str,
    versions: Any,
    parameters: dict[str, float],
    source_relative: str,
    source_sha256: str,
    artifacts: tuple[ArtifactRecord, ...],
    backend_valid: bool,
    validation_summary: str,
    gate_depth_note: str,
    measurements: dict[str, Any],
    timestamp_utc: str,
    verification: dict[str, Any] | None = None,
    assembly: dict[str, Any] | None = None,
) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "manifest_schema": MANIFEST_SCHEMA,
        "designspec_schema": designspec_schema,
        "design_id": design_id,
        "recipe_id": recipe_id,
        "generation_backend": {
            "name": versions.backend_name,
            "upstream_pin": versions.upstream_pin,
            "build123d_version": versions.build123d_version,
            "ocp_version": versions.ocp_version,
        },
        "units": "mm",
        "parameters": dict(sorted(parameters.items())),
        "source": {"relative_path": source_relative, "sha256": source_sha256},
        "artifacts": [artifact.model_dump() for artifact in artifacts],
        "validation": {
            "backend_valid": backend_valid,
            "summary": validation_summary,
            "gate_depth": gate_depth_note,
        },
        "measurements": measurements,
        "generated_at_utc": timestamp_utc,
    }
    if verification is not None:
        manifest["verification"] = verification
    if assembly is not None:
        manifest["assembly"] = assembly
    return manifest


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(manifest, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
