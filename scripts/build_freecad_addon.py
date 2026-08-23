"""Build a self-contained staged FreeCAD add-on bundle."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ADDON_SOURCE = REPO_ROOT / "apps" / "freecad_addon" / "OpenCADBridge"
PROTOCOL_SOURCE = REPO_ROOT / "packages" / "protocol" / "opencad_protocol"
DEFAULT_OUTPUT = REPO_ROOT / "dist" / "freecad-addon" / "OpenCADBridge"
FREECAD_SCAN_DIRECTORY_NAMES = frozenset({"mod", "addon", "addons", "add-on", "add-ons"})

ADDON_FILES = (
    "__init__.py",
    "Init.py",
    "InitGui.py",
    "README.md",
    "bridge_server.py",
    "commands.py",
    "dependency_cleanup.py",
    "dependency_graph_adapter.py",
    "document_lifecycle.py",
    "generation_state.py",
    "gui_dispatcher.py",
    "identity_session.py",
    "object_listing_adapter.py",
    "readonly_adapter.py",
    "response_encoding.py",
    "targeted_object_adapter.py",
    "typed_property_registry.py",
    "version.py",
)


def _freecad_scan_root(output_dir: Path) -> Path | None:
    for candidate in output_dir.parents:
        if candidate.name.casefold() in FREECAD_SCAN_DIRECTORY_NAMES:
            return candidate
    return None


def _is_opencadbridge_copy(path: Path) -> bool:
    compact_name = "".join(character for character in path.name.casefold() if character.isalnum())
    return "opencadbridge" in compact_name


def reject_backup_addons_in_scan_path(output_dir: Path) -> None:
    """Reject duplicate OpenCADBridge directories in a FreeCAD add-on scan root."""

    scan_root = _freecad_scan_root(output_dir)
    if scan_root is None or not scan_root.exists():
        return
    intended_output = output_dir.absolute()
    candidates = [
        candidate
        for candidate in scan_root.iterdir()
        if candidate.is_dir()
        and candidate.absolute() != intended_output
        and _is_opencadbridge_copy(candidate)
    ]
    if output_dir.is_dir():
        candidates.extend(
            candidate
            for candidate in output_dir.iterdir()
            if candidate.is_dir() and _is_opencadbridge_copy(candidate)
        )
    conflicts = sorted(str(candidate.relative_to(scan_root)) for candidate in candidates)
    if conflicts:
        joined = ", ".join(conflicts)
        raise ValueError(
            f"FreeCAD add-on scan path contains backup-like OpenCADBridge directories: {joined}"
        )


def build_addon(output_dir: Path = DEFAULT_OUTPUT) -> Path:
    reject_backup_addons_in_scan_path(output_dir)
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    for filename in ADDON_FILES:
        shutil.copy2(ADDON_SOURCE / filename, output_dir / filename)

    shutil.copytree(
        PROTOCOL_SOURCE,
        output_dir / "opencad_protocol",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output directory for the staged OpenCADBridge add-on.",
    )
    args = parser.parse_args()
    output_dir = build_addon(args.output)
    print(output_dir)


if __name__ == "__main__":
    main()
