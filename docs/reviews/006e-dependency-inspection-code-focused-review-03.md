# 006E Dependency Inspection Code Focused Review 03

## Executive verdict

A fresh read-only senior reviewer inspected runtime remediation 01 after real
FreeCAD 1.1.1 proved that a new object emits a GUI-thread
`slotChangedObject(..., "Label")` callback before `slotCreatedObject`.

The remediation preserved owner-thread checks, revision behavior, and narrow
scope, but its inferred registration and duplicate-create handling were too
broad for the frozen stale-callback invariants.

## Critical findings

None.

## High findings

### H1 - Unmatched changes can revive deleted or closed proxies

`DocumentLifecycleTracker.mark_object_changed` trusted
`object_proxy.Document` and registered an unmatched proxy without exact
current document membership proof. Direct review probes reproduced both
delete-then-change and document-close-then-change resurrection. Observer-backed
strong references could then retain the stale proxy until shutdown.

Required fix:

- prove exact current live-document membership before inferred registration;
- preserve wrong-thread no-dereference behavior;
- keep stale, deleted, closed, missing, or ambiguous proxies fail-closed.

### H2 - Create idempotency lacks one-shot provenance

`register_object_live` accepted the same proxy/document duplicate indefinitely.
It did not prove that the LIVE record came from the immediately preceding real
pre-create change order, that create confirmation was still pending, or that
the document epoch remained current. Ordinary duplicate creates, repeated
creates, and orphaned document epochs could therefore pass.

Required fix:

- record immutable one-shot provenance for an object inferred from a change;
- consume it only on the exact subsequent create callback;
- reject consumed, ordinary duplicate, orphaned, or mismatched confirmations.

## Medium findings

Regression coverage did not constrain:

- delete then change;
- document close then change;
- missing exact membership;
- ordinary or repeated duplicate create;
- orphan document epoch;
- mismatched document;
- wrong-thread unmatched change without proxy access;
- inferred strong-reference cleanup.

## Confirmed properties

- Owner-thread validation precedes proxy-document access.
- The observed change-then-create path produced one object record.
- Every accepted change advanced revision and event sequence.
- Only `Name` invalidated object identity.
- Object lifecycle failure left frozen 006C document inspection available.
- No transport, schema, public MCP, mutation, or arbitrary-Python surface
  changed.

## Residual real-runtime risks

- Exact membership lookup must work during FreeCAD's pre-create Label callback.
- Different wrappers for one underlying object remain fail-closed ambiguity.
- Multiple pre-create changes, late callbacks, and strong-reference release
  require regression and real-runtime validation.

## Recommendation

```text
FIX BEFORE REAL GUI SMOKE
```
