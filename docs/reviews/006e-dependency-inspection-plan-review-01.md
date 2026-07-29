# 006E Dependency Inspection Plan Review 01

## Critical findings

None.

## High findings

### H1 - Separate revision invalidation from identity invalidation

- **Severity:** High
- **Exact plan section:** `Object/lifecycle integration`
- **Concrete failure:** Current `mark_object_changed()` ignores non-`Name`
  callbacks, while its `Name` transition both increments revision and removes
  identity entries. Simply broadening that transition to every property would
  rotate IDs after Label or unrelated changes, violating frozen label-stable
  identity.
- **Minimal correction:** Specify separate transitions: every valid callback
  advances revision; only `Name` invalidates object identity; all other
  properties preserve lifecycle epochs and `object_entries`.
- **Regression test:** Label and unrelated callbacks must conflict with a
  prepared graph yet preserve the ID across subsequent graph/list calls;
  `Name` must conflict and rotate the ID without reading the changed property.

### H2 - Define the final-prefix edge universe

- **Severity:** High
- **Exact plan section:** `Truncation model`
- **Concrete failure:** The algorithm counts links from retained sources, but
  the later `omitted_edge_count` text can be read to cover all captured
  sources. If byte fitting removes captured source nodes, their inspected
  edges are either incorrectly counted, making the count partly global, or
  silently excluded contrary to the stated arithmetic.
- **Minimal correction:** Define a formal known-edge universe for each proposed
  final node prefix. Only links from final retained sources participate:
  `omitted_edge_count = known canonical edges - returned edges`, with explicit
  target, 2,000-edge, and byte-limit categories.
- **Regression test:** Force byte truncation to remove a source that has
  several links and prove its links do not affect edge count/flag, while
  retained-source links to omitted targets do.

### H3 - Prove outside-prefix target lifecycle without assigning an ID

- **Severity:** High
- **Exact plan sections:** `Edge semantics and identity`,
  `Snapshot consistency algorithm`
- **Concrete failure:** A source among the first 500 can point to object 501.
  The plan reads and probes only the candidate prefix but simultaneously
  requires exact lifecycle mapping, stale detection, final revalidation, and a
  known omitted-edge count for that target. `Document` equality alone cannot
  prove current membership, and `PreparedObjectBatch` contains only candidate
  objects.
- **Minimal correction:** Define bounded non-node target handling:
  acquire/discard a provisional lifecycle handle, capture sanitized `Name`,
  verify `document.getObject(Name) is target` in both phases and final
  revalidation, allocate no target ID, and cap all retained target references.
- **Regression test:** In a 501-object document, make a retained source depend
  on object 501; verify one known omission, no dangling edge, no object-501
  identity commit, bounded reads, and stale/delete replacement failure.

## Medium findings

### M1 - Include defensive dispatcher validation

- **Severity:** Medium
- **Exact plan sections:** `Request schema`, `Expected files`
- **Concrete failure:** The production file list omits `gui_dispatcher.py`.
  Its defensive validator recognizes only the existing methods; direct
  submission of the registered graph method with extra fields would reach the
  operation.
- **Minimal correction:** Add the graph request validator to
  `_validate_dispatch_payload` and list `gui_dispatcher.py` as an expected
  change.
- **Regression test:** Direct dispatcher submissions with missing,
  non-object, or nonempty params must fail before operation lookup, enqueue,
  Qt emit, or identity access.

### M2 - Record the lifecycle transition in the actual ADR

- **Severity:** Medium
- **Exact plan sections:** `Frozen baseline`, `Existing architecture`,
  `Expected files`
- **Concrete failure:** The frozen record is
  `ADR-0003-prepared-inspection-generation-state.md`. The plan changes
  callback revision semantics and generation-state behavior without listing an
  ADR update, contrary to `AGENTS.md`.
- **Minimal correction:** Update the actual ADR or add a successor ADR,
  documenting revision-versus-identity invalidation, target lifecycle
  handling, and unchanged lock order.
- **Regression test:** Add a documentation-link guard plus lifecycle tests that
  enforce the recorded transition rules.

### M3 - Make OutList extraction mechanically bounded

- **Severity:** Medium
- **Exact plan sections:** `Node/edge bounds`,
  `Snapshot consistency algorithm`
- **Concrete failure:** "Validate collection type/length" does not define
  bounded extraction of `OutList`. An implementation could materialize or
  iterate an untrusted sequence before enforcing 500/4,096, defeating the
  stated work limits.
- **Minimal correction:** Require one `len()` validation followed by exactly
  indexed reads up to that length; reject unsized, iterator-only,
  inconsistent-length, boolean-length, and over-limit values without
  materialization.
- **Regression test:** Hostile iterables, lying sequences, index failures, and
  exact 500/501 and 4,096/4,097 boundaries.

### M4 - Plan a strict recomputing evidence validator

