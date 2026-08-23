# 006G targeted object property inspection - runtime diagnostic review 07

## Scope and disposition

This is a fresh, focused pre-runtime review of failed real-GUI attempt 5 and
the subsequent bounded diagnostic change. I inspected
`runtime-failure-05.json`, `cleanup.json`, the typed inspection-error schema,
the bridge client's inspection-result validation, the delete/recreate capture
helper, the FreeCAD action bootstrap, and the runtime controller. I did not run
FreeCAD and did not modify production code, tests, scripts, or evidence.

The diagnostic is appropriate for one bounded runtime rerun. It exposes only
two already validated protocol codes when the post-delete listing has no
value, preserves the lifecycle's fail-closed ordering, and does not weaken the
controller's process, listener, credential, or temporary-profile cleanup.

## Attempt 5 evidence

- The sanitized failure record identifies only attempt number, stable stage and
  failure codes, boolean checkpoints, and cleanup/parity outcomes. It contains
  no local path, runtime root, port, process ID, token, proxy value, raw
  exception, or object/session identifier.
- The record proves that native fixture inspection, 100 sequential calls, 12
  concurrent calls, public MCP, non-mutation comparison, label identity,
  deletion acknowledgement, and old-ID stale rejection had passed before the
  post-delete listing failure.
- `cleanup.json` records no remaining listener, owned FreeCAD process,
  temporary runtime profile, or persisted token, with installed-tree parity
  retained. Its aggregate `passed` value is correctly false: the capture
  failed before the success-path GUI shutdown, so the controller could not
  claim a completely successful smoke or graceful-stop sequence.
- A current read-only process snapshot also found no running `FreeCAD`
  process. This corroborates the persisted cleanup facts without converting
  the failed attempt into release evidence.

## Diagnostic safety and stability

- The added branch runs only when `list_objects` returns no typed value. If no
  typed error accompanies that outcome it raises a fixed generic message. If a
  typed error is present it reports exactly `error.code.value` and
  `error.message_code`.
- `error.code` is an `InspectionErrorCode` enum admitted by the strict
  inspection envelope parser. `message_code` is constrained to a trimmed,
  lower-snake-case protocol code of bounded length; its validator rejects
  paths, memory-address/repr text, sensitive text, control characters, and
  bidi controls. The diagnostic therefore cannot include a raw FreeCAD
  exception, filesystem path, token, authorization material, proxy setting,
  or arbitrary remote message.
- The bridge client constructs this outcome only after validating the strict
  `InspectionResultEnvelope`, checking request correlation, and validating the
  typed error details. Malformed or generic transport failures continue to
  raise their existing bounded errors rather than being interpolated into this
  diagnostic.
- The diagnostic does not write an evidence artifact or mark any manifest
  entry passed. It only makes the next controlled failure distinguishable by a
  stable `CODE/message_code` pair.

## Fail-closed lifecycle and controller sequencing

- Action 5 must acknowledge `deleted: true`; then the old object ID must return
  the exact non-retryable `STALE_OBJECT_ID` contract. Only after both checks
  does the capture request the post-delete listing.
- Any missing list value, including the newly diagnosed typed-error case,
  raises before action 6. Thus a failed absence observation cannot recreate
  Cylinder and cannot advance to bridge restart.
- A successful list must prove that `Cylinder` is absent before action 6 can
  recreate it. The recreated native type and rotated object ID must then pass
  before action 7 can restart the bridge.
- The controller requests action 8 shutdown only after the complete capture
  returns success and supplies the restart port. On an earlier failure its
  `finally` block force-stops only the owned process if necessary, checks every
  listener port learned so far, clears the token and runtime environment
  variables, validates the temporary-root target before recursive removal, and
  writes cleanup evidence. This remains safe for the attempt-5 failure point,
  where only the initial listener has existed.
- The bootstrap enforces monotonically increasing integer sequences and emits
  sanitized fixed action failures. The diagnostic change does not touch that
  action protocol or the controller's action-8 alignment.

## Gate context

The parent-reported complete automated gate passed 777 tests together with
static typing, Ruff, security audit, pending evidence validation, and diff
checks. My focused source and evidence inspection found no issue that requires
another code change before the narrowly bounded runtime diagnostic. A passing
real-GUI run is still required; this review does not treat attempt 5 or its
cleanup as milestone success evidence.

READY FOR BOUNDED RUNTIME DIAGNOSTIC
