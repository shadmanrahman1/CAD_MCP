# Issue 003 ExecPlan: Reliable Authenticated FreeCAD Bridge Handshake

## Purpose

Create the first real OpenCAD Forge connection milestone: a narrow, authenticated, loopback-only handshake between the local MCP server and a future FreeCAD add-on bridge.

## Current State

- Phase 0 foundation is committed and tagged as `foundation-v0.0.1`.
- The MCP server exposes only `health_check`.
- No FreeCAD operations, file operations, arbitrary Python execution, database, planner, CAD-IR, or dashboard exist.

## Scope

- Add a machine-readable environment diagnostic script.
- Audit two upstream FreeCAD MCP projects without copying code.
- Document bridge architecture in ADR-0002.
- Add strict protocol schemas for versioned request/response envelopes.
- Add a bridge client used by the MCP server.
- Add an MCP tool named `get_connection_status`.
- Add a FreeCAD add-on skeleton with a loopback-only handshake endpoint and explicit Start/Stop commands.
- Add fake bridge tests for success, errors, timeouts, restarts, protocol mismatch, payload limits, wrong token, and 1,000 sequential handshakes.

## Non-Goals

- No CAD modelling tools.
- No arbitrary Python execution.
- No shell execution.
- No filesystem read/write tools.
- No save/export, screenshots, database, graph memory, LLM planner, CAD-IR, or dashboard.
- No copied source code from upstream projects.

## Architecture

```text
Codex/MCP client
    -> STDIO
OpenCAD MCP server
    -> authenticated loopback RPC
FreeCAD addon bridge
    -> cached runtime snapshot collected by FreeCAD GUI command
FreeCAD GUI/main thread
```

The MCP server owns protocol validation and user-facing tool responses. The FreeCAD bridge owns only local handshake/status reporting and future queued FreeCAD calls. Domain modelling logic remains outside the bridge.

## Implementation Steps

1. Add `scripts/diagnose-environment.ps1`.
2. Clone upstream audit targets into `F:\Skill_WORK\CODE\MCP_RESEARCH` only.
3. Write `docs/research/*` audit summaries and comparison.
4. Write `docs/adr/ADR-0002-freecad-bridge-architecture.md`.
5. Add `packages/protocol/opencad_protocol`.
6. Add `packages/freecad_adapter/opencad_freecad_adapter`.
7. Add `apps/mcp_server/opencad_mcp/tools/connection.py` and register `get_connection_status`.
8. Add `apps/freecad_addon/OpenCADBridge` skeleton modules and Start/Stop commands.
9. Add fake bridge test utilities and tests.
10. Update setup documentation.

## Tests

- Schema unit tests.
- Contract tests against a fake bridge.
- Wrong-token, timeout, malformed-response, and protocol-mismatch tests.
- 1,000 sequential fake handshakes.
- Bridge restart and reconnection tests.
- Security regression tests for non-loopback binding, payload limits, unregistered methods, and forbidden arbitrary-code/filesystem method names.

## Failure Cases

- FreeCAD is not installed: diagnostics and MCP status must stay non-fatal and report disconnected.
- Bridge unavailable: return `FREECAD_BRIDGE_UNAVAILABLE`, retryable.
- Wrong token: reject with structured authentication error.
- Protocol mismatch: reject with structured non-retryable protocol error.
- Oversized payload: reject before JSON processing where practical.
- Malformed response: convert to structured disconnected status.
- Bridge stops mid-request: timeout or connection error must not hang.

## Security Impact

- Bind only to `127.0.0.1`.
- Use per-session bearer token and constant-time token comparison.
- Never log the complete token.
- Reject unknown RPC methods.
- Reject oversized requests.
- Keep arbitrary Python, shell, and filesystem operations out of the protocol.

## Documentation

- ADR-0002 captures the bridge decision.
- Research audits document upstream lessons and license considerations.
- README documents diagnostics and manual FreeCAD smoke testing.

## Rollback

Switch back to tag `foundation-v0.0.1` or branch from it. The handshake feature is isolated on `feat/freecad-bridge-handshake`.

## Acceptance Criteria

- `get_connection_status` reports connected data against a fake bridge.
- Disconnected status is structured and retryable.
- Authentication, loopback, protocol versioning, timeouts, request IDs, and payload limits are covered by tests.
- Ruff, format check, Pyright, and pytest pass.
- Manual FreeCAD smoke-test steps are documented.

## Hardening Pass Finding Map

| Review finding | Planned fix | Required regression |
| --- | --- | --- |
| Add-on import/package failure | Build a staged self-contained add-on under `dist/freecad-addon/OpenCADBridge` and bundle only stdlib-compatible `opencad_protocol`; remove FreeCAD-side dependency on `opencad_freecad_adapter`. | Import staged add-on in an isolated Python process with only the staged add-on on `PYTHONPATH`. |
| No bridge start/stop path | Add `OpenCAD_StartBridge` and `OpenCAD_StopBridge` commands with idempotent lifecycle helpers. | Verify commands register against fake FreeCADGui and start/stop against fake FreeCAD/Part modules. |
| Slow client thread pinning | Add request socket timeout, bounded concurrent handlers, daemon handler threads, one-request-per-connection behavior, and cleanup. | Partial request without newline times out and a concurrent burst cleans up. |
| Client total deadline missing | Replace independent read timeouts with one monotonic deadline across connect, send, and read. | Slow-drip fake bridge cannot exceed the total deadline. |
| FreeCAD-free false connected | Require explicit runtime metadata snapshot for successful handshake; default bridge returns runtime-unavailable. | Default bridge without snapshot returns `FREECAD_RUNTIME_UNAVAILABLE`, not connected. |
| Provider exception unstructured | Catch provider exceptions and return sanitized `INTERNAL_ERROR`. | Throwing metadata provider returns structured internal error without stack/token details. |
| Diagnostics hang | Run `FreeCADCmd` probe with bounded timeout and always emit valid JSON. | Fake sleeping FreeCAD command returns `freecad_probe_status: "timeout"`. |
| Narrow host tests | Parameterize unsafe host cases. | Reject `localhost`, wildcard, IPv6, LAN, hostname alias, and blank host. |
| Missing concrete docs | Document staged build, install path, dev token flow, menu commands, stop/restart/wrong-token tests, and redacted evidence. | Documentation references exact command/menu actions. |
| Premature command queue | Remove the unused command queue from this milestone. | Scope guard test confirms no queue/CAD mutation/arbitrary execution method is present. |
