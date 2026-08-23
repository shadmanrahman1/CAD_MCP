# 006G targeted object property inspection - runtime fix review 04

## Scope and disposition

This is a fresh focused independent review of real-GUI attempt 4 and the split
delete/recreate remediation. I inspected the sanitized failure record, runtime
bootstrap, capture/controller sequencing, strict evidence validator, focused
evidence/setup tests, and the existing object identity/lifecycle contracts. I
did not run FreeCAD and did not modify production code, tests, scripts, or
evidence.

The split GUI actions correct the immediate sequencing defect that made attempt
4 fail: deletion, post-delete inspection/listing, and recreation now happen as
distinct operations. One release-gating evidence defect remains, however. The
current artifact reduces all lifecycle observations to capture-authored
booleans, so the strict validator cannot independently derive the central
delete/recreate and stale-ID claims. The capture also starts recreation before
it requires the post-delete stale and absence observations to be valid.

## Attempt 4 and cleanup evidence

`tests/evidence/targeted-object-inspection/runtime-failure-04.json` honestly
records attempt 4 as failed in `delete_recreate_lifecycle` with the sanitized
`post_recreate_listing_failed` code. It preserves that the functional fixture
matrix, 100 sequential calls, 12 concurrent calls, public MCP calls,
non-mutation comparison, and Label identity check had passed before the
failure. It does not contain a traceback, raw exception, path, credential, or
proxy representation.

The failure record also says installed parity held and that no listener,
FreeCAD process, disposable profile, or token remained. The controller retains
bounded, controller-owned cleanup in `finally`: it forcibly terminates an
owned process that did not shut down normally, checks known listener ports,
removes credential/runtime environment variables, validates the temporary
root before recursive removal, emits cleanup evidence, and refuses final
success unless cleanup and the strict validator pass. I found no new cleanup
regression in the reviewed change.

## Findings

### HIGH - lifecycle evidence is self-asserted rather than independently derivable

Locations:

- `scripts/capture_006g_targeted_inspection.py:329-344`
- `scripts/capture_006g_targeted_inspection.py:432-442`
- `scripts/validate_targeted_object_inspection_evidence.py:415-425`
- `tests/test_targeted_object_inspection_evidence.py:158-165`
- `tests/test_setup_process.py:104-134`

Concrete failure mode:

The capture does make the relevant runtime calls in the correct temporal
window: it deletes Cylinder in GUI action 5, calls inspection with the old ID,
lists the document while the object should be absent, and only then sends GUI
action 6 to recreate Cylinder. It then lists the recreated object and compares
its returned ID with the old ID. Restart is action 7 and controller shutdown is
correctly aligned to action 8.

But none of the underlying identity observations is retained in
`identity-lifecycle.json`. The artifact contains only six booleans, including
`deleted_absent_before_recreate`, `delete_recreate_rotated_id`, and
`old_id_stale`. `_validate_identity` merely requires those booleans to be
`True`; it cannot recompute absence from the post-delete listing, compare old
and new opaque IDs, or inspect the old-ID error code and request correlation.
The same weakness applies to Label preservation and restart/session staleness.
A capture-side defect or accidental literal `True` can therefore produce a
strictly valid artifact without the required runtime observations. This is the
same class of evidence-chain issue that Code Review 01 required the
sequential/concurrent and byte-boundary artifacts to eliminate.

The capture also does not fail closed before recreation. After the post-delete
listing returns a value, it sends action 6 even if Cylinder is still present or
the old-ID inspection returned success/a different error. Those conditions are
converted into booleans only after recreation, restart, doctor, and artifact
assembly. Thus the reviewed sequence observes stale/absence before recreation
but does not *confirm* them before performing the next lifecycle action.

Minimal required correction:

- Persist bounded raw lifecycle observations sufficient for independent
  derivation: the original object ID, Label-listing object ID, delete action
  acknowledgement, exact post-delete internal-name inventory (or a bounded
  exact membership observation), old-ID request/response correlation and exact
  `STALE_OBJECT_ID` error contract, recreated object ID, pre/post-restart
  session IDs, and pre-restart-ID stale error contract.
- Make `_validate_identity` validate schemas/opaque-ID shapes and derive Label
  preservation, deletion absence, delete/recreate rotation, exact stale
  outcomes, session rotation, and restart staleness from those observations.
  Summary booleans may remain only if the validator recomputes and compares
  them.
- Before issuing action 6, require the delete acknowledgement, Cylinder's
  absence from the post-delete listing, and the exact correlated
  `STALE_OBJECT_ID` outcome. Fail immediately and leave recreation unattempted
  if any condition is false. Likewise require the recreated exact name/type
  and a different ID before restart.

Regression and evidence requirement:

- Add negative validator cases independently changing the old ID, recreated
  ID, post-delete membership, stale error code, stale request ID, Label result
  ID, and restart session/error observations; each must fail validation even
  if every summary boolean remains `True`.
- Add a non-FreeCAD capture-orchestration regression proving recreation is not
  requested when stale rejection or post-delete absence is unproved, and that
  actions remain `5 delete -> observations -> 6 recreate -> 7 restart -> 8
  shutdown`.
- Rerun the complete automated gate, obtain another fresh focused review, then
  rerun the controlled real-GUI smoke from the full matrix.

## Correct aspects of the remediation

- `freecad_006g_runtime_bootstrap.py` now implements deletion and recreation as
  distinct GUI timer actions. Delete removes exactly `Cylinder`, recomputes,
  and reports the post-action lookup; recreate constructs a native
  `Part::Cylinder` and recomputes.
- `capture_006g_targeted_inspection.py` places old-ID inspection and the
  post-delete listing between actions 5 and 6, eliminating the attempt-4
  ambiguity in which recreation could precede observation of deletion.
- The recreated listing is queried only after action 6 completes, and the
  capture compares its opaque ID against the original ID without Name/Label
  fallback.
- Restart is action 7, while `run_006g_runtime_controller.ps1` requests
  shutdown at sequence 8 and waits for `action-8.json`; setup-process coverage
  freezes that alignment.
- The production lifecycle/identity regressions cover delete/recreate ID
  rotation, stale opaque IDs, one-shot recreation provenance, tombstoned proxy
  rejection, and fail-closed observer ambiguity. The harness defect does not
  weaken those production contracts.

## Independent non-FreeCAD gate evidence

- Focused Ruff check: PASS.
- Focused Ruff format check: PASS, 5 files already formatted.
- Repository Pyright: PASS, 0 errors, 0 warnings, 0 informations.
- Focused setup/evidence/identity/lifecycle pytest: PASS, 81 passed. The only
  warning was the established pytest-cache permission warning.
- `git diff --check`: PASS; only existing LF-to-CRLF working-copy warnings were
  emitted.

The code-level split is directionally correct and the action/shutdown sequence
is aligned, but the release smoke must not start until the strict evidence
chain can independently prove the lifecycle claims and the capture fails
closed before recreation.

FIX BEFORE REAL GUI SMOKE
