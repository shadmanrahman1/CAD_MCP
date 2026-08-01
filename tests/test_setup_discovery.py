from __future__ import annotations

import json
from pathlib import Path

import pytest
from opencad_mcp.setup.discovery import (
    CandidateSource,
    FreeCADCandidate,
    classify_freecad_compatibility,
    discover_addons,
    discover_freecad,
    parse_freecad_probe,
    validate_freecad_executable_identity,
)


def fake_freecad(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ fake fixture")
    return path


def test_explicit_candidate_wins_deterministically(tmp_path: Path) -> None:
    explicit = fake_freecad(tmp_path / "explicit" / "FreeCADCmd.exe")
    path_candidate = fake_freecad(tmp_path / "path" / "FreeCADCmd.exe")

    result = discover_freecad(
        explicit_path=explicit,
        environment={},
        registry_values=(),
        standard_roots=(),
        path_values=(path_candidate,),
    )

    assert result.selected is not None
    assert result.selected.path == explicit
    assert result.selected.source is CandidateSource.EXPLICIT


def test_environment_candidate_precedes_stored_configuration(tmp_path: Path) -> None:
    environment_candidate = fake_freecad(tmp_path / "environment" / "FreeCADCmd.exe")
    configured_candidate = fake_freecad(tmp_path / "configured" / "FreeCADCmd.exe")
    result = discover_freecad(
        explicit_path=None,
        environment={"CADFORGE_FREECAD_CMD": str(environment_candidate)},
        config_values=(configured_candidate,),
        registry_values=(),
        standard_roots=(),
        path_values=(),
    )
    assert result.selected is not None
    assert result.selected.path == environment_candidate
    assert result.selected.source is CandidateSource.ENVIRONMENT


def test_strict_stored_configuration_is_bounded_and_read_only(tmp_path: Path) -> None:
    configured_candidate = fake_freecad(tmp_path / "configured" / "FreeCADCmd.exe")
    config = tmp_path / "CADForge" / "config.json"
    config.parent.mkdir()
    config.write_text(
        '{"freecad_cmd":' + json.dumps(str(configured_candidate)) + "}",
        encoding="utf-8",
    )
    result = discover_freecad(
        explicit_path=None,
        environment={"APPDATA": str(tmp_path)},
        registry_values=(),
        standard_roots=(),
        path_values=(),
    )
    assert result.selected is not None
    assert result.selected.path == configured_candidate
    assert result.selected.source is CandidateSource.CONFIG

    config.write_text('{"freecad_cmd":"first","freecad_cmd":"second"}', encoding="utf-8")
    rejected = discover_freecad(
        explicit_path=None,
        environment={"APPDATA": str(tmp_path)},
        registry_values=(),
        standard_roots=(),
        path_values=(),
    )
    assert rejected.selected is None


def test_discovery_deduplicates_case_insensitively_and_bounds_candidates(tmp_path: Path) -> None:
    candidates = tuple(
        fake_freecad(tmp_path / str(index) / "FreeCADCmd.exe") for index in range(40)
    )
    result = discover_freecad(
        explicit_path=None,
        environment={},
        registry_values=candidates,
        standard_roots=(),
        path_values=(),
    )
    assert len(result.candidates) == 32
    assert result.truncated is True


@pytest.mark.parametrize("name", ["python.exe", "FreeCAD.exe", "fake-FreeCADCmd.exe"])
def test_discovery_rejects_false_executable_identity(tmp_path: Path, name: str) -> None:
    candidate = fake_freecad(tmp_path / name)
    result = discover_freecad(
        explicit_path=candidate,
        environment={},
        registry_values=(),
        standard_roots=(),
        path_values=(),
    )
    assert result.selected is None


def test_static_executable_identity_rejects_spoof_and_accepts_x64_freecad_marker(
    tmp_path: Path,
) -> None:
    spoof = fake_freecad(tmp_path / "spoof" / "FreeCADCmd.exe")
    with pytest.raises(ValueError):
        validate_freecad_executable_identity(spoof)

    payload = bytearray(512)
    payload[:2] = b"MZ"
    payload[0x3C:0x40] = (0x80).to_bytes(4, "little")
    payload[0x80:0x84] = b"PE\x00\x00"
    payload[0x84:0x86] = (0x8664).to_bytes(2, "little")
    payload[0x100:0x107] = b"FreeCAD"
    candidate = tmp_path / "realistic" / "FreeCADCmd.exe"
    candidate.parent.mkdir()
    candidate.write_bytes(payload)
    validate_freecad_executable_identity(candidate)


def test_discovery_handles_spaces_and_unicode(tmp_path: Path) -> None:
    candidate = fake_freecad(tmp_path / "CAD 設計 tools" / "FreeCADCmd.exe")
    result = discover_freecad(
        explicit_path=candidate,
        environment={},
        registry_values=(),
        standard_roots=(),
        path_values=(),
    )
    assert result.selected == FreeCADCandidate(
        path=candidate,
        source=CandidateSource.EXPLICIT,
        confidence="high",
    )


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.1.1", "validated"),
        ("1.1.2", "supported_unvalidated"),
        ("1.0.2", "unsupported"),
        ("1.2.0", "unsupported"),
        ("dev", "unknown"),
    ],
)
def test_compatibility_policy_does_not_overclaim(version: str, expected: str) -> None:
    assert classify_freecad_compatibility(version).value == expected


