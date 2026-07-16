# 006A Main-thread Dispatcher Review 01

Review target: current uncommitted implementation on
`feat/006a-main-thread-dispatcher`.

Review baseline:

- Bridge handshake frozen at `6011dc5`
- Bridge tag: `bridge-handshake-v0.1.0`
- Issue 006 ExecPlan committed at `7eb8bb8`
- Scope reviewed: 006A dispatcher only
- FreeCAD was not launched
- Files were not modified except this review document

## Critical Findings

None.

## High Findings

### H1 - Malformed `dispatcher.probe` params are validated on the GUI thread

Severity: High

Exact lines:

- `apps/freecad_addon/OpenCADBridge/bridge_server.py:367-375`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:361-367`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:377-379`

Concrete failure scenario:

A bridge client sends a valid envelope for `dispatcher.probe` with malformed
params, for example `{"unexpected": "field"}`. The socket handler does not
validate the probe request shape before queueing. The request is emitted to the
Qt dispatcher, reaches the GUI-thread slot, and only then
`DispatcherProbeRequest.model_validate()` rejects it. The dispatcher catches that
as a generic operation exception and returns `GUI_THREAD_EXECUTION_FAILED`.

Why tests missed it:

- `tests/test_protocol_schemas.py:177-179` tests direct schema rejection only.
- `tests/test_dispatcher.py:201-215` tests unknown operation rejection before
  enqueue, but not malformed params for a known operation.
- No test asserts that malformed probe params fail before `runtime.emit()`.

Minimal fix:

Add per-operation request schema validation before `dispatcher.submit()` for
`dispatcher.probe`, or add a registry entry that includes a pre-dispatch schema
validator. Malformed params should return `INVALID_REQUEST` without waking the
GUI dispatcher.

Required regression test:

Send `dispatcher.probe` with an extra params field through the bridge and assert:

- response error is `INVALID_REQUEST`;
- `runtime.emit_count == 0` or equivalent proof that no GUI dispatch occurred;
- no `GUI_THREAD_EXECUTION_FAILED` is returned for client shape errors.

### H2 - Executing-request cancellation is not distinguished from pre-execution cancellation

Severity: High

Exact lines:

- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:106-112`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:134-142`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:215-242`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:361-375`

Concrete failure scenario:

A request reaches `EXECUTING` on the GUI thread. `stop()` runs while the
operation is still executing. The dispatcher calls `completion.cancel()` for all
pending completions, including the executing one. The caller receives
`DISPATCHER_CANCELLED`, but the GUI operation was not prevented; only its result
was abandoned. For the 006A probe this is safe, but the state and error do not
make that distinction explicit.

Why tests missed it:

- `tests/test_dispatcher.py:258-270` covers cancellation while queued only.
- There is no long-running operation test that enters `EXECUTING`, stops the
  dispatcher, then proves the late result is discarded with honest state.

Minimal fix:

Differentiate queued cancellation from in-flight result abandonment. For example:

- queued request: `DISPATCHER_CANCELLED`;
- executing request after shutdown/timeout: `DISPATCHER_CANCELLED` with a
  message that says the result was abandoned after execution started, or a
  distinct internal terminal state such as `cancelled_after_start`.

Document that 006A supports result abandonment, not true interruption.

Required regression test:

Register a blocking fake operation, wait until it enters `EXECUTING`, call
`dispatcher.stop()`, release the operation, and assert:

- caller is woken within the deadline;
- state history includes `queued -> executing -> ...`;
- late success is not delivered;
- error/message does not imply the operation was prevented.

### H3 - A stopped dispatcher instance can be restarted with a closed Qt runtime

Severity: High

Exact lines:

- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:208-213`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:215-242`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:450-455`

Concrete failure scenario:

`dispatcher.stop()` closes the runtime by disconnecting the Qt signal and calling
`deleteLater()` on the dispatch object, but it leaves `_runtime` attached.
Calling `dispatcher.start()` afterward sets `_started=True` and `_stopping=False`
against that closed runtime. A later `submit()` can attempt to emit through a
disconnected or deleted QObject, leading to timeout or unavailable behavior that
looks like a live dispatcher.

The command lifecycle creates a new dispatcher on bridge restart, so this is not
the normal path, but the dispatcher class itself violates the requested
start/stop/restart semantics.

Why tests missed it:

- `tests/test_dispatcher.py:311-319` calls `start()` before `stop()`, then stops
  twice. It does not call `start()` after `stop()`.

Minimal fix:

Make `stop()` terminal for a dispatcher instance and have `start()` after stop
raise a clear `RuntimeError`, or require a fresh `DispatcherRuntime` attachment
before restart. The bridge command lifecycle can continue creating a new
dispatcher per Start Bridge.

Required regression test:

Call `dispatcher.stop()`, then `dispatcher.start()`, then `submit()`. Assert
either:

- `start()` raises a clear terminal-state error; or
- a fresh runtime is required and old closed runtime is not reused.

## Medium Findings

### M1 - Probe success accepts placeholder version metadata

Severity: Medium

Exact lines:

- `packages/protocol/opencad_protocol/dispatcher.py:56-59`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:442-448`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:469-485`

Concrete failure scenario:

If `FreeCAD.Version()` fails, `PySide.__version__` is missing, or Qt version
lookup fails, the probe can still return `dispatcher_status="ready"` with
`"unavailable"` version metadata. The schema only requires nonblank strings, so
placeholder values are accepted as a successful probe.

Why tests missed it:

Tests only exercise happy-path hardcoded versions in
`tests/test_dispatcher.py:52-58` and `tests/test_protocol_schemas.py:182-199`.

Minimal fix:

Either reject placeholder version values in `DispatcherProbeResult`, or add
explicit nullable fields plus a `metadata_complete` flag. For real GUI smoke,
prefer rejecting placeholder FreeCAD/PySide/Qt metadata so readiness is not
overstated.

Required regression test:

Fake metadata returning `"unavailable"` for each version field and assert the
probe fails or reports metadata incompleteness explicitly.

### M2 - Queue capacity does not include the executing request, and duplicate request ID policy is implicit

Severity: Medium

Exact lines:

- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:272-291`
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:329-375`

Concrete failure scenario:

With capacity `1`, a long-running operation is popped from `_queue` and enters
`EXECUTING`. The queue length becomes `0`, so another request can enqueue. The
implementation bounds queued work, not total in-flight work. Also, duplicate
external `request_id` values are allowed because correlation uses generated
`dispatch_id`. That can be acceptable because each bridge connection receives
its own response, but the policy is not documented or tested.

Why tests missed it:

- `tests/test_dispatcher.py:218-235` tests capacity while the first request is
  queued, not while one request is executing.
- There are no duplicate request ID tests.

Minimal fix:

Document whether capacity means queued-only or queued-plus-executing. If the
limit is meant to bound all pending work, check `len(_pending)`. Document that
duplicate external request IDs are allowed per connection, or reject duplicates
while live.

Required regression test:

Add tests for:

- capacity with one executing request;
- duplicate request ID while first is queued;
- duplicate request ID after first completes.

### M3 - Stop order leaves a listener window after dispatcher shutdown begins

Severity: Medium

Exact lines:

- `apps/freecad_addon/OpenCADBridge/commands.py:170-174`
- `apps/freecad_addon/OpenCADBridge/bridge_server.py:475-486`

Concrete failure scenario:

`stop_bridge()` clears the global dispatcher, stops the dispatcher, then stops
the socket server. During that short window the server object still exists and
may accept a request whose dispatcher reference is stopped. The likely outcome
is a structured shutdown/unavailable error, not a deadlock, but the lifecycle is
inverted relative to the safer model: stop accepting new socket work first, then
cancel/stop dispatcher work.

Why tests missed it:

No test races a `dispatcher.probe` request against `stop_bridge()` or checks
listener acceptance during shutdown.

Minimal fix:

Stop accepting new bridge connections before stopping the dispatcher, while
still cancelling active dispatcher submissions in bounded time. Alternatively,
document the current ordering and add a race test proving it only returns a
structured retryable error.

Required regression test:

Start bridge with dispatcher, launch a request burst, call Stop Bridge, and
assert every in-flight/new request either receives a structured dispatcher
shutdown/cancellation error or a connection-close error without hangs.

### M4 - Tests do not exercise the real Qt connection construction path

Severity: Medium

Exact lines:

- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:427-456`
- `tests/test_dispatcher.py:26-61`
- `tests/test_dispatcher.py:64-104`

