# 006A Focused Dispatcher Review 02

Review target: focused fixes for the three High findings from
`006a-main-thread-dispatcher-review-01.md`.

FreeCAD was not launched. Installed add-on was not replaced. Implementation was
not committed.

## 1. Can invalid params reach the GUI thread?

No.

`dispatcher.probe` params are validated before dispatcher lookup and before
`dispatcher.submit()` in the bridge handler. Invalid params return
`INVALID_DISPATCH_PARAMS` with `retryable=false`.

The dispatcher also validates operation payloads before queue insertion, runtime
lookup, and signal emission. This prevents direct internal callers from
accidentally queueing invalid probe params.

Regression coverage:

- Invalid params leave queue size unchanged.
- Invalid params leave pending count unchanged.
- Invalid params do not emit the GUI wake signal.
- Bridge-level invalid params return `INVALID_DISPATCH_PARAMS`.

## 2. Does executing cancellation still report as cancellation?

No.

Queued cancellation is reported as `cancelled_before_execution`.
Queued timeout is reported as `timed_out_before_execution`.

Once a request reaches `executing`, timeout or shutdown moves it to
`result_abandoned`. The caller cannot later receive success, and the code no
longer claims that execution itself was cancelled or prevented.

Regression coverage:

- Queued cancellation does not execute the operation.
- Executing timeout returns `DISPATCHER_TIMEOUT` with state history ending in
  `result_abandoned`.
- Stop while executing returns `DISPATCHER_RESULT_ABANDONED`, not
  `DISPATCHER_CANCELLED`.
- Late completion after timeout does not deliver success to the expired caller.

## 3. Can a STOPPED dispatcher or closed Qt runtime be reused?

No.

Dispatcher instances now have terminal lifecycle states:

```text
CREATED -> RUNNING -> STOPPING -> STOPPED
```

`STOPPED -> RUNNING` is rejected. Stop clears the runtime and closes the
dispatcher instance terminally. Command-level Stop -> Start creates a fresh
dispatcher with a fresh generation ID.

Regression coverage:

- Stopped dispatcher instance restart raises.
- Command-level Stop -> Start creates a new dispatcher instance.
- Command-level Stop -> Start creates a new generation ID.
- Old-generation late result cannot overwrite a new dispatcher result.
- Rapid Start -> Stop -> Start is bounded and safe.

## Verification

Passed:

- `uv run ruff check .`
- `uv run ruff format --check .`
- `uv run pyright`
- `uv run pytest` (`129 passed`)
- `.\scripts\build-freecad-addon.ps1`
- `git diff --check` passed with only Windows CRLF warnings

## Recommendation

READY FOR REAL GUI SMOKE