- **Severity:** Medium
- **Exact plan section:** `Evidence plan`
- **Concrete failure:** No named strict validator or recomputable cross-file
  contract is specified. The frozen 006D gate required a checked-in validator
  that recomputed counts, sizes, timings, and status rather than trusting
  recorded PASS text.
- **Minimal correction:** Plan
  `scripts/validate_dependency_inspection_evidence.py` and its tests, pinning
  runtime/method/schema and recomputing ordering, dangling-edge checks,
  truncation arithmetic, byte lengths, identity continuity, latency samples,
  cleanup, and allowed `not_reproduced` cases.
- **Regression test:** Mutated fixtures with false counts, wrong versions,
  missing high-edge status, inconsistent timing, dangling edges, or false PASS
  must fail validation.

### M5 - Make the evidence scan context-aware

- **Severity:** Medium
- **Exact plan section:** `Evidence plan`
- **Concrete failure:** A case-insensitive scan including
  `manual-test-report.md` will match the forbidden literals printed in the
  report's own scan specification. A blanket exclusion would create a leakage
  blind spot.
- **Minimal correction:** Use the frozen context-aware approach: construct
  sensitive patterns from fragments inside the report, scan every artifact,
  and allow only exact frozen opaque-ID forms before long-base64 checking.
- **Regression test:** The clean report must pass while planted tokens, paths,
  reprs, addresses, or long secret-like strings in JSON or unapproved report
  text fail.

## Low findings

### L1 - Preserve writer re-encoding and equality verification

- **Severity:** Low
- **Exact plan section:** `Exact byte-size enforcement`
- **Concrete failure:** "Send those bytes directly" conflicts with the frozen
  writer, which independently re-encodes, verifies equality, checks size, and
  sends the equal canonical result. Literal implementation could bypass parity
  validation.
- **Minimal correction:** State that the prepared line is supplied for
  equality verification; preserve independent re-encoding and zero-write
  mismatch behavior.
- **Regression test:** Equal prepared bytes produce one `sendall`; mismatched
  or oversized prepared bytes produce zero writes.

## Positive observations

- The single internal method and exact `{}` request keep the surface
  appropriately narrow.
- Reusing frozen `DependencyGraphSummary`, IDs, envelopes, limits, ordering,
  direction, and relation literals is correct.
- `source=dependent`, `target=dependency`, and default non-recursive `OutList`
  membership are precise without inventing containment or design semantics.
- Native-prefix selection followed by object-ID wire sorting correctly
  reconciles random opaque IDs with deterministic schema ordering.
- Two-phase capture, final revalidation, prepared completion, exact encoding,
  Stop isolation, sanitation, and non-mutation are first-class requirements.
- Packaging recognizes that the adapter must enter the staged manifest and
  that no public MCP tool is added.

## Required plan changes

1. Split callback revision invalidation from `Name`-only identity invalidation.
2. Define the edge universe and truncation equations for every final node
   prefix.
3. Specify bounded lifecycle and membership handling for targets outside the
   candidate prefix.
4. Define strict indexed `OutList` extraction and retained-reference limits.
5. Add dispatcher validation and the actual ADR update to expected production
   files.
6. Add a strict, negative-tested evidence validator and context-aware
   sanitation scan.
7. Correct the writer wording and make real high-edge evidence either
   mandatory or explicitly `not_reproduced`.

## Real-FreeCAD-only risks

- FreeCAD 1.1.1 must confirm that default `OutList` is direct, non-recursive,
  sized/indexable, and stable for Body, Group, PartDesign, expression, and
  App::Link fixtures.
- Callback property names, GUI-thread delivery, edit timing, and observer
  detach behavior remain runtime facts.
- Deleted, external, and outside-prefix targets may expose proxy lifetime or
  `Document`/`getObject` behavior not reproducible in fakes.
- Two captures across 500 sources and near 4,096 references must remain below
  the two-second deadline and heartbeat threshold.
- `OutList`, membership, and lifecycle reads must be shown not to alter
  modified, recompute, transaction, selection, visibility, or workbench state.
- Strong-reference fallback and Stop/old-generation cleanup require
  pinned-runtime leak and stale-callback evidence.

## Scope assessment

The proposed feature scope is appropriate: one read-only internal method, one
request model, one adapter, and existing schemas and identity machinery. The
only material cross-cutting expansion is all-property callback revision
behavior; it is acceptable only after the transition is explicit and recorded
architecturally. No production dependency or public-tool expansion is
justified.

This was a static read-only review at frozen HEAD
`1275d5fc915f12d69133d7886479d79817a391a3`. No files were edited, no tests were
run, and FreeCAD was not launched.

## Plan recommendation

The plan has a strong foundation, but the identity transition, target
lifecycle model, and truncation arithmetic must be corrected before
implementation can safely begin.

**FIX PLAN BEFORE IMPLEMENTATION**
