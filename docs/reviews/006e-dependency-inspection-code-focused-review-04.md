# 006E Dependency Inspection Focused Code Review 04

## Review Scope

Independent focused review of the object-lifecycle remediation after the first
real FreeCAD 1.1.1 smoke failure. The review was limited to callback ordering,
object identity continuity, tombstone behavior, cleanup, and the regressions
needed before another real GUI smoke.

## Critical Findings

None.

## High Findings

### 1. Delayed delete or close visibility can still resurrect a stale proxy

The remediation accepts an unmatched change callback whenever
`listDocuments()` and `getObject()` still report exact membership. FreeCAD may
retain that membership briefly after a delete or document-close callback.
Therefore delete -> change and close -> change can create a fresh LIVE epoch for
an already retired proxy.

The lifecycle layer needs generation-owned tombstone or closed-document
provenance that remains authoritative even while FreeCAD's membership view is
temporarily stale.

### 2. A different wrapper for the same underlying object can create a second epoch

Exact Python proxy identity is not sufficient to reject wrapper replacement.
If `getObject(Name)` returns a different wrapper for an object already tracked
under the same document epoch and internal name, an unmatched change can create
a second LIVE object epoch.

The lifecycle state must treat same-document-epoch plus same internal name plus
different wrapper as ambiguity and fail closed.

## Medium Findings

### 1. Regression coverage does not pin delayed membership or wrapper ambiguity

The tests remove deleted documents and objects from the fake membership maps
before sending late callbacks. They also do not exercise a different wrapper
with the same live internal name or prove that inferred create provenance is
consumed exactly once and cleared by delete, close, and generation teardown.

## Low Findings

None.

## Required Changes

- Prevent a deleted object's unmatched change from creating a new LIVE epoch,
  even when membership is temporarily retained.
- Prevent a closed document's late object callback from lazily creating a new
  document epoch.
- Reject same-document-epoch and same-name wrapper ambiguity.
- Make inferred change-before-create provenance one-shot and clear it on
  delete, document close, capability failure, and generation teardown.
- Add focused regressions for each case before rebuilding or reinstalling.

## Recommendation

**FIX BEFORE REAL GUI SMOKE**