Concrete failure scenario:

The production path uses a nested `QObject`, `Signal`, `Slot`, and
`Qt.QueuedConnection`. The fake tests use direct calls or a Python queue. Those
tests are useful for dispatcher state behavior, but they do not verify that the
production factory calls `connect(..., Qt.QueuedConnection)`, that the receiver
is a QObject slot, or that `thread()` affinity is checked before start.

Why tests missed it:

No test monkeypatches fake `PySide.QtCore`/`QtWidgets` to exercise
`create_qt_dispatcher()` without FreeCAD.

Minimal fix:

Add a fake-PySide factory test for `create_qt_dispatcher()` that records:

- object created on `QApplication.instance().thread()`;
- `wake.connect(slot, Qt.QueuedConnection)` is used;
- `dispatcher.start()` is called only after affinity checks pass.

Required regression test:

Patch `sys.modules["FreeCAD"]` and `sys.modules["PySide"]` with controlled fake
modules and assert the production factory uses the queued connection path.

## Low Findings

### L1 - `stop(timeout_seconds=...)` advertises a timeout but ignores it

Severity: Low

Exact lines:

- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:215-216`

Concrete failure scenario:

Callers may assume `timeout_seconds` controls bounded waiting for executing
work. The method immediately deletes the argument and does not wait. This is
fine for the current result-abandonment model, but the public method signature
is misleading.

Why tests missed it:

No test passes a non-default shutdown timeout or asserts what it means.

Minimal fix:

Remove the unused parameter or document that dispatcher stop is immediate
cancellation/result abandonment and does not wait for executing operations.

Required regression test:

If the parameter is retained, test that stop returns within the configured bound
and document what remains running, if anything.

### L2 - Top-level staged fallback names are generic

Severity: Low

Exact lines:

- `apps/freecad_addon/OpenCADBridge/bridge_server.py:31-34`
- `apps/freecad_addon/OpenCADBridge/commands.py:24-39`

Concrete failure scenario:

In FreeCAD entry-file loader mode, fallback imports use generic top-level module
names such as `gui_dispatcher`, `bridge_server`, and `commands`. This follows the
existing hardened pattern, but it is still more collision-prone than an
add-on-prefixed module name.

Why tests missed it:

The staged loader tests put the add-on directory at the front of `sys.path` and
do not simulate another module with the same top-level name earlier on the path.

Minimal fix:

Keep the current pattern if it is required for FreeCAD loader compatibility, but
prefer add-on-prefixed module filenames for new modules where possible.

Required regression test:

Add a staged loader test with a conflicting top-level `gui_dispatcher.py` earlier
on `sys.path` and assert the add-on-local module wins, or document why FreeCAD
always puts the add-on directory first.

## Real-FreeCAD-only Validation Risks

### QObject thread-affinity risks

`create_qt_dispatcher()` checks both current thread and QObject affinity against
`QApplication.instance().thread()` at
`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:418-440`. This is the right
shape. It still needs real GUI proof because FreeCAD's loader and command
execution context may differ from fake tests.

### Queued-connection risks

The production signal connects to a QObject-owned slot with
`Qt.QueuedConnection` at
`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:427-436`. Static review does
not prove PySide will never degrade this under FreeCAD; real smoke must assert
`executed_on_gui_thread=true` and `caller_was_gui_thread=false` from a socket
handler thread.

### GUI shutdown risks

`stop_bridge()` currently stops dispatcher before server at
`apps/freecad_addon/OpenCADBridge/commands.py:170-174`. Real smoke should stress
Stop Bridge during pending and burst requests to confirm no GUI shutdown hang or
late result delivery.

### Loader/import risks

`gui_dispatcher.py` is included in the staged build at
`scripts/build_freecad_addon.py:14-23`, and import-time PySide/FreeCAD imports
are deferred until `create_qt_dispatcher()`. Staged loader tests cover normal
package and entry-file command registration, but do not exercise real PySide
factory creation.

### FreeCAD/PySide version behavior

Version metadata is bounded but may return `"unavailable"` while still reporting
success. Real smoke should fail the milestone if FreeCAD, PySide, or Qt version
metadata is unavailable.

## Minimal Missing Tests Before GUI Smoke

1. Bridge-level malformed `dispatcher.probe` params must fail before GUI
   dispatch.
2. Stop while operation is already `EXECUTING` must prove late result
   abandonment and honest cancellation wording/state.
3. `start()` after `stop()` on the same dispatcher instance must be rejected or
   require a fresh runtime.
4. Capacity behavior with one executing request must be explicit.
5. Duplicate external `request_id` policy must be tested.
6. Fake-PySide `create_qt_dispatcher()` construction test should assert
   `Qt.QueuedConnection` and affinity checks.
7. Shutdown race test should cover listener/dispatcher stop ordering.
8. Placeholder version metadata should fail or be explicitly marked incomplete.

## Lock-order Analysis

Locks and wait primitives:

- Bridge server `_client_slots`: acquired in
  `bridge_server.py:99`, released in `bridge_server.py:120-123`.
- Bridge server `_active_lock`: protects `_active_requests` in
  `bridge_server.py:90-132`.
- Dispatcher `_lock`: protects `_queue`, `_pending`, `_started`, `_stopping`,
  and `_runtime` in `gui_dispatcher.py:177-242`, `gui_dispatcher.py:266-291`,
  and `gui_dispatcher.py:329-405`.
- Completion `_lock`: protects per-request state/result/error/history in
  `gui_dispatcher.py:91-160`.
- Completion `threading.Event`: handler waits in `gui_dispatcher.py:310-318`.

Observed lock order:

1. `submit()` takes dispatcher `_lock`, creates completion, appends queue,
   releases dispatcher `_lock`, emits Qt signal, then waits on the completion
   event.
2. `_drain_queued()` takes dispatcher `_lock` only to pop an item, releases it,
   then takes completion locks for state transitions.
3. `stop()` takes dispatcher `_lock`, copies and clears queue/pending, releases
   it, then takes completion locks to cancel.
4. The GUI thread does not wait for socket-handler completion.
5. Socket-handler threads do not hold bridge server active locks while waiting
   for GUI execution.

No direct deadlock was found in the static lock order. The main lifecycle risk is
semantic rather than lock-order: stop can cancel an executing completion while
the GUI operation is still running, so the implementation must call that result
abandonment rather than true interruption.

## Scope-creep Assessment

No 006B/006C functionality was added.

Confirmed in the implementation diff:

- Added GUI dispatcher and `dispatcher.probe`.
- Added typed dispatcher probe schema.
- Added dispatcher lifecycle integration.
- Added packaging and tests.

No active document inspection, object listing, dependency graph, CAD mutation,
file operations, screenshots, database, graph memory, CAD-IR, or generalized
plugin framework was found in the 006A implementation.

## Release Recommendation

FIX BEFORE REAL GUI SMOKE

The production Qt-dispatch architecture is directionally correct: QObject
creation is guarded by QApplication GUI-thread checks, the slot is connected
with `Qt.QueuedConnection`, socket-handler threads submit through a bounded
dispatcher, and operation lookup is allowlisted.

However, the malformed-params path currently wakes the GUI thread and reports a
client request-shape problem as GUI execution failure. Cancellation semantics
also need to distinguish pre-execution cancellation from late-result
abandonment, and the stopped-dispatcher restart hole should be closed before
using the implementation as the basis for real FreeCAD evidence.
