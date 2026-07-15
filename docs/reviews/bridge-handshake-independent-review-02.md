# Bridge Handshake Independent Review 02

Fresh review of the current uncommitted implementation on `feat/freecad-bridge-handshake` against baseline commit `3a740a3`. This review did not use earlier review findings. Focus areas: packaging isolation, lifecycle, deadlines, fail-closed behavior, thread cleanup, secret handling, diagnostics, and test realism.

## Critical Findings

None.

## High Findings

### 1. Staged add-on is not package-import clean

- Severity: High
- Files and lines:
  - `apps/freecad_addon/OpenCADBridge/InitGui.py:10-13`
  - `apps/freecad_addon/OpenCADBridge/commands.py:20-35`
  - `apps/freecad_addon/OpenCADBridge/bridge_server.py:17-27`
  - `scripts/build_freecad_addon.py:25-33`
- Concrete failure scenario: The staged add-on passes when `dist/freecad-addon/OpenCADBridge` itself is on `PYTHONPATH` and `InitGui` is imported as a top-level module. It fails when the parent directory is on `PYTHONPATH` and the add-on is imported as `OpenCADBridge.InitGui`: `bridge_server.py` imports top-level `opencad_protocol`, then fallbacks try top-level `bridge_server` and `commands`, producing `ModuleNotFoundError`. If FreeCAD loads the add-on in package mode, the workbench will not load.
- Evidence: `PYTHONPATH=dist/freecad-addon/OpenCADBridge; import InitGui` passed. `PYTHONPATH=dist/freecad-addon; import OpenCADBridge.InitGui` failed.
- Why current tests missed it: `tests/test_addon_packaging.py:37-40` only tests the top-level import mode with `PYTHONPATH` set directly to the add-on directory.
- Minimal fix: Make staged imports work in both loader modes. Options include adding the staged add-on directory to `sys.path` from `OpenCADBridge/__init__.py`, or making bundled protocol imports package-aware without breaking the top-level FreeCAD loader path.
- Required regression test: In `tests/test_addon_packaging.py`, add a second subprocess with `PYTHONPATH` set to the staged parent directory and `import OpenCADBridge.InitGui`.

### 2. Runtime metadata validation can report connected for malformed versions

- Severity: High
- Files and lines:
  - `apps/freecad_addon/OpenCADBridge/commands.py:68-84`
  - `apps/freecad_addon/OpenCADBridge/bridge_server.py:321-337`
  - `packages/protocol/opencad_protocol/handshake.py:29-41`
- Concrete failure scenario: `FreeCAD.Version()` returning `("", "", "")` produces `freecad_version=".."`, and `Part.OCC_VERSION="unknown"` is accepted. The bridge can then return `status: connected` with malformed or placeholder runtime metadata.
- Evidence: A local probe of `collect_runtime_snapshot(session_id="s", freecad_module=FakeVersionBlank, part_module=FakeOccUnknown)` produced a connected-like `BridgeHandshakeResult` with `freecad_version: ".."` and `occt_version: "unknown"`.
- Why current tests missed it: `tests/test_addon_commands.py:19-28` only uses a happy-path fake FreeCAD and fake Part. There are no tests for blank, whitespace, `"unknown"`, too-short, or malformed version values.
- Minimal fix: Reject blank/whitespace/placeholder version parts and OCCT values before constructing `BridgeHandshakeResult`; apply the same validation in `default_freecad_metadata` or a shared helper.
- Required regression test: Add tests that `collect_runtime_snapshot` rejects blank version tuples, missing version parts, `"unknown"` values, and blank/unknown OCCT values, and that no listener starts after such failures.

### 3. Malformed non-object bridge responses can raise instead of failing closed

- Severity: High
- Files and lines:
  - `packages/freecad_adapter/opencad_freecad_adapter/bridge_client.py:134-137`
  - `packages/freecad_adapter/opencad_freecad_adapter/bridge_client.py:52-73`