def test_probe_parser_accepts_only_prefixed_strict_bounded_json() -> None:
    stdout = (
        "FreeCAD banner\nCADFORGE_PROBE="
        '{"freecad_version":"1.1.1","build_id":"build","python_version":"3.11.14",'
        '"pyside_version":"6.8.1","qt_version":"6.8.1","occt_version":"7.8.1"}\n'
    )
    parsed = parse_freecad_probe(stdout)
    assert parsed.freecad_version == "1.1.1"
    assert parsed.occt_version == "7.8.1"


@pytest.mark.parametrize(
    "stdout",
    [
        "{}",
        "CADFORGE_PROBE={not-json}",
        'CADFORGE_PROBE={"freecad_version":"1.1.1","freecad_version":"evil"}',
        "CADFORGE_PROBE=" + "x" * 9000,
    ],
)
def test_probe_parser_rejects_malformed_duplicate_or_oversized_output(stdout: str) -> None:
    with pytest.raises(ValueError):
        parse_freecad_probe(stdout)


def test_addon_discovery_classifies_active_backup_nested_and_unrelated(tmp_path: Path) -> None:
    load_root = tmp_path / "Mod"
    active = load_root / "OpenCADBridge"
    backup = load_root / "OpenCADBridge.backup-20260801-010203Z"
    nested = active / "OpenCADBridge"
    unrelated = load_root / "OtherAddon"
    for path in (active, backup, nested, unrelated):
        path.mkdir(parents=True, exist_ok=True)

    result = discover_addons((load_root,))
    classifications = {item.relative_display: item.classification.value for item in result.copies}

    assert classifications["OpenCADBridge"] == "active_candidate"
    assert classifications["OpenCADBridge.backup-20260801-010203Z"] == "backup_in_load_path"
    assert classifications["OpenCADBridge/OpenCADBridge"] == "nested_duplicate"
    assert "OtherAddon" not in classifications


def test_addon_discovery_classifies_explicit_external_backup_as_harmless(tmp_path: Path) -> None:
    load_root = tmp_path / "Mod"
    backup_root = tmp_path / "Backups"
    (load_root / "OpenCADBridge").mkdir(parents=True)
    (backup_root / "OpenCADBridge.backup-20260801-010203Z").mkdir(parents=True)

    result = discover_addons((load_root,), backup_roots=(backup_root,))
    classifications = {item.relative_display: item.classification.value for item in result.copies}
    assert classifications["OpenCADBridge"] == "active_candidate"
    assert classifications["OpenCADBridge.backup-20260801-010203Z"] == "harmless_backup"


def test_addon_discovery_is_bounded_and_never_deletes(tmp_path: Path) -> None:
    load_root = tmp_path / "Mod"
    for index in range(80):
        (load_root / f"OpenCADBridge.backup-{index:04d}").mkdir(parents=True)
    result = discover_addons((load_root,), max_entries=32)
    assert len(result.copies) == 32
    assert result.truncated is True
    assert len(tuple(load_root.iterdir())) == 80
