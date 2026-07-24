"""Build a self-contained staged FreeCAD add-on bundle."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ADDON_SOURCE = REPO_ROOT / "apps" / "freecad_addon" / "OpenCADBridge"
PROTOCOL_SOURCE = REPO_ROOT / "packages" / "protocol" / "opencad_protocol"
DEFAULT_OUTPUT = REPO_ROOT / "dist" / "freecad-addon" / "OpenCADBridge"

ADDON_FILES = (
    "__init__.py",
    "Init.py",
    "InitGui.py",
    "README.md",
    "bridge_server.py",
    "commands.py",
    "document_lifecycle.py",
    "gui_dispatcher.py",
    "identity_session.py",
    "readonly_adapter.py",
    "version.py",
)


def build_addon(output_dir: Path = DEFAULT_OUTPUT) -> Path:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    for filename in ADDON_FILES:
        shutil.copy2(ADDON_SOURCE / filename, output_dir / filename)

    shutil.copytree(PROTOCOL_SOURCE, output_dir / "opencad_protocol")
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