- Concrete failure scenario: If a reachable bridge returns valid JSON that is not an object, such as `[]\n`, `json.loads()` succeeds, then `response_payload.get("protocol_version")` raises `AttributeError`. That exception is not caught by `get_connection_status()`, so the MCP tool path can raise instead of returning a structured `FREECAD_BRIDGE_MALFORMED_RESPONSE`.
- Evidence: A local raw socket server returning `b"[]\n"` produced `AttributeError: 'list' object has no attribute 'get'`.
- Why current tests missed it: `tests/test_bridge_contract.py:203-212` covers invalid JSON (`not-json`) but not valid non-object JSON.
- Minimal fix: Check `isinstance(response_payload, dict)` before calling `.get()`, or move the protocol precheck behind `ResponseEnvelope.model_validate()` and catch `ProtocolValidationError`.
- Required regression test: Raw response server returns `b"[]\n"` and `BridgeClient.get_connection_status()` returns disconnected with `FREECAD_BRIDGE_MALFORMED_RESPONSE`.

## Medium Findings

### 1. Busy bridge responses are masked as request-id mismatches

- Severity: Medium
- Files and lines:
  - `apps/freecad_addon/OpenCADBridge/bridge_server.py:108-121`
  - `packages/freecad_adapter/opencad_freecad_adapter/bridge_client.py:77-91`
- Concrete failure scenario: When handler capacity is exhausted, the server returns `BRIDGE_BUSY` before reading a request, with `request_id="unknown"`. The client checks request ID equality before handling `response.ok is False`, so a real busy bridge is reported as `REQUEST_ID_MISMATCH` instead of `BRIDGE_BUSY`.
- Evidence: A local saturated-server probe returned a `BRIDGE_BUSY` response with `request_id: "unknown"`.
- Why current tests missed it: `tests/test_bridge_contract.py:461-469` sends a concurrency burst but does not force saturation or assert the busy error through `BridgeClient`.
- Minimal fix: For structured error responses that cannot know the request ID, handle `not response.ok` before request-id mismatch, or make the busy path read enough of the request to preserve the request ID without consuming a handler slot.
- Required regression test: Configure `max_concurrent_clients=1`, hold one partial request open, call `BridgeClient.get_connection_status()`, and assert `BRIDGE_BUSY`.

### 2. No automatic bridge cleanup hook for FreeCAD shutdown or add-on reload

- Severity: Medium
- Files and lines:
  - `apps/freecad_addon/OpenCADBridge/commands.py:38`
  - `apps/freecad_addon/OpenCADBridge/commands.py:87-132`
  - `apps/freecad_addon/OpenCADBridge/InitGui.py:37-45`
- Concrete failure scenario: The only cleanup path is the explicit Stop command. On add-on reload, the old module can retain a running `_SERVER` thread while the new module has `_SERVER=None`; a subsequent Start can fail to bind or leave a hidden listener. On FreeCAD process exit the OS should close sockets, but there is no add-on-level shutdown hook to stop the listener cleanly.
- Why current tests missed it: Tests call `commands.stop_bridge()` in teardown and do not simulate module reload, workbench unload, FreeCAD close, or stop during an active request.
- Minimal fix: Register a lightweight `atexit` cleanup and make reload/start paths detect an already-bound bridge more explicitly. Do not add a new framework.
- Required regression test: Start the bridge, simulate a module cleanup/reload path, then assert the port is closed or a repeated start/stop sequence cannot leave the old listener alive.

### 3. Generated dist tracking policy is internally inconsistent

- Severity: Medium
- Files and lines:
  - `.gitignore:16-20`
  - `dist/.gitignore:1`
  - `scripts/build_freecad_addon.py:25-33`
- Concrete failure scenario: Root `.gitignore` attempts to keep `dist/freecad-addon/.gitkeep` visible, but current `dist/.gitignore` contains `*` and ignores the whole tree, including `.gitkeep`. `git check-ignore -v dist/freecad-addon/.gitkeep` reports `dist/.gitignore:1:*`.
- Why current tests missed it: Packaging tests validate copied files on disk, not repository tracking or ignore behavior.
- Minimal fix: Decide policy. If `dist` is disposable, remove the root `.gitignore` negation and `.gitkeep` expectation. If the placeholder should be tracked, remove or adjust `dist/.gitignore`.
- Required regression test: A simple script or documentation check is enough: `git check-ignore -v dist/freecad-addon/.gitkeep` should match the intended policy.

