# Changelog

All notable changes to OpenCAD Forge (`cadforge`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.8.0] - 2026-10-18

### Added
- **Public MCP Generation Tools**: `cadforge_generation_capabilities` and `cadforge_generate` enabling verified parametric B-Rep generation and reverse-engineering.
- **Declarative CSG Engine**: Schema-validated multi-part CSG and pattern compiler (`CsgPartSpec`, `CsgOperationSpec`) supporting primitives (`box`, `cylinder`, `sphere`, `cone`), polygon prisms (`sides`), `hull_wedge`, `linear_pattern`, and `polar_pattern`.
- **Parametric Recipe Catalog (14 recipes)**: Built-in deterministic builders across brackets, mount plates, flanges, pulleys, device stands, enclosures, multi-part assemblies, fans, and cyberdeck housings.
- **Automated DFM & 3D Printability Analysis**: Triangle topology validation, watertightness and 2-manifold edge checks, >45° overhang surface ratio, support requirement indicators, and PLA/ABS filament mass estimation.
- **Multi-Angle Shaded 3D Previews**: Pure-Python orthographic 3D shaded rendering pipeline producing high-resolution PNG previews (isometric, front, top, right) without requiring GPU/display drivers.
- **FreeCAD Native Document Exporter & Desktop GUI Launcher**: Native `.FCStd` document synthesis with per-part RGB colors and interactive desktop launcher with Gesture mouse navigation.
- **Reverse-Engineering Pipeline**: Automated geometric inspection of external STEP/STL/3MF files extracting bounding boxes, volumes, hole topology, bolt-circle patterns, and generating starter parametric `DesignSpec` templates.

### Changed
- Standardized MCP tool naming prefix to `cadforge_*`.
- Enforced strict input schemas with `extra="forbid"` across all public endpoints.
- Isolated CAD generation kernel in an out-of-process sidecar sandbox, preventing arbitrary Python execution.

## [0.1.0] - 2026-04-14

### Initial Alpha Release
- Core MCP server implementation with loopback FreeCAD bridge client.
- FreeCAD add-on `OpenCADBridge` with read-only inspection tools (`cadforge_active_document`, `cadforge_list_objects`, `cadforge_inspect_object`, `cadforge_dependencies`, `cadforge_hierarchy`).
- SHA-256 document state fingerprinting and pre-condition validation.
- 20-check local environment diagnostic doctor (`cadforge doctor`).
