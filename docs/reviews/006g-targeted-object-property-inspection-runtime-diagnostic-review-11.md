# 006G targeted object property inspection - runtime diagnostic review 11

## Scope and disposition

This is a fresh, focused review of failed real-GUI attempt 7 and the bounded
callback-classification diagnostic prepared for the next controlled run. I
inspected `runtime-failure-07.json`, `cleanup.json`, the FreeCAD bootstrap
observer and lifecycle snapshots, the capture failure path, the setup-process
regression, and the controller's action and cleanup sequencing. I did not run
FreeCAD and did not modify production code, tests, scripts, or evidence.

No blocking finding remains. The diagnostic is read-only, executes in the
existing GUI-thread action handler, has a hard 32-event bound, and exposes only
fixed event classifications, exact-reference booleans, and numeric/boolean
lifecycle state. It does not advance to recreation when the diagnosed listing
still fails, and the controller retains ownership of runtime teardown.

## Attempt 7 and cleanup evidence

- The sanitized attempt-7 record identifies the stable failure as
  `object_lifecycle_unavailable_after_narrow_terminal_callback_fix` during the
  delete/recreate lifecycle. It records only stable codes and boolean
  checkpoints; it contains no raw exception, object or session identifier,
  proxy representation, local path, port, process ID, or credential.
- The attempt proves that the fixture matrix, 100 sequential inspections, 12
  concurrent inspections, public MCP projection, non-mutation comparison,
  label identity, deletion action, and old-ID stale rejection had completed
  before the post-delete listing failed.
- `cleanup.json` records no remaining listener, owned FreeCAD process,
  temporary runtime profile, or persisted token, while installed-tree parity
  remains true. Its aggregate status correctly remains false because the
  failed capture did not reach the graceful action-8 shutdown path.
- A fresh read-only process query found no running `FreeCAD` or `FreeCADCmd`
  process, corroborating the persisted cleanup result without treating the
  failed attempt as PASS evidence.

## Diagnostic bounds and data safety

- `handle_request` is invoked by the bootstrap's Qt timer, so observer
  installation, the three snapshots, removal, and recompute all execute on the
  owned FreeCAD GUI thread. The diagnostic does not introduce a worker-thread
  access to FreeCAD or lifecycle state.
- `_DeleteCallbackDiagnostic._record` performs only `object_proxy is
  self._target`. It never reads an attribute, calls a method, formats, hashes,
  stringifies, or takes a representation of a callback proxy. The property
  argument supplied to `slotChangedObject` is deliberately ignored.
- Event kinds are selected only from the literal strings `created`, `deleted`,
  and `changed`. Each entry contains exactly that kind and an `exact_proxy`
  boolean. Once 32 entries exist, later callbacks only set the boolean overflow
  marker; the event collection cannot grow further.
- Each lifecycle snapshot reads one immutable coordinator-state snapshot and
  emits only coordinator/capability booleans, collection counts, exact-reference
  counts, the pending-tombstone count, and the numeric event sequence. Calling
  the stored weak-reference functions is used solely for exact identity
  comparison with the already-held target; no returned proxy is otherwise
  dereferenced.
- The diagnostic has no field for a name, label, type, property name, proxy,
  repr, object/session ID, path, port, process ID, token, or arbitrary
  exception text. JSON encoding therefore cannot acquire those values through
  this payload. The setup-process regression pins the 32-event bound, exact
  identity-only expression, and absence of `repr(`.

## Failure-only surfacing and observer lifetime

- The bootstrap collects the bounded payload in the transient action-5
  response so the out-of-process capture can diagnose that action. On a
  successful post-delete listing, the capture discards the payload: it is not
  included in `identity-lifecycle.json` or any other PASS artifact, and the
  controller removes the temporary runtime root. Only the no-value listing
  branch serializes it into the fixed failure message alongside the already
  validated inspection error code and message code.
- Observer installation occurs immediately before the before/remove/recompute
  sequence. `FreeCAD.removeDocumentObserver(diagnostic)` is in the enclosing
  `finally`, so a failure in any snapshot, removal, or recompute cannot bypass
  the detach attempt. The observer has no global or application attribute
  reference in the bootstrap.
- If the FreeCAD detachment API itself were to fail, the action fails closed
  and capture cannot proceed. The controller's outer `finally` force-stops the
  owned process, after which an in-process observer cannot remain. Thus the
  diagnostic cannot survive either the action normally or the controller
  failure boundary.
- The final PASS artifact set is still the fixed manifest of environment,
  discovery, fixtures, identity lifecycle, repetition/concurrency, byte
  boundary, public MCP, doctor, non-mutation, and cleanup evidence. No
  diagnostic artifact or manifest status was added.

## Lifecycle ordering and controller safety

- Action 5 removes Cylinder and captures the diagnostic before any recreation.
  The capture then requires deletion acknowledgement, the exact stale-object
  contract for the old ID, and a successful listing that omits Cylinder. A
  listing failure raises with the bounded diagnostic before action 6 is
  requested.
- Only a proven absence permits action 6 recreation; only a valid native
  replacement with a rotated ID permits action 7 restart. Action 8 shutdown is
  requested by the controller only after the complete capture reports success.
- On any earlier failure, the controller stops only its owned process, checks
  each listener port it learned, removes the runtime credential and related
  environment variables, validates that the cleanup target is a specifically
  named child of the temporary directory, and only then recursively removes
  that target. It writes cleanup evidence after these checks and cannot mark a
  failed run as a successful smoke.

## Gate context

The parent-reported complete gate passed 787 tests together with Ruff, format,
Pyright, Bandit, dependency audit, pending-evidence validation, and diff
checks. The focused inspection above found no issue requiring a change before
one bounded diagnostic rerun. That rerun must still produce strict PASS
evidence before 006G can be frozen.

READY FOR BOUNDED RUNTIME DIAGNOSTIC
