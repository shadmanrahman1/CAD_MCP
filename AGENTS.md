# OpenCAD Forge Working Agreements

## Product Principles
- FreeCAD document state and validated CAD-IR are authoritative.
- Never infer that a CAD feature exists without inspecting the active document.
- Never claim engineering success from tool execution alone.
- Every future mutating CAD operation must support transaction, validation, and rollback.
- Do not expose arbitrary Python in normal user workflows.

## Engineering
- Use strict typed schemas and reject unknown fields.
- Keep MCP transport separate from CAD-domain logic.
- Keep FreeCAD-specific code behind adapter interfaces.
- All dimensions must carry explicit units.
- Never use raw `FaceN` or `EdgeN` labels as stable external identifiers.

## Testing
- Write or update tests before declaring a behavioral change complete.
- Run unit, contract, and affected FreeCAD integration tests.
- Geometry tests must assert properties, not screenshot appearance.
- Add a regression test for every fixed failure.

## Scope
- Do not modify unrelated modules.
- Do not add production dependencies without documenting the reason.
- Update an ADR when architecture changes.
