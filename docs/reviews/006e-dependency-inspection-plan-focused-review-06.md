# 006E Dependency Inspection Plan Focused Review 06

## Critical findings

None.

## High findings

### H1 - Wrapper cleanup is not wholly state-gated

- **Severity:** High
- **Exact plan section:** `Provisional allocation and prepared completion`
- **Concrete failure:** The wrapper is described as inactive before transfer,
  but only target-lease cleanup is inactive. Its cleanup methods still delegate
  unconditionally to `inner_change`. The current inner change has no one-shot
  guard, so repeated or mixed cleanup can clear candidate references more than
  once, including after selected references were committed.
- **Minimal correction:** Gate the wrapper's entire cleanup, including
  `inner_change`, through one one-shot `GRAPH -> CLEARED` claim. In `ATTEMPT`
  or `CLEARED`, both wrapper cleanup methods are no-ops. The successful
  claimant invokes exactly one inner cleanup operation and clears target
  references in `finally`.
- **Regression test:** Invoke wrapper discard/release before transfer,
  repeatedly after transfer, and in mixed order after commit. Assert one inner
  cleanup, one target clear, no non-provisional clears, and no clearing of
  selected committed references after release.

### H2 - Candidate references lack ownership before batch construction

- **Severity:** High
- **Exact plan section:** `Snapshot consistency algorithm`
- **Concrete failure:** Candidate lifecycle handles can be provisional as soon
  as `probe_object()` returns. If `prepare_object_snapshot()` raises before
  returning `PreparedObjectBatch`, no batch exists and the target lease
  intentionally excludes candidate references.
- **Minimal correction:** Add a pre-batch candidate-reference guard, armed from
  candidate probing until successful batch handoff. It contains only
  provisional candidate references, clears them on preparation failure, and
  disarms when the batch becomes their sole cleanup route.
- **Regression test:** Inject identity/random failure inside
  `prepare_object_snapshot()` before return. Assert one candidate clear,
  separate target cleanup, no non-provisional clear, no committed ID, and no
  retained reference across retry.

## Medium findings

### M1 - Final-revalidation tests contradict the algorithm

- **Severity:** Medium
- **Exact plan sections:** `Snapshot consistency algorithm`,
  `Fake-FreeCAD test plan`
- **Concrete failure:** Final revalidation is before `select_prefix()`,
  wrapper construction, and transfer, but the tests classify its failure as
  post-transfer graph cleanup.
- **Minimal correction:** Keep final revalidation before selection. Require
  batch cleanup plus `ATTEMPT` target cleanup, zero transfer, and no wrapper
  cleanup for final-revalidation return/exception.
- **Regression test:** Inject false return and exception and assert zero
  transfer calls, one batch cleanup, one attempt-target clear, no wrapper
  cleanup, and no committed IDs.

## Low findings

None.

## Confirmed remediations

- Edge arithmetic and outside-target registry behavior remain exact.
- Checked transfer and local handoff phase ordering are otherwise correct.
- Prepared-result construction failure is covered post-transfer.
- One prepared commit path and lock order remain unchanged.
- Earlier callback, dispatcher, trusted collection, ADR, evidence, writer,
  schema, and scope findings remain resolved.

## Remaining real-FreeCAD-only risks

- Exact FreeCAD 1.1.1 `OutList` type and indexed semantics.
- Weak/strong reference behavior.
- Outside-target identity and membership.
- Callback and observer runtime behavior.
- Dense capture, timeout/Stop, non-mutation, and leak evidence.

## Scope assessment

Scope remains narrow and planning-only. No production code, test code, FreeCAD
execution, commit, or tag was produced.

## Plan recommendation

**FIX PLAN BEFORE IMPLEMENTATION**
