# 006E Dependency Inspection Plan Focused Review 04

## Critical findings

None.

## High findings

### H1 - Transfer still creates two logical owners

- **Severity:** High
- **Exact plan section:** `Provisional allocation and prepared completion`
- **Concrete failure:** The wrapper is constructed with `owned_references`
  while the attempt owner remains armed. Because the wrapper is immediately
  defined as owning that tuple, both objects temporarily have cleanup
  authority. This contradicts the no-double-ownership requirement.
- **Minimal correction:** Use one shared, one-shot ownership lease with
  explicit `ATTEMPT`, `GRAPH`, and `CLEARED` states. Construct the wrapper
  inactive around that lease, then perform one non-throwing
  `ATTEMPT -> GRAPH` transition. Construction failure leaves the lease in
  `ATTEMPT`; both cleanup entry points act through the same lease.
- **Regression test:** Add a transfer-boundary hook covering wrapper
  construction failure, wrapper-created-but-inactive, and completed transfer.
  Invoke both cleanup entry points at each boundary and assert one active
  logical owner, one clear per provisional reference, zero clears for
  non-provisional references, and no target ID commit.

## Medium findings

None.

## Low findings

None.

## Confirmed remediation

- The attempt reference owner starts before outside-target acquisition.
- Only provisional outside-target references enter cleanup state.
- Every named pre-transfer exit reaches attempt cleanup.
- Final revalidation and its wrapper discard are explicit.
- Post-transfer dispatcher success/discard paths align with the frozen
  prepared-completion protocol.
- Non-provisional references are excluded.
- Coordinator delegation, one state swap, lock order, and cleanup outside the
  critical section are preserved.
- No schema or public-surface expansion is introduced.

## Remaining real-FreeCAD-only risks

- FreeCAD 1.1.1 must confirm weak-reference behavior and strong-reference
  fallback cleanup.
- Outside-target proxy identity, deletion/replacement, and membership require
  real-runtime evidence.
- Callback order/thread and observer teardown remain runtime facts.
- Stop and timeout races involving strong proxy references require leak
  evidence.

## Scope assessment

The feature remains narrowly scoped and planning-only. No production files were
edited, no tests were run, FreeCAD was not launched, and no commit was made.

## Plan recommendation

The transfer boundary must use one explicit ownership token before
implementation begins.

**FIX PLAN BEFORE IMPLEMENTATION**
