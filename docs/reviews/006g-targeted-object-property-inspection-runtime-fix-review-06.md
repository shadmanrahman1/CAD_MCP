# 006G targeted object property inspection - runtime fix review 06

## Scope and disposition

This is a fresh final pre-smoke review after the runtime-fix-review-05
remediation. I inspected runtime fix reviews 04 and 05, the current capture,
strict evidence validator, lifecycle evidence tests, FreeCAD bootstrap, runtime
controller, and setup-process guard. I did not run FreeCAD and did not modify
production code, tests, scripts, or evidence.

No release-gating finding remains in the reviewed scope. The missing direct
regressions identified by review 05 are present, exercise the intended failure
boundaries, and pass. The bounded raw lifecycle observations continue to be
independently validated rather than accepted as capture-authored claims.

## Remediation verification

- Failed deletion is fail-closed. The capture requires action 5 to pass and to
  report `deleted: true` before it performs the stale-ID inspection, listing,
  or action 6. The direct regression supplies `deleted: false`, asserts that
  neither bridge observation runs, and proves that the only requested action
  is `(5, delete)`.
- Recreation is fail-closed before restart. After action 6 the capture requires
  a successful native `Part::Cylinder` acknowledgement, exactly one listed
  object named `Cylinder`, the exact native type, and an opaque ID different
  from the deleted object's ID. The new direct regression supplies an
  unrotated ID, observes the exception, and proves that the action sequence
  ends at `(6, recreate)`. Because restart is requested by the caller only
  after this helper returns, action 7 cannot be reached on that failure.
- Summary values are not trusted. A negative test flips
  `label_preserved_id` while leaving the raw label observation valid; the
  validator rejects it because all six summary booleans must equal their
  independently derived values.
- Action acknowledgements are exact. The validator requires exact field sets,
  sequences, action names, `passed: true`, and the action-specific deletion or
  native-type result. The new action-acknowledgement tamper changes the delete
  sequence and is rejected.
- Recreated metadata is independently checked. A direct tamper changes the
  persisted recreated type to `Part::Box`; the validator rejects it instead of
  relying on the rotation summary.
- Stale request correlation is exact. The new tamper changes the persisted
  requested request ID while retaining the remaining stale response data; the
  validator rejects it. It also continues to require requested object ID,
  response request ID, value absence, and the complete non-retryable
  `STALE_OBJECT_ID` error contract.
- Pre-restart object correlation is exact. A direct tamper changes
  `pre_restart_object_id`; validation fails because the post-restart stale
  observation must refer to that same opaque object ID. Existing cases also
  cover response-correlation and stale-error tampering after restart.
- The prior raw-evidence derivation remains intact: exact post-delete inventory,
  old and recreated object IDs, label-listing identity, both identity-session
  IDs, and both stale observations are persisted in bounded form. The strict
  validator derives label preservation, deletion absence, object-ID rotation,
  both stale outcomes, and session rotation, then cross-checks the summaries.
- Sequential and concurrent latency summaries remain derived from the exact
  persisted rounded observations. The regression distinguishing a summary of
  persisted values from a summary of unpersisted higher-precision timings
  passes, and the validator recomputes min/median/max from the raw evidence.

## Runtime sequence and cleanup

The action topology is still exact: action 5 deletes Cylinder; stale-ID and
post-delete absence observations occur before action 6; action 6 recreates and
is validated before return; action 7 restarts the bridge; and the controller
requests GUI-thread shutdown as action 8 and waits for `action-8.json`.

The controller retains bounded owned-process cleanup in `finally`, checks both
observed listener ports, clears runtime credential and profile variables,
removes only its validated temporary runtime root, records installed-tree
parity, and makes cleanup success contingent on startup, graceful stop, no
listener, no remaining owned FreeCAD process, no temporary profile, and no
cleanup error. The PowerShell controller parses successfully, and the setup
guard freezes the action-8 shutdown alignment.

## Independent non-FreeCAD checks

- Focused evidence/setup pytest: PASS, 57 passed. The only warning was the
  established pytest-cache permission warning.
- Focused Ruff check: PASS.
- Focused Ruff format check: PASS, 5 files already formatted.
- Pending-mode strict evidence validator: PASS.
- PowerShell controller AST parse: PASS.
- `git diff --check`: PASS; only existing LF-to-CRLF working-copy warnings were
  emitted.

The reported complete gate of 777 tests plus Ruff, format, Pyright, Bandit,
pip-audit, pending validation, and diff checks is consistent with these fresh
focused results. The remaining uncertainty is precisely the external runtime
behavior that the controlled real-GUI smoke is designed to test.

READY FOR REAL GUI SMOKE
