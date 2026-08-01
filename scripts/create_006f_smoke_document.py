"""Create the disposable 006F runtime fixture with FreeCADCmd."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import FreeCAD  # type: ignore[import-not-found]
import Part  # type: ignore[import-not-found]


def main() -> None:
    configured_output = os.environ.get("OPENCAD_006F_FIXTURE_PATH")
    if configured_output:
        output = Path(configured_output).resolve()
    elif len(sys.argv) == 2:
        output = Path(sys.argv[1]).resolve()
    else:
        raise SystemExit(
            "set OPENCAD_006F_FIXTURE_PATH or use: "
            "FreeCADCmd create_006f_smoke_document.py OUTPUT.FCStd"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    document = FreeCAD.newDocument("CADForge006FSmoke")
    try:
        base = document.addObject("Part::Feature", "BaseBlock")
        base.Label = "006F Base Block"
        base.Shape = Part.makeBox(20, 12, 5)

        boss = document.addObject("Part::Feature", "Boss")
        boss.Label = "006F Boss"
        boss.Shape = Part.makeCylinder(3, 8, FreeCAD.Vector(10, 6, 5))

        dependent = document.addObject("Part::Feature", "DependentFeature")
        dependent.Label = "006F Dependent Feature"
        dependent.addProperty("App::PropertyLink", "Source", "CADForge")
        dependent.Source = base
        dependent.Shape = base.Shape.fuse(boss.Shape)

        link_holder = document.addObject("App::FeaturePython", "LinkHolder")
        link_holder.Label = "006F Link Holder"
        link_holder.addProperty("App::PropertyLinkList", "Inputs", "CADForge")
        link_holder.Inputs = [base, boss, dependent]

        document.recompute()
        document.saveAs(str(output))
    finally:
        FreeCAD.closeDocument(document.Name)


if __name__ == "__main__":
    main()
