from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import opencad_mcp.setup.installer as installer_module
import pytest
from opencad_mcp.setup.installer import (
    ComponentId,
    DestinationCategory,
    InstallAction,
    InstallationFile,
    build_atomic_copy_plan,
    build_dry_run_plan,
    build_rollback_metadata,
    classify_addon_copy,
    deterministic_backup_name,
    file_sha256,
    installation_plan_digest,
    safe_destination,
    validate_relative_path,
)


@pytest.mark.parametrize(
    "value",
    [
        "../escape",
        "a/../../escape",
        "/absolute",
        "C:/drive-qualified",
        "C:\\drive-qualified",
        "\\\\server\\share",
        "a/./b",
        "a//b",
        "a\x00b",
        "a/control\x1fb",
        "a/CON.txt",
        "a/lpt9.log",
        "a/trailing.",
        "a/trailing ",
        "a/question?.txt",
        "a/pipe|name.txt",
        "",
    ],
)
def test_relative_path_validation_rejects_unsafe_values(value: str) -> None:
    with pytest.raises(ValueError):
        validate_relative_path(value)


@pytest.mark.parametrize("value", ["OpenCADBridge/Init.py", "docs/read me.md", "unicode/設計.txt"])
def test_relative_path_validation_accepts_safe_portable_values(value: str) -> None:
    assert validate_relative_path(value) == value.replace("\\", "/")


def test_safe_destination_stays_beneath_root(tmp_path: Path) -> None:
    destination = safe_destination(tmp_path, "OpenCADBridge/Init.py")
    assert destination == tmp_path / "OpenCADBridge" / "Init.py"


def test_safe_destination_rejects_existing_reparse_ancestor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    link.mkdir()
    original = installer_module._is_reparse_or_symlink
    monkeypatch.setattr(
        installer_module,
        "_is_reparse_or_symlink",
        lambda path: path == link or original(path),
    )

    with pytest.raises(ValueError, match="reparse|symbolic"):
        safe_destination(tmp_path, "link/file.txt")


def test_backup_name_is_deterministic_and_collision_safe(tmp_path: Path) -> None:
    when = datetime(2026, 8, 1, 12, 34, 56, tzinfo=UTC)
    first = deterministic_backup_name(tmp_path / "OpenCADBridge", when=when)
    assert first.name == "OpenCADBridge.backup-20260801-123456Z"
    first.mkdir()
    second = deterministic_backup_name(tmp_path / "OpenCADBridge", when=when)
    assert second.name == "OpenCADBridge.backup-20260801-123456Z-01"


def test_dry_run_plan_classifies_create_unchanged_and_backup(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    destination_root = tmp_path / "destination"
    source_root.mkdir()
    destination_root.mkdir()
    (source_root / "same.txt").write_text("same", encoding="utf-8")
    (destination_root / "same.txt").write_text("same", encoding="utf-8")
    (source_root / "replace.txt").write_text("new", encoding="utf-8")
    (destination_root / "replace.txt").write_text("old", encoding="utf-8")
    (source_root / "create.txt").write_text("create", encoding="utf-8")
    files = tuple(
        InstallationFile(
            component=ComponentId.FREECAD_ADDON,
            source_relative_path=name,
            destination_relative_path=name,
            destination_category=DestinationCategory.FREECAD_MOD,
            size_bytes=(source_root / name).stat().st_size,
            sha256=file_sha256(source_root / name),
        )
        for name in ("same.txt", "replace.txt", "create.txt")
    )

    plan = build_dry_run_plan(files, source_root=source_root, destination_root=destination_root)

    assert tuple(item.action for item in plan.items) == (
        InstallAction.UNCHANGED,
        InstallAction.BACKUP_THEN_COPY,
        InstallAction.COPY,
    )
    assert plan.write_performed is False
    assert (destination_root / "replace.txt").read_text(encoding="utf-8") == "old"

    when = datetime(2026, 8, 1, 12, 34, 56, tzinfo=UTC)
    atomic = build_atomic_copy_plan(plan, destination_root=destination_root, when=when)
    assert tuple(step.action for step in atomic.steps) == (
        InstallAction.BACKUP_THEN_COPY,
        InstallAction.COPY,
    )
    assert atomic.steps[0].temporary_relative_path == ".replace.txt.cadforge-new"
    assert atomic.steps[0].backup_relative_path == "replace.txt.backup-20260801-123456Z"
    assert atomic.write_performed is False
    rollback = build_rollback_metadata(plan, atomic)
    assert rollback.plan_digest == installation_plan_digest(plan)
    assert len(rollback.entries) == 2
    assert rollback.entries[0].created_by_install is False
    assert rollback.entries[1].created_by_install is True
    assert not (destination_root / ".replace.txt.cadforge-new").exists()


@pytest.mark.parametrize(
    ("name", "inside_load_path", "expected"),
    [
        ("OpenCADBridge", True, "active_candidate"),
        ("opencadbridge", True, "duplicate_active"),
        ("OpenCADBridge.backup-20260801-010203Z", True, "backup_in_load_path"),
        ("OpenCADBridge.old", False, "harmless_backup"),
        ("OpenCAD", True, "legacy_candidate"),
        ("OtherAddon", True, "unrelated"),
    ],
)
def test_addon_copy_classification(name: str, inside_load_path: bool, expected: str) -> None:
    assert classify_addon_copy(name, inside_load_path=inside_load_path).value == expected


def test_file_hash_reads_exact_bytes(tmp_path: Path) -> None:
    value = tmp_path / "value.bin"
    value.write_bytes(b"cadforge")
    assert file_sha256(value) == "6db0349f36e0700f44e869ace88ea980d0493d75f16b4e9074c118141daa22d5"
    assert os.path.exists(value)
