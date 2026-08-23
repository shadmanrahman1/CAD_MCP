# 006G targeted object property inspection - runtime fix review 05

## Scope and disposition

This is a fresh independent focused review of the remediation requested by
runtime fix review 04. I inspected the current capture, strict validator,
evidence regressions, FreeCAD bootstrap, runtime controller, and setup-process
guard. I did not run FreeCAD and did not modify production code, tests,
scripts, or evidence.

The implementation now fixes the substantive evidence-chain defect. It
persists bounded raw lifecycle observations, fails closed at the intended
runtime boundaries, and makes the strict validator derive the lifecycle
claims rather than trust capture-authored booleans. The remaining issue is
test completeness: several of the newly added fail-closed and derivation
branches have no direct regression, despite review 04 explicitly requiring
orchestration guards and negative coverage for each tampering category.

## Corrected evidence chain

- `identity-lifecycle.json` now retains the original and post-Label object
  IDs; action 5 delete acknowledgement; the exact bounded post-delete internal
  name inventory; the old-ID request, response correlation, value absence, and
  exact `STALE_OBJECT_ID` error; action 6 recreation acknowledgement; the
  recreated internal name, type, and opaque ID; action 7 restart
  acknowledgement; both identity-session IDs; and the pre-restart object ID
  with its post-restart stale response.
- `_validate_identity` validates exact observation field sets and opaque-ID
  shapes. It independently derives Label preservation, exact Cylinder absence,
  object-ID rotation, the correlated stale contracts, session rotation, and
  post-restart staleness. It then requires all six summary booleans to match
  those derived results.
- The capture validates action 5's successful deletion before inspecting the
  old ID, validates the exact stale contract before listing, and proves
  Cylinder absent before requesting action 6. It validates the recreation
  action's native type, requires exactly one listed `Cylinder`, and requires
  its `Part::Cylinder` type and rotated opaque ID before returning to the caller
  that requests action 7.
- The bootstrap/controller alignment remains `5 delete -> 6 recreate -> 7
  restart -> 8 shutdown`. The controller waits for `action-8.json`, validates
  GUI-thread shutdown, retains its owned-process fallback, checks both listener
  ports, clears runtime credential variables, removes only its validated
  temporary root, and runs strict evidence validation after cleanup.

## Finding

### MEDIUM - fail-closed transition and tamper regressions are incomplete

Locations:

- `tests/test_targeted_object_inspection_evidence.py:378-447`
- `tests/test_targeted_object_inspection_evidence.py:468-587`
- `tests/test_setup_process.py:97-134`

The two capture-orchestration regressions prove that action 6 is not requested
when the old ID returns the wrong error or when Cylinder remains in the
post-delete listing. They do not prove the other two newly required transition
guards: a false/malformed delete acknowledgement must prevent action 6, and an
invalid recreated name/type/unrotated ID must prevent the caller from issuing
action 7. The implementation contains those checks, but a later refactor can
remove or reorder them without failing the present suite.

The validator tamper matrix covers Label result-ID mismatch, lifecycle old-ID
mismatch, post-delete membership, stale error code, stale response request ID,
recreated-ID equality, restart session equality, and restart stale response/error
tampering. It does not directly tamper a summary boolean while leaving raw
observations valid, a delete/recreate action acknowledgement, the recreated
type/name, the stale *requested* request ID, or the pre-restart object ID. Thus
the code does cross-check these values, but the requirement that each new
derivation and correlation category be frozen by a negative test is not yet
met.

Minimal correction:

- Add capture-orchestration tests showing that a failed delete acknowledgement
  never reaches action 6 and that invalid recreated identity/type never allows
  action 7.
- Extend the strict-validator tamper matrix with at least one summary-boolean
  mismatch and direct cases for action acknowledgement, recreated metadata,
  stale requested-request correlation, and pre-restart object correlation.
- Rerun the focused and complete automated gates, then obtain a fresh focused
  review before starting the real-GUI smoke.

## Independent non-FreeCAD checks

- Focused evidence/setup pytest: PASS, 50 passed. The only warning was the
  established pytest-cache permission warning.
- Focused Ruff check: PASS.
- Focused Ruff format check: PASS, 5 files already formatted.
- Pending-mode strict evidence validator: PASS.
- `git diff --check`: PASS; only existing LF-to-CRLF working-copy warnings were
  emitted.

The runtime implementation is now fail-closed and independently derivable,
but the explicit regression matrix is not complete enough to release the real
GUI gate.

FIX BEFORE REAL GUI SMOKE
