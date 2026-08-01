"""Internal, non-destructive installer foundations reserved for milestone 009A."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import UTC, datetime
from enum import Enum
from pathlib import Path, PurePosixPath

from pydantic import Field

from opencad_mcp.setup.models import StrictModel

MAX_INSTALL_FILES = 4096
SHA256_PATTERN = r"^[0-9a-f]{64}$"
WINDOWS_RESERVED_STEMS = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{index}" for index in range(1, 10)}
    | {f"lpt{index}" for index in range(1, 10)}
)
WINDOWS_FORBIDDEN_CHARACTERS = frozenset('<>"|?*')


class ComponentId(str, Enum):
    MCP_WHEEL = "mcp_wheel"
    MCP_SDIST = "mcp_sdist"
    FREECAD_ADDON = "freecad_addon"
    CLIENT_CONFIGURATION = "client_configuration"
    DOCUMENTATION = "documentation"
    LICENSE = "license"


class DestinationCategory(str, Enum):
    PYTHON_ENVIRONMENT = "python_environment"
    FREECAD_MOD = "freecad_mod"
    CLIENT_CONFIG = "client_config"
    DOCUMENTATION = "documentation"
    NONE = "none"


class InstallAction(str, Enum):
    COPY = "copy"
    UNCHANGED = "unchanged"
    BACKUP_THEN_COPY = "backup_then_copy"
    CONFLICT = "conflict"


class AddonCopyClassification(str, Enum):
    ACTIVE_CANDIDATE = "active_candidate"
    DUPLICATE_ACTIVE = "duplicate_active"
    BACKUP_IN_LOAD_PATH = "backup_in_load_path"
    HARMLESS_BACKUP = "harmless_backup"
    LEGACY_CANDIDATE = "legacy_candidate"
    NESTED_DUPLICATE = "nested_duplicate"
    UNSAFE_ALIAS = "unsafe_alias"
    UNRELATED = "unrelated"


class InstallationFile(StrictModel):
    component: ComponentId
    source_relative_path: str = Field(min_length=1, max_length=512)
    destination_relative_path: str = Field(min_length=1, max_length=512)
    destination_category: DestinationCategory
    size_bytes: int = Field(ge=0, le=1_000_000_000)
    sha256: str = Field(pattern=SHA256_PATTERN)


class ComponentVersion(StrictModel):
    component: ComponentId
    version: str = Field(min_length=1, max_length=64)


class InstallationLayout(StrictModel):
    schema_version: str = "cadforge.install-layout/0.1"
    destinations: tuple[DestinationCategory, ...]


class InstallationManifest(StrictModel):
    schema_version: str = "cadforge.install-manifest/0.1"
    product_version: str = Field(min_length=1, max_length=64)
    source_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    component_versions: tuple[ComponentVersion, ...]
    files: tuple[InstallationFile, ...] = Field(max_length=MAX_INSTALL_FILES)


class InstallationPlanItem(StrictModel):
    file: InstallationFile
    action: InstallAction
    destination_exists: bool
    backup_required: bool
    reason: str = Field(min_length=1, max_length=256)


class InstallationPlan(StrictModel):
    schema_version: str = "cadforge.install-plan/0.1"
    items: tuple[InstallationPlanItem, ...] = Field(max_length=MAX_INSTALL_FILES)
    write_performed: bool = False


class AtomicCopyStep(StrictModel):
    destination_relative_path: str = Field(min_length=1, max_length=512)
    temporary_relative_path: str = Field(min_length=1, max_length=512)
    backup_relative_path: str | None = Field(default=None, max_length=512)
    expected_sha256: str = Field(pattern=SHA256_PATTERN)
    action: InstallAction


class AtomicCopyPlan(StrictModel):
    schema_version: str = "cadforge.atomic-copy-plan/0.1"
    steps: tuple[AtomicCopyStep, ...] = Field(max_length=MAX_INSTALL_FILES)
    write_performed: bool = False


class RollbackEntry(StrictModel):
    destination_relative_path: str = Field(min_length=1, max_length=512)
    prior_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    backup_relative_path: str | None = Field(default=None, max_length=512)
    created_by_install: bool


class RollbackMetadata(StrictModel):
    schema_version: str = "cadforge.rollback/0.1"
    plan_digest: str = Field(pattern=SHA256_PATTERN)
    entries: tuple[RollbackEntry, ...] = Field(max_length=MAX_INSTALL_FILES)


def validate_relative_path(value: str) -> str:
    """Validate one portable, archive-safe, destination-relative path."""

    if not isinstance(value, str) or not value:
        raise ValueError("relative path must be a nonblank text value")
    normalized = value.replace("\\", "/")
    if normalized.startswith(("/", "//")) or re.match(r"^[A-Za-z]:", normalized):
        raise ValueError("absolute and drive-qualified paths are forbidden")
    raw_parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in raw_parts):
        raise ValueError("relative path contains an unsafe segment")
    if any(":" in part for part in raw_parts):
        raise ValueError("relative path contains a drive or stream separator")
    for part in raw_parts:
        if len(part) > 255:
            raise ValueError("relative path segment exceeds the supported bound")
        if any(ord(character) < 32 or ord(character) == 127 for character in part):
            raise ValueError("relative path contains a control character")
        if any(character in WINDOWS_FORBIDDEN_CHARACTERS for character in part):
            raise ValueError("relative path contains a Windows-forbidden character")
        if part.rstrip(" .") != part:
            raise ValueError("relative path contains a Windows trailing-dot or space alias")
        if part.split(".", 1)[0].casefold() in WINDOWS_RESERVED_STEMS:
            raise ValueError("relative path contains a Windows reserved device name")
    portable = PurePosixPath(normalized).as_posix()
    if len(portable) > 512:
        raise ValueError("relative path exceeds the supported bound")
    return portable


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        details = os.lstat(path)
    except OSError:
        return False
    attributes = getattr(details, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return stat.S_ISLNK(details.st_mode) or bool(attributes & reparse_flag)


def safe_destination(root: Path, relative_path: str) -> Path:
    """Resolve lexically beneath a trusted root without following reparse ancestors."""

    portable = validate_relative_path(relative_path)
    root_absolute = root.absolute()
    candidate = root_absolute.joinpath(*portable.split("/"))
    current = root_absolute
    if current.exists() and _is_reparse_or_symlink(current):
        raise ValueError("destination root is a symbolic link or reparse point")
    for part in portable.split("/")[:-1]:
        current = current / part
        if current.exists() and _is_reparse_or_symlink(current):
            raise ValueError("destination ancestor is a symbolic link or reparse point")
    try:
        candidate.relative_to(root_absolute)
    except ValueError as exc:
        raise ValueError("destination escapes its trusted root") from exc
    return candidate


def file_sha256(path: Path, *, max_bytes: int = 1_000_000_000) -> str:
    """Hash a regular non-link file with an explicit byte bound."""

    details = path.lstat()
    if not stat.S_ISREG(details.st_mode) or _is_reparse_or_symlink(path):
        raise ValueError("hash source must be a regular non-link file")
    if details.st_size > max_bytes:
        raise ValueError("hash source exceeds the supported byte bound")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def deterministic_backup_name(
    destination: Path,
    *,
    when: datetime | None = None,
    max_collisions: int = 100,
) -> Path:
    timestamp = (when or datetime.now(UTC)).astimezone(UTC).strftime("%Y%m%d-%H%M%SZ")
    base = destination.with_name(f"{destination.name}.backup-{timestamp}")
    if not base.exists():
        return base
    for index in range(1, max_collisions + 1):
        candidate = destination.with_name(f"{destination.name}.backup-{timestamp}-{index:02d}")
        if not candidate.exists():
            return candidate
    raise ValueError("backup naming collision bound exceeded")


def build_dry_run_plan(
    files: tuple[InstallationFile, ...],
    *,
    source_root: Path,
    destination_root: Path,
) -> InstallationPlan:
    """Classify a proposed installation without creating, replacing, or deleting files."""

    if len(files) > MAX_INSTALL_FILES:
        raise ValueError("installation file count exceeds the supported bound")
    normalized_destinations: set[str] = set()
    items: list[InstallationPlanItem] = []
    for item in files:
        source = safe_destination(source_root, item.source_relative_path)
        destination = safe_destination(destination_root, item.destination_relative_path)
        collision_key = validate_relative_path(item.destination_relative_path).casefold()
        if collision_key in normalized_destinations:
            raise ValueError("installation plan contains a Windows case collision")
        normalized_destinations.add(collision_key)
        if file_sha256(source) != item.sha256 or source.stat().st_size != item.size_bytes:
            raise ValueError("installation source does not match declared metadata")
        if not destination.exists():
            action = InstallAction.COPY
            reason = "destination is absent"
        elif _is_reparse_or_symlink(destination) or not destination.is_file():
            action = InstallAction.CONFLICT
            reason = "destination is not a regular non-link file"
        elif file_sha256(destination) == item.sha256:
            action = InstallAction.UNCHANGED
            reason = "destination hash already matches"
        else:
            action = InstallAction.BACKUP_THEN_COPY
            reason = "destination differs and requires backup before replacement"
        items.append(
            InstallationPlanItem(
                file=item,
                action=action,
                destination_exists=destination.exists(),
                backup_required=action is InstallAction.BACKUP_THEN_COPY,
                reason=reason,
            )
        )
    return InstallationPlan(items=tuple(items))


def installation_plan_digest(plan: InstallationPlan) -> str:
    payload = json.dumps(
        plan.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def build_atomic_copy_plan(
    plan: InstallationPlan,
    *,
    destination_root: Path,
    when: datetime,
) -> AtomicCopyPlan:
    """Describe backup-and-replace steps without making any filesystem change."""

    steps: list[AtomicCopyStep] = []
    for item in plan.items:
        if item.action in {InstallAction.UNCHANGED, InstallAction.CONFLICT}:
            continue
        destination_relative = validate_relative_path(item.file.destination_relative_path)
        destination = safe_destination(destination_root, destination_relative)
        temporary = destination.with_name(f".{destination.name}.cadforge-new")
        temporary_relative = validate_relative_path(
            temporary.relative_to(destination_root.absolute()).as_posix()
        )
        backup_relative: str | None = None
        if item.action is InstallAction.BACKUP_THEN_COPY:
            backup = deterministic_backup_name(destination, when=when)
            backup_relative = validate_relative_path(
                backup.relative_to(destination_root.absolute()).as_posix()
            )
        steps.append(
            AtomicCopyStep(
                destination_relative_path=destination_relative,
                temporary_relative_path=temporary_relative,
                backup_relative_path=backup_relative,
                expected_sha256=item.file.sha256,
                action=item.action,
            )
        )
    return AtomicCopyPlan(steps=tuple(steps))


def build_rollback_metadata(
    plan: InstallationPlan,
    atomic_plan: AtomicCopyPlan,
) -> RollbackMetadata:
    steps = {step.destination_relative_path: step for step in atomic_plan.steps}
    entries: list[RollbackEntry] = []
    for item in plan.items:
        step = steps.get(item.file.destination_relative_path)
        if step is None:
            continue
        entries.append(
            RollbackEntry(
                destination_relative_path=item.file.destination_relative_path,
                prior_sha256=None,
                backup_relative_path=step.backup_relative_path,
                created_by_install=item.action is InstallAction.COPY,
            )
        )
    return RollbackMetadata(
        plan_digest=installation_plan_digest(plan),
        entries=tuple(entries),
    )


def classify_addon_copy(
    name: str,
    *,
    inside_load_path: bool,
) -> AddonCopyClassification:
    folded = name.casefold()
    compact = "".join(character for character in folded if character.isalnum())
    backup = bool(re.search(r"(?:\.bak|\.old|\.backup|backup[-_.]?\d*)", folded))
    if folded == "opencadbridge":
        if name == "OpenCADBridge":
            return AddonCopyClassification.ACTIVE_CANDIDATE
        return AddonCopyClassification.DUPLICATE_ACTIVE
    if backup and "opencadbridge" in compact:
        return (
            AddonCopyClassification.BACKUP_IN_LOAD_PATH
            if inside_load_path
            else AddonCopyClassification.HARMLESS_BACKUP
        )
    if folded in {"opencad", "opencadworkbench", "cadforge"}:
        return AddonCopyClassification.LEGACY_CANDIDATE
    return AddonCopyClassification.UNRELATED
