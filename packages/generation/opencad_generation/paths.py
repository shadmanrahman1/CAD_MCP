"""Generation workspace layout and artifact-path confinement."""

from __future__ import annotations

import os
from pathlib import Path

from opencad_generation.errors import GenerationError, GenerationErrorCode

WORKSPACE_DIRECTORIES: tuple[str, ...] = (
    "design",
    "source",
    "artifacts",
    "previews",
    "manifests",
    "verification",
    "attempts",
    "proposals",
    "temp",
)


def prepare_workspace(root: Path) -> Path:
    """Create the canonical generation workspace layout under an absolute root."""
    resolved = Path(os.path.abspath(root))
    resolved.mkdir(parents=True, exist_ok=True)
    for directory in WORKSPACE_DIRECTORIES:
        (resolved / directory).mkdir(exist_ok=True)
    return resolved


def resolve_artifact_path(workspace_root: Path, relative_name: str) -> Path:
    """Resolve a requested relative artifact name to a path confined to the root.

    Rejects absolute input, drive switching, parent traversal, empty segments,
    and any symlink/junction/reparse escape discovered by realpath comparison.
    The returned absolute path is what CADForge itself passes to the sidecar;
    the sidecar working directory is pinned to the workspace root separately.
    """
    if not isinstance(relative_name, str) or not relative_name.strip():
        raise GenerationError(
            GenerationErrorCode.WORKSPACE_ESCAPE, "artifact name must be a non-empty string"
        )
    candidate = Path(relative_name)
    starts_rooted = relative_name.startswith(("/", "\\"))
    if candidate.is_absolute() or bool(candidate.drive) or starts_rooted:
        raise GenerationError(
            GenerationErrorCode.WORKSPACE_ESCAPE, "absolute artifact paths are rejected"
        )
    parts = candidate.parts
    if any(part in ("..", "") for part in parts):
        raise GenerationError(
            GenerationErrorCode.WORKSPACE_ESCAPE, "artifact path traversal is rejected"
        )
    root = Path(os.path.abspath(workspace_root))
    joined = Path(os.path.abspath(root / candidate))
    try:
        joined.relative_to(root)
    except ValueError as exc:
        raise GenerationError(
            GenerationErrorCode.WORKSPACE_ESCAPE, "artifact escapes the workspace"
        ) from exc
    real_joined = Path(os.path.realpath(joined))
    real_root = Path(os.path.realpath(root))
    try:
        real_joined.relative_to(real_root)
    except ValueError as exc:
        raise GenerationError(
            GenerationErrorCode.WORKSPACE_ESCAPE,
            "artifact resolves through a link outside the workspace",
        ) from exc
    return joined
