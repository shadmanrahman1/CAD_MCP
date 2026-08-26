"""Post-install qualification: verify generation works without FreeCAD.

Runs inside the CADForge install-root venv where build123d/OCP are
installed as production dependencies. Uses lazy imports so the dev
environment (which may not have build123d) passes type checking.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _check() -> int:
    ws = (
        Path(sys.argv[sys.argv.index("--workspace") + 1])
        if "--workspace" in sys.argv
        else Path(".")
    )
    ws.mkdir(parents=True, exist_ok=True)

    import importlib.metadata as im  # noqa: PLC0415

    import build123d  # noqa: PLC0415

    b3d_version = im.version("build123d")
    ocp_version = im.version("cadquery-ocp-novtk")
    print(f"build123d {b3d_version} / OCP {ocp_version}")

    box = build123d.Box(10, 10, 10)
    vol = box.volume
    if abs(vol - 1000.0) > 0.001:
        print(f"QUALIFICATION FAIL: volume {vol} != 1000.0")
        return 1

    step_path = ws / "qualification.step"
    build123d.export_step(box, str(step_path))
    if not step_path.exists() or step_path.stat().st_size < 100:
        print("QUALIFICATION FAIL: STEP export too small")
        return 1

    print("QUALIFICATION PASS")
    return 0


def main() -> int:
    return _check()


if __name__ == "__main__":
    sys.exit(main())