### 4. Diagnostics can exit without JSON for invalid timeout environment values

- Severity: Medium
- Files and lines:
  - `scripts/diagnose-environment.ps1:70-73`
- Concrete failure scenario: If `OPENCAD_FREECAD_PROBE_TIMEOUT_SECONDS=abc`, `[int]$env:OPENCAD_FREECAD_PROBE_TIMEOUT_SECONDS` throws under `$ErrorActionPreference = "Stop"`, and the script terminates before emitting the promised machine-readable JSON.
- Why current tests missed it: `tests/test_diagnostics.py:13-38` only covers a valid numeric timeout and sleeping fake command.
- Minimal fix: Parse timeout with `TryParse`; on invalid values, fall back to the default or return JSON with a diagnostic status.
- Required regression test: Run the diagnostics script with `OPENCAD_FREECAD_PROBE_TIMEOUT_SECONDS=abc` and assert exit code 0 plus valid JSON.

### 5. Protocol response validation accepts `ok: true` with an empty error object

- Severity: Medium
- Files and lines:
  - `packages/protocol/opencad_protocol/envelope.py:91-107`
- Concrete failure scenario: `ResponseEnvelope.model_validate({"ok": true, "result": {...}, "error": {}})` treats the empty error object as falsy and normalizes it to `None`, so a response that contains both success and error fields is accepted.
- Evidence: A local probe returned a successful model dump with `"error": None` for an input payload that included `"error": {}`.
- Why current tests missed it: `tests/test_protocol_schemas.py` checks missing protocol version and error unknown fields, but not ok/error mutual exclusion with empty objects.
- Minimal fix: Distinguish `error_payload is not None` from truthiness; validate even empty objects and reject any non-null error on success.
- Required regression test: Assert `ResponseEnvelope.model_validate` rejects `ok=True` with `error={}` and rejects `ok=False` with `error={}` as malformed.

### 6. Whitespace-only protocol and metadata strings are accepted

- Severity: Medium
- Files and lines:
  - `packages/protocol/opencad_protocol/validation.py:27-41`
  - `packages/protocol/opencad_protocol/validation.py:74-83`
  - `packages/protocol/opencad_protocol/envelope.py:50-53`
  - `packages/protocol/opencad_protocol/handshake.py:60-66`
- Concrete failure scenario: Required strings are checked with `len(value)`, not `value.strip()`. Values such as `"   "` can be accepted as request IDs, response request IDs, session tokens at the schema layer, handshake metadata, session IDs, or capabilities.
- Why current tests missed it: Existing schema tests only use empty strings, not whitespace-only strings.
- Minimal fix: Treat whitespace-only strings as blank in `require_string()` and `require_string_tuple()`, with explicit exceptions only if a future field truly permits whitespace.
- Required regression test: Assert whitespace-only `request_id`, `session_token`, `freecad_version`, `occt_version`, `session_id`, and capability entries are rejected.

### 7. Invalid protocol precheck can fail while building the error response

- Severity: Medium
- Files and lines:
  - `apps/freecad_addon/OpenCADBridge/bridge_server.py:155-171`
  - `packages/protocol/opencad_protocol/envelope.py:78-89`
- Concrete failure scenario: For unsupported `protocol_version`, the handler extracts `request_id` before validating the envelope and passes `str(request_id or "unknown")` into `_write_error()`. If the request ID is over 128 characters, constructing the `ResponseEnvelope` for the error raises `ProtocolValidationError`, so the server can close without returning structured `INVALID_PROTOCOL_VERSION`.
- Why current tests missed it: `tests/test_bridge_contract.py:330-338` uses a normal request ID for protocol mismatch.
- Minimal fix: Sanitize the pre-validation request ID with the same max-length/type checks, falling back to `"unknown"` when invalid.
- Required regression test: Unsupported protocol version plus `request_id="x"*129` returns structured `INVALID_PROTOCOL_VERSION` with a safe request ID.

### 8. Diagnostics timeout cleanup may leave or misclassify child processes

