"""Public MCP generation, capability discovery, hierarchy fallback, and real sidecar E2E tests."""

from __future__ import annotations

from pathlib import Path

import anyio
import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from opencad_designspec.spec import DesignSpec
from opencad_mcp.server import mcp
from opencad_mcp.tools.public_generation import (
    discover_sidecar_executable,
    generate_design_public_tool,
    generation_capabilities_public_tool,
)


def test_generation_capabilities_enriches_all_14_recipes_with_example_specs() -> None:
    res = generation_capabilities_public_tool({}, request_id="req_cap_01")
    assert res.ok is True
    assert res.data is not None
    assert res.data.total == 14
    assert len(res.data.recipes) == 14
    assert res.data.declarative_csg_supported is True

    for entry in res.data.recipes:
        assert entry["units"] == "mm"
        assert entry["kind"] in {"part", "assembly"}
        assert isinstance(entry["default_parameters"], dict)
        assert len(entry["default_parameters"]) >= 1
        assert isinstance(entry["example_design_spec"], dict)
        spec = DesignSpec.model_validate(entry["example_design_spec"])
        assert spec.model_dump()["units"] == "mm"


def test_generation_capabilities_filters_by_recipe_or_family() -> None:
    res = generation_capabilities_public_tool({"recipe_id": "flange"}, request_id="req_cap_filter")
    assert res.ok is True
    assert res.data is not None
    assert res.data.total == 1
    assert res.data.recipes[0]["recipe_id"] == "flange/0.1"


def test_generation_capabilities_rejects_unknown_fields() -> None:
    res = generation_capabilities_public_tool({"unexpected_field": True}, request_id="req_cap_bad")
    assert res.ok is False
    assert res.error is not None
    assert res.error["code"] == "INVALID_REQUEST"


def test_generate_design_returns_unavailable_when_sidecar_disabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CADFORGE_DISABLE_AUTO_SIDECAR", "1")
    caps = generation_capabilities_public_tool(
        {"recipe_id": "bracket"}, request_id="req_cap_bracket"
    )
    assert caps.data is not None
    spec_dict = caps.data.recipes[0]["example_design_spec"]
    res = generate_design_public_tool(
        {"design_spec": spec_dict},
        request_id="req_gen_disabled",
        workspace_root=tmp_path / "ws",
    )
    assert res.ok is False
    assert res.error is not None
    assert res.error["code"] == "GENERATION_BACKEND_UNAVAILABLE"


def test_mcp_protocol_generation_capabilities_and_hierarchy_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENCAD_BRIDGE_TOKEN", raising=False)

    async def scenario() -> None:
        async with create_connected_server_and_client_session(mcp) as session:
            cap_res = await session.call_tool(
                "cadforge_generation_capabilities", {"recipe_id": "bracket"}
            )
            assert cap_res.isError is False
            assert cap_res.structuredContent is not None
            assert cap_res.structuredContent["ok"] is True
            assert cap_res.structuredContent["data"]["total"] == 1

            bad_cap = await session.call_tool(
                "cadforge_generation_capabilities", {"unknown": "field"}
            )
            assert bad_cap.isError is True
            assert bad_cap.structuredContent is not None
            assert bad_cap.structuredContent["ok"] is False

            hier_res = await session.call_tool("cadforge_hierarchy", {})
            assert hier_res.isError is True
            assert hier_res.structuredContent is not None
            assert hier_res.structuredContent["ok"] is False
            assert hier_res.structuredContent["error"]["code"] == "NO_ACTIVE_DOCUMENT"

            bad_hier = await session.call_tool("cadforge_hierarchy", {"unexpected": 1})
            assert bad_hier.isError is True
            assert bad_hier.structuredContent is not None
            assert bad_hier.structuredContent["error"]["code"] == "INVALID_REQUEST"

    anyio.run(scenario)


