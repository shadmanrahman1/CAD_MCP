"""Unit and contract tests for CAD reverse-engineering and starter DesignSpec synthesis."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from opencad_designspec.spec import DesignSpec
from opencad_generation import recipes
from opencad_generation.errors import GenerationError
from opencad_generation.reverse_engineer import (
    build_example_design_spec,
    compare_with_reference_step,
    draft_design_spec_from_observation,
    inspect_cad_file,
)


@pytest.mark.parametrize("recipe_id", recipes.registered_ids())
def test_every_registered_recipe_has_valid_feasible_example_design_spec(recipe_id: str) -> None:
    spec_dict = build_example_design_spec(recipe_id)
    spec = DesignSpec.model_validate(spec_dict)
    selected = recipes.select(spec)
    assert selected.recipe_id == recipe_id
    defaults = spec.default_values()
    source = selected.build_source(spec, defaults)
    assert "from build123d import *" in source
    assert "_cadforge_parts" in source


def test_draft_design_spec_recognizes_circular_flange() -> None:
    holes = [
        {"diameter_mm": 40.0, "location_mm": [0.0, 0.0, 5.0], "through": True},
        {"diameter_mm": 8.0, "location_mm": [37.5, 0.0, 5.0], "through": True},
        {"diameter_mm": 8.0, "location_mm": [0.0, 37.5, 5.0], "through": True},
        {"diameter_mm": 8.0, "location_mm": [-37.5, 0.0, 5.0], "through": True},
        {"diameter_mm": 8.0, "location_mm": [0.0, -37.5, 5.0], "through": True},
    ]
    family, spec_dict = draft_design_spec_from_observation(
        design_id="Flange_Sample_01",
        length_mm=100.0,
        width_mm=100.0,
        height_mm=10.0,
        volume_mm3=63931.4,
        holes=holes,
        hole_patterns=[{"type": "bolt_circle", "diameter_mm": 75.0, "hole_count": 4}],
    )
    assert family == "flange"
    spec = DesignSpec.model_validate(spec_dict)
    defaults = spec.default_values()
    assert defaults["outer_diameter"] == pytest.approx(100.0)
    assert defaults["bore_diameter"] == pytest.approx(40.0)
    assert defaults["bolt_hole_diameter"] == pytest.approx(8.0)
    assert defaults["bolt_circle_diameter"] == pytest.approx(75.0)
    assert defaults["bolt_hole_count"] == pytest.approx(4.0)


def test_draft_design_spec_recognizes_cylindrical_spacer() -> None:
    family, spec_dict = draft_design_spec_from_observation(
        design_id="spacer_20x10x25",
        length_mm=20.0,
        width_mm=20.0,
        height_mm=25.0,
        volume_mm3=5890.49,
        holes=[{"diameter_mm": 10.0, "location_mm": [0.0, 0.0, 12.5], "through": True}],
    )
    assert family == "spacer_adapter"
    spec = DesignSpec.model_validate(spec_dict)
    defaults = spec.default_values()
    assert defaults["outer_diameter"] == pytest.approx(20.0)
    assert defaults["inner_diameter"] == pytest.approx(10.0)
    assert defaults["length"] == pytest.approx(25.0)


def test_draft_design_spec_recognizes_four_hole_mounting_plate() -> None:
    holes = [
        {"diameter_mm": 6.0, "location_mm": [-48.0, -30.0, 2.5], "through": True},
        {"diameter_mm": 6.0, "location_mm": [48.0, -30.0, 2.5], "through": True},
        {"diameter_mm": 6.0, "location_mm": [-48.0, 30.0, 2.5], "through": True},
        {"diameter_mm": 6.0, "location_mm": [48.0, 30.0, 2.5], "through": True},
    ]
    family, spec_dict = draft_design_spec_from_observation(
        design_id="panel_plate",
        length_mm=120.0,
        width_mm=80.0,
        height_mm=5.0,
        volume_mm3=47434.5,
        holes=holes,
    )
    assert family == "mounting_plate"
    spec = DesignSpec.model_validate(spec_dict)
    defaults = spec.default_values()
    assert defaults["length"] == pytest.approx(120.0)
    assert defaults["width"] == pytest.approx(80.0)
    assert defaults["thickness"] == pytest.approx(5.0)
    assert defaults["hole_diameter"] == pytest.approx(6.0)
    assert defaults["hole_inset_x"] == pytest.approx(12.0)
    assert defaults["hole_inset_y"] == pytest.approx(10.0)


def test_draft_design_spec_recognizes_two_hole_bracket() -> None:
    holes = [
        {"diameter_mm": 5.0, "location_mm": [-35.0, 0.0, 5.0], "through": True},
        {"diameter_mm": 5.0, "location_mm": [35.0, 0.0, 5.0], "through": True},
    ]
    family, spec_dict = draft_design_spec_from_observation(
        design_id="bracket_100x60",
        length_mm=100.0,
        width_mm=60.0,
        height_mm=10.0,
        volume_mm3=59607.3,
        holes=holes,
    )
    assert family == "bracket"
    spec = DesignSpec.model_validate(spec_dict)
    defaults = spec.default_values()
    assert defaults["hole_center_spacing"] == pytest.approx(70.0)
    assert defaults["hole_diameter"] == pytest.approx(5.0)


def test_draft_design_spec_recognizes_hollow_enclosure() -> None:
    family, spec_dict = draft_design_spec_from_observation(
        design_id="project_box",
        length_mm=120.0,
        width_mm=80.0,
        height_mm=35.0,
        volume_mm3=50000.0,
        holes=[],
    )
    assert family == "electronics_enclosure"
    spec = DesignSpec.model_validate(spec_dict)
    assert spec.family == "electronics_enclosure"


class _FakeInspectionBackend:
    def __init__(self) -> None:
        self.started = False

    def health(self) -> bool:
        return self.started

    def start(self) -> None:
        self.started = True

    def warmup(self) -> None:
        return None

    def import_cad_file(self, path: Path, name: str = "") -> dict[str, Any]:
        return {
            "imported": name or "imported_part",
            "format": "step",
            "path": str(path),
            "volume": 59607.3009,
            "solids": 1,
            "faces": 8,
            "edges": 16,
            "vertices": 12,
            "bbox": {"xsize": 100.0, "ysize": 60.0, "zsize": 10.0},
        }

    def measure_part(self, name: str) -> dict[str, Any]:
        del name
        return {
            "volume": 59607.3009,
            "bbox": {"xsize": 100.0, "ysize": 60.0, "zsize": 10.0},
        }

    def find_holes_part(self, name: str) -> dict[str, Any]:
        del name
        return {
            "count": 2,
            "holes": [
                {
                    "diameter": 5.0,
                    "depth": 10.0,
                    "through": True,
                    "location": [-35.0, 0.0, 5.0],
                    "axis": [0.0, 0.0, -1.0],
                },
                {
                    "diameter": 5.0,
                    "depth": 10.0,
                    "through": True,
                    "location": [35.0, 0.0, 5.0],
                    "axis": [0.0, 0.0, -1.0],
                },
            ],
            "patterns": [],
        }

    def find_bosses_part(self, name: str) -> dict[str, Any]:
        del name
        return {"count": 0, "bosses": []}

    def validate_part(self, name: str) -> tuple[bool, str]:
        del name
        return True, "gate_passes_gate=true"

    def compare_parts(self, a: str, b: str, kind: str = "shape") -> dict[str, Any]:
        del a, b, kind
        return {"volume_delta": 0.0, "exact_match": True}


def test_inspect_cad_file_and_reference_comparison_with_fake_backend(tmp_path: Path) -> None:
    step_file = tmp_path / "sample_bracket.step"
    step_file.write_text("ISO-10303-21;\nEND-ISO-10303-21;\n", encoding="utf-8")
    ws = tmp_path / "ws"
    backend = _FakeInspectionBackend()

    report = inspect_cad_file(step_file, backend=backend, workspace_root=ws)
    dumped = report.model_dump()
    assert dumped["source_file"] == "sample_bracket.step"
    assert dumped["units"] == "mm"
    assert dumped["valid"] is True
    assert dumped["suggested_family"] == "bracket"
    assert len(dumped["holes"]) == 2
    assert "Face" not in str(dumped)
    assert "Edge" not in str(dumped)

    comparison = compare_with_reference_step(
        backend=backend,
        generated_name="bracket",
        reference_step_path=step_file,
        workspace_root=ws,
    )
    assert comparison["within_tolerance"] is True
    assert comparison["volume_delta_mm3"] == 0.0


def test_inspect_cad_file_rejects_disallowed_extension(tmp_path: Path) -> None:
    bad_file = tmp_path / "script.py"
    bad_file.write_text("print(1)\n", encoding="utf-8")
    with pytest.raises(GenerationError, match="unsupported CAD file extension"):
        inspect_cad_file(
            bad_file,
            backend=_FakeInspectionBackend(),
            workspace_root=tmp_path / "ws",
        )


def test_stl_signed_volume_and_enclosure_with_io_holes(tmp_path: Path) -> None:
    from opencad_generation.reverse_engineer import _compute_stl_signed_volume

    # ASCII STL for a 10x10x10 mm cube (12 triangles, volume = 1000.0 mm^3)
    ascii_stl = tmp_path / "cube10.stl"
    ascii_stl.write_text(
        """solid cube
