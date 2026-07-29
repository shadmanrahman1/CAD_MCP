# 006E Dependency Inspection Plan Focused Review 05

## Critical findings

None.

## High findings

### H1 - Prepared handoff lacks total failure-path cleanup

- **Severity:** High
- **Exact plan sections:** `Snapshot consistency algorithm`,
  `Provisional allocation and prepared completion`
- **Concrete failure:** `select_prefix()` creates an inner state change
  containing candidate provisional references before wrapper construction. If
  wrapper construction fails or execution aborts while the wrapper is
  inactive, attempt cleanup clears the target lease but the plan does not
  require `inner_change.discard()`. `transfer_to_graph()` also lacks a checked
  failure contract, and post-transfer exceptions lack a discard guard.
- **Minimal correction:** Define `transfer_to_graph() -> bool` as
  non-throwing, returning true only for `ATTEMPT -> GRAPH`. Add a pre-transfer
  guard that discards `inner_change` unless transfer succeeds. After transfer,
  add a second guard that discards the wrapper unless a fully constructed
  `PreparedDispatchResult` is handed to the dispatcher. Keep the outer attempt
  lease cleanup.
- **Regression test:** Use counting non-weak-referenceable candidate and target
  proxies. Inject failure after selection, wrapper construction failure,
  inactive-wrapper abort, rejected transfer, final-revalidation failure and
  exception, and prepared-result construction failure. Assert each provisional
  reference clears exactly once, non-provisional references never clear, no ID
  commits, and cleanup entry points remain idempotent.

## Medium findings

None.

## Low findings

None.

## Confirmed remediations

- One shared lease fixes the former double-owner boundary.
- Only provisional outside-target references enter the lease.
- Registry handles are deduplicated and reused.
- State-qualified cleanup prevents double clear.
- Wrapper cleanup delegates through `try/finally`.
- Outside targets receive no IDs.
- Graph arithmetic and edge ordering are exact.
- Callback, trusted collection, dispatcher, ADR, evidence, writer, schema,
  coordinator, and lock-order decisions remain sound.

## Remaining real-FreeCAD-only risks

- Exact FreeCAD 1.1.1 `OutList` type and direct indexed behavior.
- Weak/strong proxy reference behavior and release.
- Outside-target identity, deletion/replacement, and membership.
- Callback delivery and observer teardown.
- Dense-capture latency, races, non-mutation, and leak evidence.

## Scope assessment

The scope remains narrow and planning-only. No frozen schema or scope conflict
exists. No production files were edited, no tests were run, and FreeCAD was not
launched.

## Plan recommendation

**FIX PLAN BEFORE IMPLEMENTATION**
