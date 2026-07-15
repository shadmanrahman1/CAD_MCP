# Bridge Handshake Focused Review 03

Branch: `feat/freecad-bridge-handshake`
Baseline: `3a740a3` / `foundation-v0.0.1`
Scope: third focused static review of changed risk surfaces only.

Static review did not install or launch FreeCAD. The only extra live checks performed were local source inspection, staged-source hash comparison, scope scan, diagnostics tests, and a temporary fake `FreeCADCmd.cmd` probe.

## Critical Findings

None.

## High Findings

None.

## Medium Findings

### Diagnostics marks placeholder runtime versions as successful FreeCAD detection

Severity: Medium

File and lines:

- `scripts/diagnose-environment.ps1:167-170`
- `scripts/diagnose-environment.ps1:208-214`
- Missing coverage in `tests/test_diagnostics.py:43-80`

Concrete failure scenario:

If `FreeCADCmd` exits 0 and prints syntactically valid JSON with placeholder or malformed-but-nonempty version metadata, diagnostics accepts the JSON as `status = "ok"` and sets `freecad_detected = true` solely because the three fields are present and truthy.

Reproduced with a temporary fake `FreeCADCmd.cmd` emitting:

```json
{"freecad_python_version":"3.11.15","freecad_version":"unknown","occt_version":"unknown"}
```

Observed diagnostic summary:

```json
{"freecad_candidate_found":true,"freecad_detected":true,"freecad_probe_status":"ok","freecad_version":"unknown","occt_version":"unknown"}
```

Why current tests missed it:

`test_diagnostics_freecad_probe_success_returns_validated_json` only covers well-formed numeric versions. `test_diagnostics_malformed_probe_output_returns_json` covers non-JSON text. There is no test for valid JSON with invalid semantic metadata, such as `"unknown"`, blank strings, `"1.beta.2"`, missing fields, wrong types, or placeholder OCCT values.

Minimal fix:

Validate diagnostic metadata before setting `freecad_probe_status = "ok"` or `freecad_detected = true`. The check should mirror the bridge handshake rules enough to reject absent, blank, placeholder, wrong-type, and malformed version strings. A lightweight PowerShell helper is sufficient; it does not need to import the Python protocol package.

Required regression test:

Add a diagnostics test whose fake `FreeCADCmd.cmd` returns valid JSON with invalid semantic metadata, for example `"freecad_version":"unknown"` and `"occt_version":"unknown"`. Assert:

- `freecad_candidate_found is True`
- `freecad_detected is False`
- `freecad_probe_status` is `"error"` or another explicit invalid-metadata status
- exposed version fields are `null` or clearly not treated as validated metadata

Smoke-test impact:

The bridge command/server/client path is stricter and should not report MCP `status: connected` for this metadata, but diagnostics is the pre-smoke detector. It should not overstate FreeCAD readiness before the real GUI smoke test.

## Low Findings

### Package bootstrap permanently prepends the add-on package directory to `sys.path`

Severity: Low

File and lines:

- `apps/freecad_addon/OpenCADBridge/__init__.py:8-10`

Concrete failure scenario:

Importing `OpenCADBridge` permanently inserts the package directory at `sys.path[0]`. This makes bundled top-level imports such as `opencad_protocol` work in package mode, but it also leaves the add-on directory globally preferred for later imports in the FreeCAD interpreter. In a long-running FreeCAD session with another top-level module name collision, this can shadow another package after the bridge add-on loads.

Why current tests missed it:

The staged import tests correctly prove clean package imports and top-level entry imports, but they intentionally rely on this path bootstrap and do not assert whether the global path is restored, appended instead of prepended, or limited to the bridge import window.

Minimal fix:

Defer until after real FreeCAD smoke unless it causes a real collision. If needed, narrow the bootstrap to avoid duplicate insertions and document that the bundled protocol package is intentionally exposed as a top-level module for FreeCAD loader compatibility.

Required regression test:

In a fresh subprocess, import `OpenCADBridge.InitGui`, reload it, and assert the package directory appears at most once in `sys.path` and no repository package paths are introduced.

### Duplicate capability names are accepted by protocol validation

Severity: Low

File and lines:

- `packages/protocol/opencad_protocol/validation.py:110-121`
- Flow into `packages/protocol/opencad_protocol/handshake.py:31-47`

Concrete failure scenario:

A response containing `capabilities=["health","health"]` passes validation and can be reported as connected. This is not dangerous for the current hardcoded runtime snapshot, but it weakens the "structurally invalid" fail-closed rule for future capability expansion.

