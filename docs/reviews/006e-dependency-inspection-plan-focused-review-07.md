# 006E Dependency Inspection Plan Focused Review 07

## Critical findings

None.

## High findings

None.

## Medium findings

None.

## Low findings

None.

## Confirmed remediations

- The candidate `HANDLES` lease begins before probing, captures every
  provisional candidate reference, remains armed through failures inside
  `prepare_object_snapshot()`, and delegates only after a checked batch
  handoff.
- Batch, inner-change, wrapper, and dispatcher cleanup phases are explicitly
  mutually exclusive.
- The target lease has `ATTEMPT -> GRAPH -> CLEARED` and
  `ATTEMPT -> CLEARED` transitions.
- Wrapper `discard()` and `release_after_commit()` first claim
  `GRAPH -> CLEARED`. Only the successful claimant invokes one inner cleanup
  operation; repeated, mixed, inactive, and post-cleanup calls are no-ops.
- Final revalidation remains before `select_prefix()` and transfer. Its tests
  require batch cleanup, target `ATTEMPT` cleanup, zero transfer, no wrapper
  cleanup, and no committed IDs.
- Regression coverage includes identity-preparation failure, every ownership
  boundary, rejected transfer, repeated/mixed cleanup, exact-once provisional
  cleanup, exclusion of non-provisional references, and no ID commit on
  failure.
- The wrapper exposes one dispatcher-visible prepared state change and
  delegates the same coordinator, base state, and next state.
- Lock order remains completion lock followed by coordinator lock. Cleanup is
  outside the critical section and the coordinator performs one immutable
  state-reference swap.
- Earlier revision, identity, outside-target, dispatcher, trusted `OutList`,
  edge arithmetic, writer, ADR, sanitation, and evidence-validator findings
  remain resolved.
- Frozen schemas, one internal method, no public MCP surface, and no CAD
  mutation remain intact.

## Remaining real-FreeCAD-only risks

- Exact FreeCAD 1.1.1 `OutList` concrete type and direct indexed semantics.
- Weak-reference behavior and strong-reference fallback cleanup.
- Outside-prefix proxy identity, deletion, replacement, and membership.
- Callback delivery order, thread, property names, and observer teardown.
- Dense-capture latency, timeout/Stop races, non-mutation, and leak evidence.

These are correctly deferred to pinned-runtime smoke and do not require another
planning correction.

## Scope assessment

This was a read-only review at HEAD
`1275d5fc915f12d69133d7886479d79817a391a3`. No files were edited by the
reviewer, no tests were run, FreeCAD was not launched, and no commit was made.
Scope remains one internal read-only inspection method with no public MCP
surface or CAD mutation.

## Plan recommendation

No plan correction remains.

**READY FOR IMPLEMENTATION**
