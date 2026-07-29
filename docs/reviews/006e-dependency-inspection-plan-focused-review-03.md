# 006E Dependency Inspection Plan Focused Review 03

## Critical findings

None.

## High findings

### H1 - Pre-wrapper provisional references lack deterministic ownership

- **Severity:** High
- **Exact plan sections:** `Snapshot consistency algorithm`,
  `Provisional allocation and prepared completion`
- **Concrete failure:** Outside-target handles are acquired during phase one,
  but `GraphPreparedStateChange` is created only after
  `PreparedObjectBatch.select_prefix()`. A retry, capture failure, or
  preparation failure before that point has no wrapper to own or clear those
  references. The dispatcher can invoke prepared cleanup only after receiving
  a `PreparedDispatchResult`.
- **Minimal correction:** Introduce one per-attempt provisional-reference owner
  before relation capture. Add only provisional outside-target references,
  clear them in `finally` on every early exit or retry, and transfer ownership
  exactly once into `GraphPreparedStateChange` after successful selection.
  Disarm the attempt owner after transfer. Keep non-provisional references
  excluded and retain the existing single dispatcher commit path.
- **Regression test:** Use a non-weak-referenceable object 501 with clear
  counters. Inject phase-one failure, phase-two mismatch/retry,
  `prepare_object_snapshot()` failure, `select_prefix()` failure,
  validation/encoding failure, and final-revalidation failure. Then cover
  success, conflict, timeout, Stop, and abandonment after transfer. Assert
  every provisional reference is cleared exactly once, non-provisional
  references are never cleared, and no outside-target ID is committed.

## Medium findings

None.

## Low findings

None.

## Confirmed remediations

1. `K(P)`, `R(P)`, `C(P)`, and `E(P)` are correctly nested. No-ID targets
   count as target omissions without consuming or reordering returned edges.
2. The outside-target registry acquires one phase-one handle, reuses it in
   phase two/final revalidation, rejects new phase-two targets, and proves
   Name/document membership.
3. Once constructed, `GraphPreparedStateChange` correctly delegates the
   existing state transition and owns post-transfer target cleanup.
4. Exact built-in list/tuple checking is mechanically bounded and fail-closed;
   other runtime types require evidence and review.
5. Frozen schema, identity, Name-only identity invalidation, lock order, writer
   checks, one method, and public surface remain unchanged.

## Remaining real-FreeCAD-only risks

- FreeCAD 1.1.1 must establish the exact concrete `OutList` type and direct,
  non-recursive, stable indexed behavior.
- Distinct proxy wrappers, deletion/replacement, cross-document links, and
  outside-prefix membership require pinned-runtime evidence.
- Callback names, order, GUI-thread delivery, and observer teardown remain
  runtime facts.
- Dense double capture must remain under the dispatcher deadline.
- Strong-reference cleanup and full non-mutation require real-runtime proof.

## Scope assessment

The scope remains narrow and planning-only. No production files were edited,
no tests were run, and FreeCAD was not launched.

## Plan recommendation

The plan needs only deterministic pre-wrapper ownership and one-way transfer of
provisional outside-target references before implementation begins.

**FIX PLAN BEFORE IMPLEMENTATION**
