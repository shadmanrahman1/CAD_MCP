# 006F Real FreeCAD Public MCP Runbook

This runbook is release-blocking. It uses FreeCAD 1.1.1 and a disposable document under the
ignored repository `.cache/006f-runtime` directory. Never use a production CAD document.

## Preconditions

1. All automated gates and source-package tests pass.
2. Installed `OpenCADBridge` matches the frozen 006E add-on source.
3. Use port `9787`, not the obsolete `8765` note.
4. Generate a cryptographically random token in memory; never print or retain it.
5. Launch `G:\FREECAD\bin\FreeCAD.exe` with no document.
6. Human action: select the OpenCADBridge workbench and click **Start Bridge** once.

## Phase A: no active document

Run the MCP protocol harness with the token inherited only through process environment. Record:

- exact five-tool discovery;
- layered health with the bridge/dispatcher healthy and active document unavailable;
- capabilities;
- `NO_ACTIVE_DOCUMENT` for document, listing, and dependencies;
- wrong-token authentication represented as `BRIDGE_AUTHENTICATION_FAILED`;
- a command/mutation field represented as `INVALID_REQUEST` without echo.

## Phase B: disposable active document

Open the generated `006f-public-smoke.FCStd` in the existing GUI. It contains at least three
disposable objects and direct dependencies. Capture a passive state snapshot using the public
active-document, listing, and dependency tools. Exercise object listing with `limit=2` and the
returned cursor. Repeat every public call, then compare:

- document ref, safe name/label, object count, dirty state, recompute status;
- ordered object refs, names, labels, types, and visibility;
- ordered direct dependency nodes and edges;
- no new, deleted, renamed, or visibility-changed object;
- FreeCAD remains responsive.

Snapshot IDs and request metadata may change because each inspection is a fresh observation;
those fields are excluded from passive invariance comparison.

## Cleanup

Stop the bridge through the workbench, close only the disposable document without saving changes,
close the launched FreeCAD process, unset bridge environment variables, remove `.codex-runtime`
controllers/logs if any, and verify no listener or launched process remains. Evidence must redact
tokens and user-specific paths.

Evidence locations:

- `tests/evidence/public-readonly-mcp/environment.json`
- `tests/evidence/public-readonly-mcp/no-active-document.json`
- `tests/evidence/public-readonly-mcp/active-document.json`
- `tests/evidence/public-readonly-mcp/non-mutation-before.json`
- `tests/evidence/public-readonly-mcp/non-mutation-after.json`
- `tests/evidence/public-readonly-mcp/manual-test-report.md`