- Severity: Medium
- Files and lines:
  - `scripts/diagnose-environment.ps1:108-131`
- Concrete failure scenario: The script redirects stdout/stderr but waits for process exit before draining either stream. A noisy `FreeCADCmd` can block on a full stderr pipe and be reported as timeout. On timeout, `Kill()` is called but there is no `WaitForExit()` after the kill and no process-tree kill, so a child process can remain briefly or indefinitely if FreeCADCmd spawned descendants.
- Why current tests missed it: The fake command sleeps and writes no large output or child process.
- Minimal fix: Drain streams asynchronously or redirect to temp files, then after kill call `WaitForExit()` with a short bound. If PowerShell/runtime supports it, kill the process tree; otherwise document the limitation.
- Required regression test: Fake `FreeCADCmd` that writes substantial stderr and another that spawns a child, then assert JSON is returned and no fake child remains.

### 9. Diagnostics reports candidate discovery as FreeCAD detection

- Severity: Medium
- Files and lines:
  - `scripts/diagnose-environment.ps1:179-198`
- Concrete failure scenario: Any `FreeCADCmd*` executable name found on `PATH` or in a searched install directory sets `freecad_detected=true`, even if the probe later fails or emits non-FreeCAD output. A bogus `FreeCADCmd.cmd` first on `PATH` can therefore produce `freecad_detected=true` with `freecad_probe_status="error"`.
- Why current tests missed it: `tests/test_diagnostics.py:9-38` uses a fake sleeping command and expects `freecad_detected=true` for timeout; it does not distinguish candidate found from validated FreeCAD runtime.
- Minimal fix: Either rename the field to `freecad_candidate_found`, or keep `freecad_detected` false unless the probe returns valid FreeCAD metadata and add a separate candidate/path field.
- Required regression test: Fake `FreeCADCmd.cmd` that exits 0 with non-JSON output; assert the JSON distinguishes candidate discovery from validated FreeCAD detection.

## Low Findings

### 1. Development token lifetime is shell-session scoped, not bridge-start scoped

- Severity: Low
- Files and lines:
  - `scripts/start-freecad-dev.ps1:51-66`
  - `apps/freecad_addon/OpenCADBridge/commands.py:97-120`
- Concrete failure scenario: Stop/Start in the same PowerShell environment reuses the same token, so a stale MCP process from before Stop can authenticate after restart.
- Why current tests missed it: Tests intentionally reuse tokens for restart coverage.
- Minimal fix: Document that current authentication is a development/session bearer token, not production-grade rotation. If stricter per-start rotation is desired later, add a token exchange or explicit regeneration workflow.
- Required regression test: Not required before smoke test unless per-start rotation becomes a stated requirement.

### 2. Busy response is written from the accept path without explicitly setting a timeout

- Severity: Low
- Files and lines:
  - `apps/freecad_addon/OpenCADBridge/bridge_server.py:83-121`
- Concrete failure scenario: When all handler slots are occupied, `_write_busy_response` runs before handler setup and does not set a socket timeout. A pathological client with a blocked receive window could delay the accept loop while the server tries to send the busy response.
- Why current tests missed it: `test_concurrent_handshake_burst_cleans_up` exercises successful concurrency, not saturated slots with non-reading clients.
- Minimal fix: Set a short timeout before writing the busy response, or close immediately when saturated.
- Required regression test: Configure `max_concurrent_clients=1`, hold one partial client open, then connect additional clients and assert the accept loop remains responsive.

### 3. Public server stop is not idempotent before start

- Severity: Low
- Files and lines:
  - `apps/freecad_addon/OpenCADBridge/bridge_server.py:303-314`
  - `apps/freecad_addon/OpenCADBridge/commands.py:124-132`
- Concrete failure scenario: `commands.stop_bridge()` is idempotent because it checks `_SERVER`, but `OpenCADBridgeServer.stop()` itself calls `shutdown()` unconditionally. Direct users or tests that construct a server and call `stop()` before `start()` can block or fail.
- Why current tests missed it: Tests only stop servers after start, or use the command wrapper.
- Minimal fix: Track started state in `OpenCADBridgeServer` and return immediately if not started.
- Required regression test: Construct `OpenCADBridgeServer(config)` and call `stop()` before `start()`.

