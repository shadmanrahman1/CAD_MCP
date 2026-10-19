# Agent Guide: using CADForge from an AI agent

This page is written for **LLM agents and the people wiring them up**. It is the shortest path from "server connected" to "verified part on disk".

## 0. Ground rules

1. **Units are always explicit**: millimetres (`mm`) and degrees (`deg`). Field names carry the unit (`length_mm`, `rotation_deg`).
2. **Unknown fields are rejected.** If you get `INVALID_DESIGN`, read `error.message`; it names the exact field.
3. **"It ran" is not success.** Check `data.status == "GENERATED_AND_VERIFIED"` and read `data.verification_summary`.
4. **Never invent object references** for FreeCAD tools. Always obtain them from `cadforge_list_objects` first.
5. Do not ask for, or attempt to send, raw Python. There is no tool for it by design.

## 1. Recommended workflow

```text
cadforge_health                          # is the server alive? is FreeCAD attached? (optional)
cadforge_generation_capabilities         # discover recipes, defaults, examples
cadforge_generate                        # build + verify
(read result) → adjust values → cadforge_generate again
```

### A. Use a recipe (fastest, most reliable)

1. Call `cadforge_generation_capabilities` with `{"recipe_id": "flange"}`.
2. Take `data.recipes[0].example_design_spec`; change only the numbers you need.
3. Call `cadforge_generate`:

```json
{ "design_spec": { "...": "from step 2" }, "values": { "outer_diameter": 80.0 } }
```

`values` overrides parameters by name (all in mm). Out-of-range or infeasible values return `RECIPE_INFEASIBLE` with a reason, so adjust and retry.

### B. Free-form design with declarative CSG

When no recipe fits, send `csg_parts` instead of `design_spec`:

```json
{
  "csg_parts": [
    {
      "part_id": "base_plate",
      "color_rgb": [0.2, 0.5, 0.9],
      "operations": [
        { "kind": "box", "length_mm": 80, "width_mm": 50, "height_mm": 6 },
        { "kind": "cylinder", "mode": "subtract",
          "diameter_mm": 5, "height_mm": 8, "center_mm": [30, 18, 0] }
      ]
    }
  ],
  "analyze_printability": true
}
```

| `kind` | Required fields |
| :--- | :--- |
| `box` | `length_mm`, `width_mm`, `height_mm` |
| `cylinder` | `diameter_mm`, `height_mm` (add `sides: 6` for a hex prism) |
| `sphere` | `diameter_mm` |
| `cone` | `diameter_mm`, `top_diameter_mm`, `height_mm` |
| `hull_wedge` | `rear_box_mm`, `rear_offset_mm`, `front_box_mm`, `front_offset_mm` |
| `linear_pattern` | `pattern_shape` + dimensions + `count_x/y/z`, `spacing_x/y/z_mm` |
| `polar_pattern` | `pattern_shape` + dimensions + `count`, `radius_mm`, `full_angle_deg` |

Every operation also accepts `mode` (`add` / `subtract` / `intersect`), `center_mm`, `rotation_deg`, and optional `chamfer_mm` / `fillet_mm`. Each part accepts `placement_mm`, `rotation_deg`, `color_rgb` (0 to 1) and `transparency` (0 to 90).

Tip: build **one part per physical component** (so each gets its own colour/STL), and use `subtract` operations for holes rather than separate parts.

### C. Reverse-engineer an existing file

```json
{ "inspect_step_path": "/path/to/part.step" }
```

on `cadforge_generation_capabilities` returns bounding box, volume, holes, bolt-circle patterns and a `suggested_design_spec`. Feed that to `cadforge_generate` with `"reference_step_path"` to check the rebuild matches (`reference_comparison.within_tolerance`).

## 2. Useful `cadforge_generate` switches

| Field | Default | Effect |
| :--- | :---: | :--- |
| `analyze_printability` | `true` | Watertight/manifold check, overhang ratio, support need, estimated PLA grams |
| `include_preview_images` | `false` | Return shaded PNG previews inline (base64) so a multimodal agent can *look* at the result |
| `export_fcstd` | `false` | Also write a colour-coded FreeCAD document |
| `open_in_freecad_gui` | `false` | Launch FreeCAD on the user's desktop (needs FreeCAD installed) |
| `reference_step_path` | none | Compare the result against a reference file |

Outputs land under `CADFORGE_WORKSPACE_ROOT` (default `./.cadforge-workspace`). Paths in responses are relative to it.

## 3. Reading the result

```text
data.status                  GENERATED_AND_VERIFIED  ← the only "good" state
data.verification_summary    which assertions passed/failed
data.printability            watertight, manifold, overhang_ratio, needs_supports, estimated_filament_grams_pla
data.artifacts[]             step / stl / fcstd with relative_path + sha256
data.previews[]              PNG views (isometric, front, top, right)
```

If `printability.manifold` is `false`, say so to the user. It often still prints, but the slicer may need mesh repair.

## 4. FreeCAD tools (optional)

Requires FreeCAD with the **OpenCADBridge** add-on running, and `OPENCAD_BRIDGE_TOKEN` set. Flow: `cadforge_active_document` → `cadforge_list_objects` → `cadforge_inspect_object` / `cadforge_dependencies` / `cadforge_hierarchy`. All are read-only.

## 5. A prompt you can paste into your agent

> You have the `cadforge` MCP server. To make a part: call `cadforge_generation_capabilities` to see recipes; if one fits, start from its `example_design_spec`, otherwise use `csg_parts`. All dimensions are in mm. After every `cadforge_generate`, check `status` and `printability` and tell me honestly what passed, what failed, and anything you changed from my request. Never claim success from the tool merely running.

## 6. Error codes

| Code | Meaning | What to do |
| :--- | :--- | :--- |
| `INVALID_DESIGN` | Schema violation | Read `message`; fix the named field |
| `RECIPE_INFEASIBLE` | Parameters can't produce a valid part | Loosen the numbers |
| `UNSUPPORTED_RECIPE` | No recipe for that `family` | Use `csg_parts` or another recipe |
| `GENERATION_BACKEND_UNAVAILABLE` | Sidecar not found | See [troubleshooting](troubleshooting.md) |
| `HOST_BLOCKED` | Sidecar timed out or was blocked by the OS | See [troubleshooting](troubleshooting.md) |
| `GENERATION_FAILED` | Internal failure | Retry with simpler geometry; file an issue |