@pytest.mark.skipif(
    discover_sidecar_executable() is None,
    reason="requires local build123d-mcp sidecar executable",
)
def test_real_mcp_end_to_end_generate_reverse_engineer_and_compare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "cadforge_ws"
    monkeypatch.setenv("CADFORGE_WORKSPACE_ROOT", str(workspace))

    async def scenario() -> None:
        async with create_connected_server_and_client_session(mcp) as session:
            # 1. Discover bracket example_design_spec via MCP
            cap_res = await session.call_tool(
                "cadforge_generation_capabilities", {"recipe_id": "bracket"}
            )
            assert cap_res.isError is False
            assert cap_res.structuredContent is not None
            recipe_entry = cap_res.structuredContent["data"]["recipes"][0]
            example_spec = recipe_entry["example_design_spec"]

            # 2. Generate real 3D B-Rep bracket via MCP cadforge_generate
            gen_res = await session.call_tool("cadforge_generate", {"design_spec": example_spec})
            assert gen_res.isError is False
            assert gen_res.structuredContent is not None
            gen_data = gen_res.structuredContent["data"]
            assert gen_data["status"] == "GENERATED_AND_VERIFIED"
            assert gen_data["verification_summary"]["failed"] == 0
            assert gen_data["verification_summary"]["passed"] >= 5

            step_artifacts = [a for a in gen_data["artifacts"] if a["kind"] == "step"]
            assert len(step_artifacts) == 1
            step_path = workspace / step_artifacts[0]["relative_path"]
            assert step_path.is_file() and step_path.stat().st_size > 0

            # 3. Reverse-engineer the generated STEP file via cadforge_generation_capabilities
            rev_res = await session.call_tool(
                "cadforge_generation_capabilities",
                {" recipe_id": "bracket"}
                if False
                else {
                    "recipe_id": "bracket",
                    "inspect_step_path": str(step_path),
                },
            )
            assert rev_res.isError is False
            assert rev_res.structuredContent is not None
            inspection = rev_res.structuredContent["data"]["inspection_report"]
            assert inspection is not None
            assert inspection["valid"] is True
            assert inspection["suggested_family"] == "bracket"
            assert inspection["bounding_box_mm"]["length_mm"] == pytest.approx(100.0, abs=1e-3)
            assert inspection["bounding_box_mm"]["width_mm"] == pytest.approx(60.0, abs=1e-3)
            assert inspection["bounding_box_mm"]["height_mm"] == pytest.approx(10.0, abs=1e-3)
            assert len(inspection["holes"]) == 2

            # 4. Re-generate from the reverse-engineered DesignSpec and compare with reference STEP
            comp_res = await session.call_tool(
                "cadforge_generate",
                {
                    "design_spec": inspection["suggested_design_spec"],
                    "reference_step_path": str(step_path),
                },
            )
            assert comp_res.isError is False
            assert comp_res.structuredContent is not None
            comp_data = comp_res.structuredContent["data"]
            assert comp_data["status"] == "GENERATED_AND_VERIFIED"
            ref_comp = comp_data["reference_comparison"]
            assert ref_comp is not None
            assert ref_comp["within_tolerance"] is True
            assert ref_comp["volume_delta_mm3"] == pytest.approx(0.0, abs=1e-2)

    anyio.run(scenario)


def test_declarative_csg_validation_and_compilation() -> None:
    from opencad_generation.declarative_csg import (
        CsgPartSpec,
        compile_declarative_csg_to_build123d,
    )

    parts_payload = [
        {
            "part_id": "enclosure_shell",
            "color_rgb": [0.15, 0.16, 0.18],
            "transparency": 0,
            "operations": [
                {
                    "kind": "box",
                    "mode": "add",
                    "length_mm": 80.0,
                    "width_mm": 60.0,
                    "height_mm": 30.0,
                    "chamfer_mm": 1.5,
                },
                {
                    "kind": "box",
                    "mode": "subtract",
                    "length_mm": 74.0,
                    "width_mm": 54.0,
                    "height_mm": 28.0,
                    "center_mm": [0.0, 0.0, 3.0],
                },
                {
                    "kind": "linear_pattern",
                    "mode": "subtract",
                    "pattern_shape": "hex",
                    "diameter_mm": 6.0,
                    "height_mm": 10.0,
                    "count_x": 3,
                    "count_y": 2,
                    "spacing_x_mm": 12.0,
                    "spacing_y_mm": 12.0,
                    "center_mm": [0.0, 0.0, -15.0],
                },
            ],
        },
        {
            "part_id": "fan_guard_ring",
            "color_rgb": [1.0, 0.35, 0.0],
            "transparency": 10,
            "placement_mm": [0.0, 0.0, 18.0],
            "operations": [
                {
                    "kind": "cylinder",
                    "mode": "add",
                    "diameter_mm": 40.0,
                    "height_mm": 3.0,
                },
                {
                    "kind": "polar_pattern",
                    "mode": "subtract",
                    "pattern_shape": "cylinder",
                    "diameter_mm": 3.2,
                    "height_mm": 5.0,
                    "count": 4,
                    "radius_mm": 16.0,
                },
            ],
        },
    ]
    validated = [CsgPartSpec.model_validate(item) for item in parts_payload]
    source = compile_declarative_csg_to_build123d(validated, assembly_target="custom_assembly")
    assert "enclosure_shell" in source
    assert "fan_guard_ring" in source
    assert "RegularPolygon" in source
    assert "_cadforge_parts" in source

    with pytest.raises(ValueError):
        CsgPartSpec.model_validate({"part_id": "bad", "unknown_field": 1, "operations": []})


