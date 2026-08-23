"""Build the deterministic, verifiable CADForge 006G public-alpha bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import shutil
import stat
import subprocess  # nosec B404
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from opencad_mcp import __version__
from opencad_mcp.setup.bundle import AlphaBundleManifest, BundleComponent
from opencad_mcp.setup.installer import (
    ComponentId,
    DestinationCategory,
    file_sha256,
    validate_relative_path,
)

REPOSITORY = Path(__file__).resolve().parents[1]
# Release subprocesses below use only fixed no-shell build vectors.
BUNDLE_NAME = f"cadforge-alpha-{__version__}"
DEFAULT_OUTPUT_ROOT = REPOSITORY / "release"
FIXED_DOCS = {
    REPOSITORY
    / "docs"
    / "setup"
    / "006g-windows-alpha-install.md": "docs/windows-manual-install.md",
    REPOSITORY
    / "docs"
    / "contracts"
    / "006g-targeted-object-inspection-contract.md": "docs/doctor-reference.md",
    REPOSITORY / "docs" / "setup" / "006g-troubleshooting.md": "docs/troubleshooting.md",
    REPOSITORY / "docs" / "releases" / "006g-alpha-bundle.md": "docs/alpha-bundle.md",
    REPOSITORY / "docs" / "releases" / "006g-release-notes.md": "RELEASE_NOTES.md",
    REPOSITORY / "packaging" / "alpha" / "README.md": "README.md",
    REPOSITORY / "packaging" / "alpha" / "KNOWN_LIMITATIONS.md": "KNOWN_LIMITATIONS.md",
    REPOSITORY / "packaging" / "alpha" / "codex-config.toml": "config/codex-config.toml",
    REPOSITORY / "packaging" / "alpha" / "claude-mcp.json": "config/claude-mcp.json",
    REPOSITORY / "packaging" / "alpha" / "supported-versions.json": "supported-versions.json",
    REPOSITORY / "LICENSE": "LICENSE",
}
KNOWN_LIMITATIONS = (
    "Doctor is diagnostic only and has no repair mode.",
    "The alpha has no full installer, updater, or automatic uninstaller.",
    "The bridge is loopback-only and must be started manually in FreeCAD.",
    "Targeted inspection is limited to an immutable reviewed native property registry.",
    "FreeCAD 1.1.1 is validated; other 1.1.x versions are not release-validated.",
    "Claude Code validation depends on a separately installed functional launcher.",
)
SOURCE_INPUT_PATHS = tuple(
    sorted(
        {
            "pyproject.toml",
            "uv.lock",
            "README.md",
            "LICENSE",
            "apps/mcp_server/opencad_mcp",
            "apps/freecad_addon/OpenCADBridge",
            "packages/freecad_adapter/opencad_freecad_adapter",
            "packages/protocol/opencad_protocol",
            "packaging/alpha",
            "scripts/build_alpha_bundle.py",
            "scripts/build_freecad_addon.py",
            *(source.relative_to(REPOSITORY).as_posix() for source in FIXED_DOCS),
        }
    )
)


def _git(*arguments: str) -> str:
    git = shutil.which("git")
    if not git:
        raise RuntimeError("git is required to build release metadata")
    result = subprocess.run(  # nosec B603
        [git, *arguments],
        cwd=REPOSITORY,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
        shell=False,
    )
    return result.stdout.strip()


def _source_metadata(*, allow_dirty: bool) -> tuple[str, str | None, int, bool]:
    commit = _git("rev-parse", "HEAD")
    if len(commit) != 40 or any(character not in "0123456789abcdef" for character in commit):
        raise ValueError("source commit is not a full lowercase Git object ID")
    tags = tuple(line for line in _git("tag", "--points-at", "HEAD").splitlines() if line)
    status = _git("status", "--porcelain=v1", "--untracked-files=all", "--", *SOURCE_INPUT_PATHS)
    dirty = bool(status)
    if dirty and not allow_dirty:
        raise RuntimeError("release source inputs differ from HEAD; commit them before building")
    tag = sorted(tags)[0] if tags and not dirty else None
    epoch = int(_git("show", "-s", "--format=%ct", "HEAD"))
    return commit, tag, epoch, dirty


def _ensure_inside(root: Path, target: Path) -> None:
    try:
        target.absolute().relative_to(root.absolute())
    except ValueError as exc:
        raise ValueError("bundle target escapes its output root") from exc


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        details = path.lstat()
    except OSError:
        return False
    attributes = getattr(details, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return path.is_symlink() or bool(attributes & reparse_flag)


def _safe_remove_output(output_root: Path, target: Path) -> None:
    _ensure_inside(output_root, target)
    if _is_reparse_or_symlink(target):
        raise ValueError("refusing to replace a reparse or symbolic-link bundle target")
    if target.is_dir():
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


def _copy_regular(source: Path, destination: Path) -> None:
    details = source.lstat()
    if source.is_symlink() or not stat.S_ISREG(details.st_mode):
        raise ValueError(f"bundle source is not a regular non-link file: {source.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def _component_for(path: str) -> tuple[ComponentId, DestinationCategory, str]:
    if path.startswith("artifacts/") and path.endswith(".whl"):
        return ComponentId.MCP_WHEEL, DestinationCategory.PYTHON_ENVIRONMENT, __version__
    if path.startswith("artifacts/") and path.endswith(".tar.gz"):
        return ComponentId.MCP_SDIST, DestinationCategory.PYTHON_ENVIRONMENT, __version__
    if path.startswith("freecad/OpenCADBridge/"):
        return ComponentId.FREECAD_ADDON, DestinationCategory.FREECAD_MOD, "0.1.0"
    if path.startswith("config/"):
        return ComponentId.CLIENT_CONFIGURATION, DestinationCategory.CLIENT_CONFIG, __version__
    if path == "LICENSE":
        return ComponentId.LICENSE, DestinationCategory.NONE, __version__
    return ComponentId.DOCUMENTATION, DestinationCategory.DOCUMENTATION, __version__


def _media_type(path: str) -> str:
    if path.endswith(".whl"):
        return "application/zip"
    if path.endswith(".tar.gz"):
        return "application/gzip"
    if path.endswith(".toml"):
        return "application/toml"
    guessed = mimetypes.guess_type(path)[0]
    return guessed or "application/octet-stream"


def _inventory(bundle_root: Path) -> tuple[BundleComponent, ...]:
    components: list[BundleComponent] = []
    for path in sorted(bundle_root.rglob("*"), key=lambda item: item.as_posix().casefold()):
        if path.is_dir():
            continue
        if path.is_symlink():
            raise ValueError("bundle staging contains a symbolic link")
        relative = validate_relative_path(path.relative_to(bundle_root).as_posix())
        if relative in {"manifest.json", "CHECKSUMS.sha256"}:
            continue
        component, destination, version = _component_for(relative)
        components.append(
            BundleComponent(
                component=component,
                path=relative,
                media_type=_media_type(relative),
                size_bytes=path.stat().st_size,
                sha256=file_sha256(path),
                version=version,
                destination=destination,
                required=True,
            )
        )
    return tuple(components)


def validate_archive_names(names: tuple[str, ...]) -> None:
    normalized: set[str] = set()
    for name in names:
        if "\\" in name or name.startswith(("/", "\\")):
            raise ValueError("archive member path is not portable and relative")
        validate_relative_path(name)
        raw_parts = name.split("/")
        if any(part in {"", ".", ".."} for part in raw_parts):
            raise ValueError("archive member contains an unsafe path segment")
        parts = PurePosixPath(name).parts
        if not parts:
            raise ValueError("archive member contains an unsafe path segment")
        if ":" in parts[0]:
            raise ValueError("archive member is drive-qualified")
        key = "/".join(parts).casefold()
        if key in normalized:
            raise ValueError("archive member contains a Windows case collision")
        normalized.add(key)


def write_deterministic_zip(source_root: Path, archive: Path, *, epoch: int) -> None:
    files = tuple(
        sorted(
            (path for path in source_root.rglob("*") if path.is_file()),
            key=lambda item: item.relative_to(source_root.parent).as_posix().casefold(),
        )
    )
    names = tuple(path.relative_to(source_root.parent).as_posix() for path in files)
    validate_archive_names(names)
    timestamp = datetime.fromtimestamp(epoch, tz=UTC)
    date_time = (
        max(1980, timestamp.year),
        timestamp.month,
        timestamp.day,
        timestamp.hour,
        timestamp.minute,
        timestamp.second - (timestamp.second % 2),
    )
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path, name in zip(files, names, strict=True):
            if path.is_symlink():
                raise ValueError("archive input contains a symbolic link")
            info = zipfile.ZipInfo(name, date_time=date_time)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(
                info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )


def _run_checked(arguments: list[str], *, environment: dict[str, str], timeout: int = 120) -> None:
    result = subprocess.run(  # nosec B603
        arguments,
        cwd=REPOSITORY,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
        shell=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"release build subprocess failed: {Path(arguments[0]).name}")


def _expected_component_paths(artifacts: tuple[Path, ...]) -> set[str]:
    artifact_paths = {f"artifacts/{path.name}" for path in artifacts}
    fixed_paths = set(FIXED_DOCS.values())
    addon_source = REPOSITORY / "apps" / "freecad_addon" / "OpenCADBridge"
    addon_paths = {
        f"freecad/OpenCADBridge/{path.relative_to(addon_source).as_posix()}"
        for path in addon_source.iterdir()
        if path.is_file() and path.name != "__pycache__"
    }
    protocol_paths = {
        f"freecad/OpenCADBridge/opencad_protocol/{path.name}"
        for path in (REPOSITORY / "packages" / "protocol" / "opencad_protocol").iterdir()
        if path.is_file() and path.suffix == ".py"
    }
    return artifact_paths | fixed_paths | addon_paths | protocol_paths


def build_bundle(
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    *,
    allow_dirty: bool = False,
) -> tuple[Path, Path, Path]:
    output_root = output_root.absolute()
    output_root.mkdir(parents=True, exist_ok=True)
    if _is_reparse_or_symlink(output_root):
        raise ValueError("bundle output root must not be a reparse or symbolic link")
    bundle_root = output_root / BUNDLE_NAME
    archive = output_root / f"{BUNDLE_NAME}.zip"
    checksum = output_root / f"{BUNDLE_NAME}.zip.sha256"
    for target in (bundle_root, archive, checksum):
        _safe_remove_output(output_root, target)
    commit, tag, epoch, source_dirty = _source_metadata(allow_dirty=allow_dirty)
    environment = os.environ.copy()
    environment["SOURCE_DATE_EPOCH"] = str(epoch)
    with tempfile.TemporaryDirectory(prefix="cadforge-alpha-build-", dir=output_root) as temporary:
        staging = Path(temporary) / BUNDLE_NAME
        artifacts = Path(temporary) / "artifacts-build"
        artifacts.mkdir(parents=True)
        uv = shutil.which("uv")
        if not uv:
            raise RuntimeError("uv is required to build the release artifacts")
        _run_checked([uv, "build", "--out-dir", str(artifacts)], environment=environment)
        built = sorted(artifacts.iterdir(), key=lambda item: item.name.casefold())
        wheels = [item for item in built if item.suffix == ".whl"]
        sdists = [item for item in built if item.name.endswith(".tar.gz")]
        if len(wheels) != 1 or len(sdists) != 1:
            raise RuntimeError("release build did not produce exactly one wheel and one sdist")
        _copy_regular(wheels[0], staging / "artifacts" / wheels[0].name)
        _copy_regular(sdists[0], staging / "artifacts" / sdists[0].name)
        _run_checked(
            [
                sys.executable,
                str(REPOSITORY / "scripts" / "build_freecad_addon.py"),
                "--output",
                str(staging / "freecad" / "OpenCADBridge"),
            ],
            environment=environment,
        )
        for source, relative in FIXED_DOCS.items():
            _copy_regular(source, staging / validate_relative_path(relative))
        components = _inventory(staging)
        actual_paths = {component.path for component in components}
        expected_paths = _expected_component_paths(tuple(wheels + sdists))
        if actual_paths != expected_paths:
            raise RuntimeError(
                "bundle staging does not match the exact approved component inventory"
            )
        manifest = AlphaBundleManifest(
            bundle_name=BUNDLE_NAME,
            source_commit=commit,
            source_tag=tag,
            source_dirty=source_dirty,
            build_timestamp=datetime.fromtimestamp(epoch, tz=UTC),
            components=components,
            known_limitations=KNOWN_LIMITATIONS,
        )
        (staging / "manifest.json").write_text(
            json.dumps(manifest.model_dump(mode="json", by_alias=True), indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
        checksum_lines = [f"{component.sha256}  {component.path}" for component in components]
        (staging / "CHECKSUMS.sha256").write_text(
            "\n".join(checksum_lines) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        staging.rename(bundle_root)
    write_deterministic_zip(bundle_root, archive, epoch=epoch)
    archive_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum.write_text(
        f"{archive_hash}  {archive.name}\n",
        encoding="utf-8",
        newline="\n",
    )
    return bundle_root, archive, checksum


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument(
        "--allow-dirty",
        action="store_true",
        help=(
            "Build development evidence while recording source_dirty=true and omitting source_tag."
        ),
    )
    args = parser.parse_args()
    bundle_root, archive, checksum = build_bundle(args.output_root, allow_dirty=args.allow_dirty)
    print(bundle_root)
    print(archive)
    print(checksum)


if __name__ == "__main__":
    main()
