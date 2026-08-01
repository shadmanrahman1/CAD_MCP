"""Bounded Windows FreeCAD and OpenCADBridge discovery."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import struct
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import Field

from opencad_mcp.setup.installer import (
    AddonCopyClassification,
    classify_addon_copy,
)
from opencad_mcp.setup.models import StrictModel, clean_text

MAX_FREECAD_CANDIDATES = 32
MAX_ADDON_ENTRIES = 64
MAX_PROBE_OUTPUT_BYTES = 8192
MAX_CONFIG_BYTES = 16_384
MAX_FREECAD_EXECUTABLE_BYTES = 16 * 1024 * 1024
FREECAD_EXECUTABLE_NAMES = frozenset({"freecadcmd.exe", "freecadcmd"})


class CandidateSource(str, Enum):
    EXPLICIT = "explicit"
    CONFIG = "config"
    ENVIRONMENT = "environment"
    REGISTRY = "registry"
    STANDARD = "standard"
    PATH = "path"


class Compatibility(str, Enum):
    VALIDATED = "validated"
    SUPPORTED_UNVALIDATED = "supported_unvalidated"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class FreeCADCandidate:
    path: Path
    source: CandidateSource
    confidence: str


@dataclass(frozen=True)
class FreeCADDiscovery:
    candidates: tuple[FreeCADCandidate, ...]
    selected: FreeCADCandidate | None
    truncated: bool


class FreeCADProbe(StrictModel):
    freecad_version: str = Field(min_length=1, max_length=64)
    build_id: str = Field(min_length=1, max_length=128)
    python_version: str = Field(min_length=1, max_length=64)
    pyside_version: str = Field(min_length=1, max_length=64)
    qt_version: str = Field(min_length=1, max_length=64)
    occt_version: str = Field(min_length=1, max_length=64)


@dataclass(frozen=True)
class AddonCopy:
    path: Path
    relative_display: str
    classification: AddonCopyClassification
    reparse_point: bool


@dataclass(frozen=True)
class AddonDiscovery:
    copies: tuple[AddonCopy, ...]
    truncated: bool


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        details = os.lstat(path)
    except OSError:
        return False
    attributes = getattr(details, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(details.st_mode) or bool(attributes & reparse_flag)


def _candidate_executable(value: Path) -> Path | None:
    text = clean_text(value, max_length=1024).strip('"')
    path = Path(text)
    if _is_reparse_or_symlink(path):
        return None
    if path.is_dir():
        for relative in (Path("bin/FreeCADCmd.exe"), Path("FreeCADCmd.exe")):
            candidate = path / relative
            if candidate.is_file():
                return candidate.absolute()
        return None
    if path.name.casefold() == "freecad.exe":
        path = path.with_name("FreeCADCmd.exe")
    if path.name.casefold() not in FREECAD_EXECUTABLE_NAMES:
        return None
    try:
        if not path.is_file() or _is_reparse_or_symlink(path):
            return None
    except OSError:
        return None
    return path.absolute()


def validate_freecad_executable_identity(path: Path) -> None:
    """Reject non-x64 PE files lacking a bounded static FreeCAD product marker."""

    try:
        details = path.lstat()
        if (
            _is_reparse_or_symlink(path)
            or not stat.S_ISREG(details.st_mode)
            or not 512 <= details.st_size <= MAX_FREECAD_EXECUTABLE_BYTES
        ):
            raise ValueError("FreeCAD executable identity is invalid")
        data = path.read_bytes()
    except OSError as exc:
        raise ValueError("FreeCAD executable identity is unreadable") from exc
    if data[:2] != b"MZ" or len(data) < 0x40:
        raise ValueError("FreeCAD executable is not a PE image")
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_offset + 6 > len(data) or data[pe_offset : pe_offset + 4] != b"PE\x00\x00":
        raise ValueError("FreeCAD executable PE header is invalid")
    machine = struct.unpack_from("<H", data, pe_offset + 4)[0]
    if machine != 0x8664:
        raise ValueError("FreeCAD executable is not x86_64")
    if b"FreeCAD" not in data and "FreeCAD".encode("utf-16-le") not in data:
        raise ValueError("FreeCAD executable product marker is absent")


def _default_standard_values(environment: dict[str, str]) -> tuple[Path, ...]:
    values: list[Path] = []
    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        raw = environment.get(variable)
        if not raw:
            continue
        root = Path(raw)
        try:
            entries = sorted(root.iterdir(), key=lambda item: item.name.casefold())[:64]
        except OSError:
            continue
        for entry in entries:
            if entry.name.casefold().startswith("freecad") and not _is_reparse_or_symlink(entry):
                values.append(entry)
    return tuple(values)


def registry_freecad_values() -> tuple[Path, ...]:
    """Read only bounded uninstall metadata; return no values off Windows."""

    if sys.platform != "win32":
        return ()
    try:
        import winreg
    except ImportError:
        return ()
    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    found: list[Path] = []
    for hive, key_name in roots:
        try:
            with winreg.OpenKey(hive, key_name) as root:
                subkey_count = min(winreg.QueryInfoKey(root)[0], 512)
                for index in range(subkey_count):
                    try:
                        with winreg.OpenKey(root, winreg.EnumKey(root, index)) as entry:
                            display_name = str(winreg.QueryValueEx(entry, "DisplayName")[0])
                            if "freecad" not in display_name.casefold():
                                continue
                            for value_name in ("InstallLocation", "DisplayIcon"):
                                try:
                                    raw = (
                                        str(winreg.QueryValueEx(entry, value_name)[0])
                                        .strip()
                                        .strip('"')
                                    )
                                except OSError:
                                    continue
                                raw = raw.split(",", 1)[0]
                                if raw:
                                    found.append(Path(raw))
                    except OSError:
                        continue
        except OSError:
            continue
    return tuple(found[:MAX_FREECAD_CANDIDATES])


def configured_freecad_values(environment: dict[str, str]) -> tuple[Path, ...]:
    """Read one strict stored CADForge FreeCAD candidate without executing code."""

    appdata = environment.get("APPDATA")
    if not appdata:
        return ()
    config_path = Path(appdata) / "CADForge" / "config.json"
    try:
        if (
            _is_reparse_or_symlink(config_path)
            or not config_path.is_file()
            or config_path.stat().st_size > MAX_CONFIG_BYTES
        ):
            return ()
        payload = json.loads(
            config_path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
        )
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError):
        return ()
    if not isinstance(payload, dict) or set(payload) != {"freecad_cmd"}:
        return ()
    value = payload.get("freecad_cmd")
    if not isinstance(value, str) or not value or len(value) > 1024:
        return ()
    return (Path(value),)


def discover_freecad(
    *,
    explicit_path: Path | None,
    environment: dict[str, str] | None = None,
    config_values: tuple[Path, ...] | None = None,
    registry_values: tuple[Path, ...] | None = None,
    standard_roots: tuple[Path, ...] | None = None,
    path_values: tuple[Path, ...] | None = None,
) -> FreeCADDiscovery:
    environment = dict(os.environ if environment is None else environment)
    inputs: list[tuple[CandidateSource, Path]] = []
    if explicit_path is not None:
        inputs.append((CandidateSource.EXPLICIT, explicit_path))
    for variable in ("CADFORGE_FREECAD_CMD", "OPENCAD_FREECAD_CMD"):
        if environment.get(variable):
            inputs.append((CandidateSource.ENVIRONMENT, Path(environment[variable])))
    for value in configured_freecad_values(environment) if config_values is None else config_values:
        inputs.append((CandidateSource.CONFIG, value))
    for value in registry_freecad_values() if registry_values is None else registry_values:
        inputs.append((CandidateSource.REGISTRY, value))
    standards = _default_standard_values(environment) if standard_roots is None else standard_roots
    inputs.extend((CandidateSource.STANDARD, value) for value in standards)
    if path_values is None:
        path_values = tuple(
            Path(value)
            for name in ("FreeCADCmd.exe", "FreeCADCmd", "freecadcmd.exe", "freecadcmd")
            if (value := shutil.which(name, path=environment.get("PATH")))
        )
    inputs.extend((CandidateSource.PATH, value) for value in path_values)

    priorities = {
        CandidateSource.EXPLICIT: 0,
        CandidateSource.ENVIRONMENT: 1,
        CandidateSource.CONFIG: 2,
        CandidateSource.REGISTRY: 3,
        CandidateSource.STANDARD: 4,
        CandidateSource.PATH: 5,
    }
    confidence = {
        CandidateSource.EXPLICIT: "high",
        CandidateSource.CONFIG: "high",
        CandidateSource.ENVIRONMENT: "high",
        CandidateSource.REGISTRY: "medium",
        CandidateSource.STANDARD: "medium",
        CandidateSource.PATH: "low",
    }
    valid: dict[str, FreeCADCandidate] = {}
    for source, raw in inputs[: MAX_FREECAD_CANDIDATES * 4]:
        executable = _candidate_executable(raw)
        if executable is None:
            continue
        key = str(executable).casefold()
        candidate = FreeCADCandidate(executable, source, confidence[source])
        previous = valid.get(key)
        if previous is None or priorities[source] < priorities[previous.source]:
            valid[key] = candidate
    ordered_all = sorted(
        valid.values(),
        key=lambda item: (priorities[item.source], str(item.path).casefold()),
    )
    truncated = len(ordered_all) > MAX_FREECAD_CANDIDATES
    ordered = tuple(ordered_all[:MAX_FREECAD_CANDIDATES])
    return FreeCADDiscovery(
        candidates=ordered,
        selected=ordered[0] if ordered else None,
        truncated=truncated,
    )


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON object contains duplicate fields")
        result[key] = value
    return result


def parse_freecad_probe(stdout: str) -> FreeCADProbe:
    encoded = stdout.encode("utf-8", errors="replace")
    if len(encoded) > MAX_PROBE_OUTPUT_BYTES:
        raise ValueError("FreeCAD probe output exceeds the supported bound")
    marker = "CADFORGE_PROBE="
    matching = [line[len(marker) :] for line in stdout.splitlines() if line.startswith(marker)]
    if len(matching) != 1:
        raise ValueError("FreeCAD probe did not return exactly one metadata object")
    payload = json.loads(matching[0], object_pairs_hook=_reject_duplicate_keys)
    return FreeCADProbe.model_validate(payload)


def classify_freecad_compatibility(version: str) -> Compatibility:
    if version == "1.1.1":
        return Compatibility.VALIDATED
    if re.fullmatch(r"1\.1\.\d+", version):
        return Compatibility.SUPPORTED_UNVALIDATED
    if re.fullmatch(r"\d+\.\d+\.\d+", version):
        return Compatibility.UNSUPPORTED
    return Compatibility.UNKNOWN


def discover_addons(
    load_roots: tuple[Path, ...],
    *,
    backup_roots: tuple[Path, ...] = (),
    max_entries: int = MAX_ADDON_ENTRIES,
) -> AddonDiscovery:
    copies: list[AddonCopy] = []
    visited = 0
    truncated = False
    for root in load_roots[:8]:
        try:
            entries = sorted(root.iterdir(), key=lambda item: item.name.casefold())
        except OSError:
            continue
        for entry in entries:
            if visited >= max_entries:
                truncated = True
                break
            visited += 1
            classification = classify_addon_copy(entry.name, inside_load_path=True)
            reparse = _is_reparse_or_symlink(entry)
            if classification is not AddonCopyClassification.UNRELATED:
                copies.append(
                    AddonCopy(
                        path=entry,
                        relative_display=entry.name,
                        classification=(
                            AddonCopyClassification.UNSAFE_ALIAS if reparse else classification
                        ),
                        reparse_point=reparse,
                    )
                )
            if (
                classification is AddonCopyClassification.ACTIVE_CANDIDATE
                and not reparse
                and entry.is_dir()
            ):
                try:
                    nested_entries = sorted(entry.iterdir(), key=lambda item: item.name.casefold())
                except OSError:
                    nested_entries = []
                for nested in nested_entries:
                    if visited >= max_entries:
                        truncated = True
                        break
                    visited += 1
                    nested_classification = classify_addon_copy(nested.name, inside_load_path=True)
                    if nested_classification is AddonCopyClassification.UNRELATED:
                        continue
                    nested_reparse = _is_reparse_or_symlink(nested)
                    copies.append(
                        AddonCopy(
                            path=nested,
                            relative_display=f"{entry.name}/{nested.name}",
                            classification=(
                                AddonCopyClassification.UNSAFE_ALIAS
                                if nested_reparse
                                else AddonCopyClassification.NESTED_DUPLICATE
                            ),
                            reparse_point=nested_reparse,
                        )
                    )
        if truncated:
            break
    if not truncated:
        for root in backup_roots[:4]:
            try:
                entries = sorted(root.iterdir(), key=lambda item: item.name.casefold())
            except OSError:
                continue
            for entry in entries:
                if visited >= max_entries:
                    truncated = True
                    break
                visited += 1
                classification = classify_addon_copy(entry.name, inside_load_path=False)
                if classification is AddonCopyClassification.UNRELATED:
                    continue
                reparse = _is_reparse_or_symlink(entry)
                copies.append(
                    AddonCopy(
                        path=entry,
                        relative_display=entry.name,
                        classification=(
                            AddonCopyClassification.UNSAFE_ALIAS if reparse else classification
                        ),
                        reparse_point=reparse,
                    )
                )
            if truncated:
                break
    return AddonDiscovery(copies=tuple(copies), truncated=truncated)
