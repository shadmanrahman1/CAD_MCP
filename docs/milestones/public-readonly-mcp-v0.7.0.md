# Public Read-Only MCP Surface v0.7.0

Milestone 006F turns the frozen 006B-006E inspection operations into exactly five public,
bounded MCP tools. It does not alter any frozen FreeCAD add-on method or protocol schema.

## Implementation

- Strict Pydantic public input, data, result, capability, health, and error contracts.
- Exact MCP discovery with read-only, non-destructive, idempotent, closed-world annotations.
- Raw-argument public dispatch so unknown fields produce a sanitized structured
  `INVALID_REQUEST` instead of being silently ignored or echoed by SDK diagnostics.
- Typed bridge client methods for handshake, dispatcher probe, active document, object listing,
  and direct dependency graph only.
- One total 2-second connection/read deadline, 65,536-byte bridge response limit, duplicate JSON
  key rejection, protocol and request-ID matching, and deterministic socket cleanup.
- HMAC-authenticated, document/session/fingerprint-bound pagination over the frozen 500-object
  prefix.
- Direct depth-one `OutList` dependency semantics with exact node/edge omissions.
- Public 65,536-byte result enforcement and sanitized error translation.
- Product version 0.7.0 with the existing wheel, sdist, and `opencad-mcp` entry point.

## Explicit exclusions

Arbitrary Python, arbitrary property access, generic RPC, mutation, transactions, recompute,
open/save, import/export, semantic hierarchy (006H), state preconditions (006I), transaction
kernel (007A), setup doctor/installer (006F.1), CAD Skills, Viewer, and artifact import remain
unavailable.

## Acceptance

The release acceptance matrix and exact commands are maintained in
`tests/evidence/public-readonly-mcp/automated-test-report.md` and
`tests/evidence/public-readonly-mcp/manual-test-report.md`. Real FreeCAD 1.1.1, the authenticated
bridge, both document states, pagination, graph inspection, mutation rejection, state invariance,
actual Codex use, and cleanup passed. The installed Claude launcher has a precisely documented
external missing-module blocker; no Claude pass is claimed. The final artifact manifest is
generated beside the post-commit wheel and sdist and summarized by
`docs/releases/006f-artifact-manifest.md`.