def test_stl_printability_and_shaded_png_renderer(tmp_path: Path) -> None:
    from opencad_generation.printability import analyze_stl_printability
    from opencad_generation.shaded_preview import render_stl_to_png

    # Write a minimal watertight ASCII STL tetrahedron (0,0,0)-(10,0,0)-(0,10,0)-(0,0,10)
    stl_file = tmp_path / "tetra.stl"
    stl_text = """solid tetra
facet normal 0 0 -1
  outer loop
    vertex 0 0 0
    vertex 0 10 0
    vertex 10 0 0
  endloop
endfacet
facet normal 0 -1 0
  outer loop
    vertex 0 0 0
    vertex 10 0 0
    vertex 0 0 10
  endloop
endfacet
facet normal -1 0 0
  outer loop
    vertex 0 0 0
    vertex 0 0 10
    vertex 0 10 0
  endloop
endfacet
facet normal 0.577 0.577 0.577
  outer loop
    vertex 10 0 0
    vertex 0 10 0
    vertex 0 0 10
  endloop
endfacet
endsolid tetra
"""
    stl_file.write_text(stl_text, encoding="utf-8")
    report = analyze_stl_printability(stl_file)
    assert report.triangle_count == 4
    assert report.watertight is True
    assert report.manifold is True
    assert report.volume_mm3 == pytest.approx(1000.0 / 6.0, abs=1e-2)
    assert report.bounding_box_mm == {"length_mm": 10.0, "width_mm": 10.0, "height_mm": 10.0}

    png_file = tmp_path / "tetra_iso.png"
    render_stl_to_png(stl_file, png_file, view="isometric", width=120, height=90)
    assert png_file.is_file()
    raw = png_file.read_bytes()
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(raw) > 100


def test_freecad_gui_loader_script_configures_gesture_and_bridge(tmp_path: Path) -> None:
    from opencad_freecad_adapter.gui_launcher import write_freecad_gui_loader_script

    cad_file = tmp_path / "demo.FCStd"
    cad_file.write_bytes(b"placeholder")
    script_file = tmp_path / "_open_demo.py"
    write_freecad_gui_loader_script(
        cad_file,
        script_file,
        part_styles={"MainBody": {"color_rgb": [1.0, 0.33, 0.0], "transparency": 10}},
    )
    script_text = script_file.read_text(encoding="utf-8")
    assert "Gui::GestureNavigationStyle" in script_text
    assert "start_bridge_from_environment" in script_text
    assert "viewIsometric()" in script_text
    assert "MainBody" in script_text


@pytest.mark.skipif(
    discover_sidecar_executable() is None,
    reason="requires local build123d-mcp sidecar executable",
)
def test_real_mcp_declarative_csg_printability_and_inline_previews(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "csg_ws"
    monkeypatch.setenv("CADFORGE_WORKSPACE_ROOT", str(workspace))

    async def scenario() -> None:
        async with create_connected_server_and_client_session(mcp) as session:
            gen_res = await session.call_tool(
                "cadforge_generate",
                {
                    "csg_parts": [
                        {
                            "part_id": "base_frame",
                            "color_rgb": [0.18, 0.20, 0.24],
                            "operations": [
                                {
                                    "kind": "box",
                                    "mode": "add",
                                    "length_mm": 60.0,
                                    "width_mm": 40.0,
                                    "height_mm": 12.0,
                                },
                                {
                                    "kind": "cylinder",
                                    "mode": "subtract",
                                    "diameter_mm": 16.0,
                                    "height_mm": 16.0,
                                    "sides": 6,
                                },
                            ],
                        },
                        {
                            "part_id": "top_ring",
                            "color_rgb": [1.0, 0.35, 0.0],
                            "placement_mm": [0.0, 0.0, 8.0],
                            "operations": [
                                {
                                    "kind": "cylinder",
                                    "mode": "add",
                                    "diameter_mm": 28.0,
                                    "height_mm": 4.0,
                                },
                                {
                                    "kind": "cylinder",
                                    "mode": "subtract",
                                    "diameter_mm": 20.0,
                                    "height_mm": 6.0,
                                },
                            ],
                        },
                    ],
                    "analyze_printability": True,
                    "include_preview_images": True,
                },
            )
            assert gen_res.isError is False
            assert gen_res.structuredContent is not None
            data = gen_res.structuredContent["data"]
            assert data["status"] == "GENERATED_AND_VERIFIED"
            assert data["recipe_id"] == "custom-csg/0.1"
            assert data["printability"] is not None
            assert data["printability"]["watertight"] is True
            assert data["printability"]["triangle_count"] > 10
            assert len(data["inline_previews_base64"]) >= 1
            assert any(getattr(item, "type", None) == "image" for item in gen_res.content)

    anyio.run(scenario)
