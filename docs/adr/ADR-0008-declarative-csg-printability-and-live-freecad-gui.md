# ADR-0008: Declarative Multi-Part CSG, 3D Printability Analysis, Shaded Previews, and Live FreeCAD Desktop GUI Launch

- Status: Accepted
- Date: 2026-10-19
- Decision owners: OpenCAD Forge maintainers
- Depends on: ADR-0002, ADR-0005, ADR-0006, ADR-0007
- Baseline: `targeted-object-property-inspection-v0.8.0`

## Context

Comparative evaluation against other open-source FreeCAD MCP implementations (`neka-nat/freecad-mcp`, `contextform/freecad-mcp`, `Coben-3d/freecad-mcp`) and dogfooding on a 7-part Samsung Galaxy J7 Nxt Cyberdeck assembly identified three high-value workflow gaps:

1. **Complex Multi-Part Freeform CSG & Pattern Assemblies**: While fixed parametric recipes (`bracket/0.1`, `electronics-enclosure/0.1`, etc.) cover standard mechanical parts, AI agents need a safe, schema-validated way to compose arbitrary multi-part 3D assemblies (angled coordinate frames, chamfers, fillets, hexagonal/polygonal prisms, linear/honeycomb patterns, polar patterns, and lofted hull wedges) without exposing arbitrary Python execution (`execute_code`).
2. **Mathematical 3D Printability & Multimodal Visual Previews**: Agents require both mathematical DFM/printability verification (watertightness, manifold edge topology, $>45^\circ$ overhang ratio, support needs, and PLA mass estimation) and guaranteed multi-angle 3D shaded PNG previews (including inline MCP `ImageContent` for multimodal vision models) even when OpenGL offscreen rendering is unavailable.
3. **Zero-Click Native `.FCStd` Export & Interactive Desktop GUI Launch**: When an MCP server runs inside a background or sandboxed Windows desktop (`WinSta0\exebox-*`), launching FreeCAD directly produces an invisible window unless explicitly bound to `WinSta0\Default`. Users also expect Gesture mouse navigation (`Left-Click Drag` to rotate) and `OpenCADBridge` to be pre-configured automatically.

## Decision

We extend `cadforge_generate` and `cadforge_generation_capabilities` (while preserving the exact 9-tool public MCP surface in `PUBLIC_TOOL_NAMES`) with four bounded, unit-explicit modules:

1. **Declarative Multi-Part CSG Compiler (`packages/generation/opencad_generation/declarative_csg.py`)** and **Cyberdeck Enclosure Recipe (`packages/generation/opencad_generation/recipes/cyberdeck_enclosure.py`)**:
   - `CsgPartSpec` and `CsgOperationSpec` enforce `extra="forbid"`, explicit `_mm` and `_deg` fields, and compile deterministically to `build123d` B-Rep source executed inside the isolated sidecar.
   - `cyberdeck-enclosure/0.1` adds a 14th built-in parametric multi-part recipe (`base_body`, `cooling_lid`, `fan_guard`, `heatsink`, `cyberdeck_assembly`).
2. **Mathematical 3D Printability Analyzer (`packages/generation/opencad_generation/printability.py`)**:
   - `analyze_stl_printability()` parses binary and ASCII STL meshes and computes watertightness, manifold edge sharing, surface area ($\text{mm}^2$), signed volume ($\text{mm}^3$), overhang ratio ($n_z < -\cos 45^\circ$), support recommendations, and estimated PLA filament grams.
3. **Pure-Python 3D Shaded PNG Renderer (`packages/generation/opencad_generation/shaded_preview.py`)**:
   - Uses standard library `math`, `struct`, and `zlib` to rasterize depth-buffered, Lambertian-shaded orthographic PNG views (`isometric`, `front`, `top`, `right`) with per-part RGB colors and optional inline MCP `ImageContent` (`include_preview_images=True`).
4. **Native `.FCStd` Exporter & Interactive Desktop Launcher (`packages/freecad_adapter/opencad_freecad_adapter/gui_launcher.py`)**:
   - `convert_step_to_fcstd()` converts generated STEP assemblies into native `.FCStd` documents via `freecadcmd`.
   - `launch_freecad_on_interactive_desktop()` binds `STARTUPINFOW.lpDesktop = "WinSta0\\Default"` on Windows, sets `Gui::GestureNavigationStyle`, applies per-part `ShapeColor` and `Transparency`, frames the isometric `fitAll()` view, and auto-starts `OpenCADBridge`.

## Consequences

- **Safety Preserved**: Arbitrary Python execution remains strictly forbidden across all MCP tools.
- **Zero Extra Production Dependencies**: Printability analysis, shaded PNG rendering, and desktop launching rely exclusively on the Python standard library and existing project packages.
- **Full Contract Compatibility**: The 9-tool MCP surface (`PUBLIC_TOOL_NAMES`) and all strict input/output validation contracts remain intact.