facet normal 0 0 -1
  outer loop
    vertex 0 0 0
    vertex 0 10 0
    vertex 10 10 0
  endloop
endfacet
facet normal 0 0 -1
  outer loop
    vertex 0 0 0
    vertex 10 10 0
    vertex 10 0 0
  endloop
endfacet
facet normal 0 0 1
  outer loop
    vertex 0 0 10
    vertex 10 0 10
    vertex 10 10 10
  endloop
endfacet
facet normal 0 0 1
  outer loop
    vertex 0 0 10
    vertex 10 10 10
    vertex 0 10 10
  endloop
endfacet
facet normal 0 -1 0
  outer loop
    vertex 0 0 0
    vertex 10 0 0
    vertex 10 0 10
  endloop
endfacet
facet normal 0 -1 0
  outer loop
    vertex 0 0 0
    vertex 10 0 10
    vertex 0 0 10
  endloop
endfacet
facet normal 1 0 0
  outer loop
    vertex 10 0 0
    vertex 10 10 0
    vertex 10 10 10
  endloop
endfacet
facet normal 1 0 0
  outer loop
    vertex 10 0 0
    vertex 10 10 10
    vertex 10 0 10
  endloop
endfacet
facet normal 0 1 0
  outer loop
    vertex 0 10 0
    vertex 0 10 10
    vertex 10 10 10
  endloop
endfacet
facet normal 0 1 0
  outer loop
    vertex 0 10 0
    vertex 10 10 10
    vertex 10 10 0
  endloop
endfacet
facet normal -1 0 0
  outer loop
    vertex 0 0 0
    vertex 0 0 10
    vertex 0 10 10
  endloop
endfacet
facet normal -1 0 0
  outer loop
    vertex 0 0 0
    vertex 0 10 10
    vertex 0 10 0
  endloop
endfacet
endsolid cube
""",
        encoding="utf-8",
    )
    assert _compute_stl_signed_volume(ascii_stl) == pytest.approx(1000.0)

    family, spec_dict = draft_design_spec_from_observation(
        design_id="cyberdeck_base",
        length_mm=169.2,
        width_mm=130.0,
        height_mm=68.0,
        volume_mm3=294584.59,
        holes=[{"diameter_mm": 8.2, "location_mm": [25.0, 130.0, 20.0], "through": True}],
    )
    assert family == "electronics_enclosure"
    assert DesignSpec.model_validate(spec_dict).family == "electronics_enclosure"