### 4. Failed responses may carry result data

- Severity: Low
- Files and lines:
  - `packages/protocol/opencad_protocol/envelope.py:78-89`
- Concrete failure scenario: `ResponseEnvelope` rejects success-with-error and failure-without-error, but still allows `ok=False` with non-null `result`. That weakens the error contract and could accidentally carry diagnostic or sensitive data in failed responses.
- Why current tests missed it: There is no schema test for `ok=False` plus `result`.
- Minimal fix: Reject non-null `result` when `ok` is false.
- Required regression test: Assert `ResponseEnvelope.model_validate` rejects failed responses with any result object.

### 5. FreeCAD GUI launch helper accepts any existing path

- Severity: Low
- Files and lines:
  - `scripts/start-freecad-dev.ps1:11-14`
  - `scripts/start-freecad-dev.ps1:56-61`
- Concrete failure scenario: `-FreeCadPath` only checks `Test-Path`, so a directory or wrong file can be passed through to `Start-Process`, producing a confusing launch failure rather than an explicit "not FreeCAD.exe" error.
- Why current tests missed it: There are no tests for the launch helper.
- Minimal fix: Require `-FreeCadPath` to resolve to a leaf file named `FreeCAD.exe`, or at least a file path rather than a directory.
- Required regression test: Invoke the helper with a temp directory and a `.txt` file path and assert it rejects before `Start-Process`.

## Real-FreeCAD-Only Validation Risks

- Real loader mode: FreeCAD must confirm whether it imports `InitGui.py` top-level from the add-on root or as `OpenCADBridge.InitGui`.
- `Workbench` global availability and command resource expectations need GUI validation.
- Duplicate `Initialize()` behavior and whether `FreeCADGui.addCommand`/`appendMenu` duplicate entries need GUI validation.
- Actual `FreeCAD.Version()` shape and `Part.OCC_VERSION` value need capture from real FreeCAD.
- FreeCAD console output must be checked for token leakage during Start, Stop, duplicate Start, failures, and close.
- FreeCAD close/reopen must verify the listener is gone after close and usable after reopen.
- Start helper environment inheritance through `Start-Process` must be validated with the real GUI process and MCP process.

## Missing Tests Before Smoke Test

1. Staged package import test: `PYTHONPATH=dist/freecad-addon; import OpenCADBridge.InitGui`.
2. Runtime metadata fail-closed tests for blank, whitespace, `"unknown"`, malformed, and missing FreeCAD/OCCT versions.
3. Malformed non-object response test: raw bridge returns `[]\n` and client returns structured malformed response.
4. Saturated-handler test: held partial client causes `BridgeClient` to surface `BRIDGE_BUSY`, not `REQUEST_ID_MISMATCH`.
5. Protocol mutual-exclusion tests for `ok=True` with `error={}`, `ok=False` with malformed/empty error, and `ok=False` with non-null `result`.
6. Diagnostics invalid timeout env test that still requires valid JSON when a FreeCADCmd candidate is present.
7. Stop/reload cleanup test that starts a bridge, simulates cleanup, and confirms the port/listener is not left stale.
8. Saturated accept-loop test with a held partial client and a busy client that does not read.

## Scope-Creep Assessment

The implementation remains within the intended milestone scope: authenticated local handshake, runtime metadata, Start/Stop lifecycle, staged distribution, diagnostics, and reliability/security tests. I found no exposed arbitrary Python execution, shell RPC, general filesystem RPC, CAD mutation, database, graph memory, dashboard, or read-only document inspection tools. The protocol deny-list and research documents mention forbidden capabilities, but they are not exposed as runtime tools.

## Release Recommendation

FIX BEFORE SMOKE TEST

Rationale: There are no critical architectural blockers, but the package-import failure, malformed metadata acceptance, and malformed non-object response handling are concrete High findings that should be fixed before spending time on a real FreeCAD GUI smoke test. The diagnostics, lifecycle, and protocol-shape issues are smaller but cheap to tighten while still in this bounded hardening phase.
