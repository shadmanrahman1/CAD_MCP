# 006E Dependency Inspection Plan Focused Review 02

## Critical findings

None.

## High findings

### H1 - Edge-cap ordering is undefined for no-ID targets

- **Severity:** High
- **Exact plan section:** `Truncation model`
- **Concrete failure:** `known_edge_universe(P)` includes outside-prefix
  targets that intentionally have no object ID, but the plan says to retain the
  first 2,000 canonical edges without stating that the cap applies only to
  sorted returnable edges. A literal implementation must either assign
  forbidden target IDs, let unreturnable relations consume the wire-edge
  budget, or produce implementation-dependent selection.
- **Minimal correction:** Define `K(P)` as deduplicated lifecycle/proxy
  relation keys, `R(P)` as ID-sorted relations from `K(P)` whose targets are in
  `P`, `C(P)=first_2000(R(P))`, and `E(P)=largest byte-fitting prefix of C(P)`.
  Define target, edge-cap, and byte omissions as disjoint counts whose sum
  equals `len(K(P))-len(E(P))`.
- **Regression test:** Mix retained-source links to outside-prefix targets with
  more returnable relations than the edge cap. Prove outside-target relations
  contribute to omissions but never consume the 2,000 returned-edge prefix,
  receive IDs, or change canonical returned-edge ordering.

### H2 - Outside-prefix handle reuse and prepared ownership are unspecified

- **Severity:** High
- **Exact plan sections:** `Edge semantics and identity`,
  `Snapshot consistency algorithm`,
  `Provisional allocation and prepared completion`
- **Concrete failure:** For an unregistered target, each `probe_object()` call
  creates a new provisional epoch. The plan does not require phase two to reuse
  phase one's handle, so rebuilding the lifecycle fingerprint can always
  conflict. Outside-candidate handles also do not enter `PreparedObjectBatch`,
  while the dispatcher only releases references reachable through the
  prepared state change.
- **Minimal correction:** Require one deduplicated target registry per attempt.
  Acquire each outside-candidate handle once, reuse it during phase two and
  final revalidation, and wrap or extend the selected prepared state change so
  every provisional target reference participates in both `discard()` and
  `release_after_commit()`. Existing non-provisional references must never be
  cleared.
- **Regression test:** With a non-weak-referenceable object 501 targeted by
  multiple retained sources, assert one lifecycle-handle acquisition,
  phase-two reuse, no target ID, deterministic release on success, retry,
  conflict, timeout, and Stop, plus failure on deletion or replacement.

## Medium findings

### M1 - Lying-length rejection is not mechanically achievable

- **Severity:** Medium
- **Exact plan section:** `Node/edge bounds`
- **Concrete failure:** Python's `len()` normalizes a boolean `__len__` result
  to an ordinary integer. A sequence reporting a shorter stable length also
  passes when only indices `0..length-1` are read, allowing an omitted
  dependency and possibly `truncated=false`.
- **Minimal correction:** Require an exact trusted concrete `OutList`
  collection type before `len()`, initially exact built-in `list`/`tuple`,
  with a binding-specific type allowed only after pinned-runtime proof. Reject
  custom/subclassed sequences before invoking their length or index hooks.
- **Regression test:** Reject boolean-length, under-reporting, over-reporting,
  iterator-only, and custom sequence objects; prove exact trusted-type behavior
  at 0, 500, and 501 entries without iteration or conversion.

## Low findings

None.

## Confirmed remediations

- Callback revision advancement is separated from Name-only identity removal.
- Final-prefix retained-source arithmetic is substantially corrected.
- Dispatcher validation is before operation lookup and all queue/Qt/identity
  effects.
- The actual prepared-generation ADR or a narrow successor is required.
- The strict evidence validator, negative tests, context-aware scan, and
  mandatory high-edge status satisfy review 01.
- Writer re-encoding, equality, byte checking, one-write success, and
  zero-write mismatch/oversize behavior match the frozen writer.
- Frozen schemas, identities, error enums, limits, public MCP surface, and
  object-summary fields remain unchanged.

## Remaining real-FreeCAD-only risks

- FreeCAD 1.1.1 must establish the exact `OutList` concrete type and direct,
  non-recursive behavior.
- Callback property names, thread, order, and detach behavior remain runtime
  facts.
- Deleted, replaced, external, and outside-prefix proxy behavior requires real
  lifecycle evidence.
- Dense double capture must remain under the dispatcher deadline and heartbeat
  threshold.
- Strong-reference fallback cleanup and complete non-mutation require pinned
  runtime proof.

## Scope assessment

The feature remains appropriately narrow: one internal method, one strict
request model, one adapter, existing identities, and no public tool or
production dependency. Only planning/review documents are present. No
production files were edited, no tests were run, and FreeCAD was not launched.

## Plan recommendation

Implementation must wait until returned-edge cap ordering, outside-target
handle ownership/reuse, and the executable `OutList` type contract are
explicit.

**FIX PLAN BEFORE IMPLEMENTATION**
