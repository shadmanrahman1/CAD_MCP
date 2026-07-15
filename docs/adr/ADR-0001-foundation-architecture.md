# ADR-0001: Foundation Architecture

## Status

Accepted

## Context

OpenCAD Forge needs a foundation that can evolve toward verified CAD automation without starting from unsafe, arbitrary FreeCAD Python execution.

## Decision

- Use Python 3.11 managed by `uv`.
- Keep the MCP server in `apps/mcp_server`.
- Keep future FreeCAD add-on work in `apps/freecad_addon`.
- Keep CAD-IR, validation, and state packages separate.
- Expose only a FreeCAD-independent `health_check` MCP tool in Phase 0.
- Use strict Pydantic schemas with unknown-field rejection.
- Keep caches and the virtual environment under the repository root for repeatable local setup.

## Consequences

- Phase 0 is intentionally boring and verifiable.
- FreeCAD integration can be added later behind adapter and protocol boundaries.
- The first tests validate server metadata and schema strictness before CAD mutation exists.
