"""Write the active FreeCAD user/resource roots for the controlled 006G installer."""

from __future__ import annotations

import json
import os
from pathlib import Path

import FreeCAD  # type: ignore


def main() -> None:
    output_value = os.environ.get("CADFORGE_006G_PROFILE_PROBE", "")
    if not output_value:
        raise RuntimeError("profile probe output is unavailable")
    output = Path(output_value).absolute()
    if not output.parent.is_dir() or not output.parent.name.startswith("cadforge-006g-"):
        raise RuntimeError("profile probe output is invalid")
    payload = {
        "user_app_data": str(Path(FreeCAD.getUserAppDataDir()).absolute()),
        "resource_root": str(Path(FreeCAD.getResourceDir()).absolute()),
        "freecad_version": ".".join(str(item) for item in FreeCAD.Version()[:3]),
    }
    output.write_text(
        json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


main()
