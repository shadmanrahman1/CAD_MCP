"""Workspace layout and artifact-path confinement tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from opencad_generation.errors import GenerationError, GenerationErrorCode
from opencad_generation.paths import prepare_workspace, resolve_artifact_path


def test_prepare_workspace_creates_canonical_layout(tmp_path: Path) -> None:
    root = prepare_workspace(tmp_path / "ws")
    for name in ("design", "source", "artifacts", "previews", "manifests", "temp"):
        assert (root / name).is_dir()


@pytest.mark.parametrize(
    "relative",
    [
        "../escape.step",
        "a/../../escape.step",
        "",
        "   ",
        "C:/absolute.step" if __import__("os").name == "nt" else "/absolute.step",
        "sub/../ok.step".replace("sub/../", ""),
    ],
)
def test_invalid_relative_names_are_rejected(tmp_path: Path, relative: str) -> None:
    root = prepare_workspace(tmp_path / "ws")
    if relative == "ok.step":
        resolved = resolve_artifact_path(root, relative)
        assert resolved.parent == root
        return
    with pytest.raises(GenerationError, match="") as excinfo:
        resolve_artifact_path(root, relative)
    assert excinfo.value.code in {
        GenerationErrorCode.WORKSPACE_ESCAPE,
    }


def test_drive_absolute_and_parent_forms_rejected(tmp_path: Path) -> None:
    root = prepare_workspace(tmp_path / "ws")
    for bad in ("..\\x.step", "a/..", "./../x.step"):
        with pytest.raises(GenerationError):
            resolve_artifact_path(root, bad)


def test_symlink_escape_is_rejected(tmp_path: Path) -> None:
    root = prepare_workspace(tmp_path / "ws")
    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "artifacts" / "link"
    created = False
    try:
        link.symlink_to(outside, target_is_directory=True)
        created = True
    except OSError:
        try:
            import _winapi

            _winapi.CreateJunction(str(outside), str(link))
            created = True
        except (OSError, ImportError):
            pytest.skip("symlink/junction creation not permitted on this host")
    assert created
    with pytest.raises(GenerationError, match="link outside the workspace"):
        resolve_artifact_path(root, "artifacts/link/escaped.step")


def test_valid_nested_name_resolves_inside_root(tmp_path: Path) -> None:
    root = prepare_workspace(tmp_path / "ws")
    resolved = resolve_artifact_path(root, "artifacts/run-1/table.step")
    assert str(resolved).startswith(str(root))