Why current tests missed it:

Tests cover invalid metadata and malformed capability names, but not duplicate capability entries.

Minimal fix:

Reject duplicate cleaned capability names in `clean_capabilities`.

Required regression test:

Add a protocol schema test that `BridgeHandshakeResult(..., capabilities=("health", "health"))` raises `ProtocolValidationError`, plus a client/server malformed-success test if desired.

## Real-FreeCAD-Only Validation Risks

Loader/menu/workbench risks:

- Package-style import and top-level staged imports are covered by clean subprocess tests, and staged files hash-match source files.
- Real FreeCAD still needs to prove its exact add-on loader semantics for `Init.py`, `InitGui.py`, `Workbench` inheritance, menu/toolbar placement, and command visibility.
- The package-local `sys.path` bootstrap is likely necessary for the bundled top-level protocol imports, but only real FreeCAD can confirm it does not collide with another installed `OpenCADBridge` or stale modules from a prior session.

Runtime version API risks:

- Command/server/client metadata validation is fail-closed for blanks, placeholders, malformed versions, wrong types, unsupported protocol version, invalid session ID, and malformed capability names.
- Real FreeCAD must confirm `FreeCAD.Version()` and `Part.OCC_VERSION` produce strings compatible with the current version regex. The command constructs FreeCAD version from the first three tuple parts, so normal numeric versions should pass.
- Diagnostics currently over-accepts valid JSON with placeholder versions; fix before using diagnostics as the smoke-test readiness signal.

GUI shutdown/reload risks:

- Sequence A, D, E, and F have static coverage or direct cleanup paths: Stop clears singleton state, active sockets close, atexit calls `stop_bridge`, and workbench initialization is idempotent per instance.
- Sequence C is improved by the `builtins` singleton, so reload-like module globals should not orphan the running server.
- Sequence G is still only best-effort statically. FreeCAD command activation is expected to be GUI-thread serialized, but concurrent threaded direct calls to `start_bridge_from_environment` are not locked.
- Repeated module imports can register multiple `atexit` callbacks. Because they all resolve the shared `builtins` singleton, this should degrade to one stop plus no-op stops, but real shutdown behavior remains a GUI/runtime validation item.

Environment inheritance risks:

- The bridge still depends on `OPENCAD_BRIDGE_TOKEN`, `OPENCAD_BRIDGE_HOST`, and `OPENCAD_BRIDGE_PORT` being present in the FreeCAD process environment.
- Host binding is restricted to `127.0.0.1`; invalid host env is rejected.
- Tests avoid repository and editable package contamination in staged import subprocesses. Real FreeCAD must still verify the add-on loads when the repo and project virtualenv are absent.

Console/token leakage risks:

- Start/Stop messages do not print the session token.
- Provider exceptions are converted to structured internal errors without leaking exception text to the client.
- Diagnostics does not print environment-variable values beyond normal path/version metadata observed in its JSON result.

## Minimal Missing Tests Before Smoke Test

Required before real FreeCAD smoke:

- Add the diagnostics regression for valid JSON with invalid semantic version metadata, especially placeholder values like `"unknown"` and malformed version strings.

Not required before smoke, but reasonable post-smoke hardening:

- Duplicate capability rejection.
- `sys.path` duplicate/persistence assertion after staged reload.
- Concurrent direct `start_bridge_from_environment` calls if the command is ever callable off the GUI thread.
- Diagnostics descendant-process cleanup assertion if the supported PowerShell baseline includes environments where `Kill($true)` is unavailable.

## Scope-Creep Assessment

No scope creep found in runtime implementation.

The implementation still exposes only:

- local authenticated handshake;
- runtime metadata;
- Start/Stop lifecycle;
- staged add-on distribution;
- diagnostics;
- security and reliability behavior.

The scope scan did not find new runtime CAD mutations, arbitrary Python RPC, shell RPC, general filesystem RPC, database, graph memory, dashboard, HTTP service, CAD-IR, or generalized unused framework code. Hits for subprocess are limited to tests and local diagnostic/build scripts.

## Release Recommendation

`FIX BEFORE SMOKE TEST`

Reason: the bridge runtime path is close enough for real FreeCAD validation, but diagnostics can currently report `freecad_detected: true` for placeholder/malformed version metadata. Since diagnostics is the pre-smoke readiness gate, fix that one Medium issue and add its regression test before launching real FreeCAD.
