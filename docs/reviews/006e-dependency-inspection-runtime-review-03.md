# 006E Dependency Inspection Runtime Review 03

## Critical Findings

None.

## High Findings

None.

## Medium Findings

None.

## Low Findings

None.

## Runtime Contract Review

The checked evidence supports the narrow 006E contract:

- one internal method, `document.get_dependency_graph`;
- exact required `{}` parameters;
- unchanged frozen `DependencyGraphSummary`;
- top-level inspection envelopes for graph-domain outcomes;
- unchanged bridge envelopes for transport, validation, dispatcher, timeout,
  Stop, and shutdown failures;
- no public MCP dependency tool;
- no CAD mutation.

Pinned FreeCAD 1.1.1 returned exact built-in `list` values for `OutList`.
Evidence and production scope agree that an edge means only direct default
non-recursive `source.OutList` membership, with source dependent and target
dependency. No containment, group, feature-order, App::Link-cause, expression,
geometry, topology, or transitive claim is promoted.

## Evidence Review

The strict validator recomputes:

- frozen response schemas;
- node/edge ordering and uniqueness;
- no self-edge or dangling endpoint;
- native-index relationship fingerprints;
- truncation and omission arithmetic;
- response-line byte counts;
- identity stability and snapshot freshness;
- restart identity rotation and old-generation isolation;
- non-mutation observation equality;
- required report gates;
- context-aware sanitation over all artifacts.

The opaque-ID scan exclusion is boundary-delimited to exact frozen IDs. Its
regression proves that a longer `obj_`-prefixed secret-like value remains
detectable and that real address-like text outside an opaque ID is still
rejected.

The evidence inventory contains 27 required JSON artifacts and one manual
report. Strict validation passes, and all 11 validator regression tests pass.

## Bounds Decision

The high-node result is reproducible and honest:

```text
501 native nodes
500 returned nodes
64,033 response bytes including newline
```

The pinned high-edge fixture created 2,001 direct native relations. The
65,536-byte response ceiling preceded the 2,000-edge count ceiling:

```text
466 returned edges
1,535 omitted edges
65,514 accepted bytes
65,636 next-candidate bytes
```

Recording the edge-count runtime status as `not_reproduced` with
`response_byte_ceiling_precedes_edge_limit` is correct. Claiming a 2,000-edge
runtime wire result would contradict the frozen verbose edge schema and byte
ceiling. The exact 2,000/2,001 count boundary remains covered by deterministic
automated tests; the real fixture independently proves 2,001 native relations,
byte-first truncation, omission arithmetic, and the adjacent wire boundary.

## Lifecycle And Cleanup Review

The final lifecycle design retains exact closed-document, deleted-object, and
recreate-candidate provenance. It checks exact proxy/tombstone state before
mutable Name/Document classification, requires exact live membership for
changed callbacks, consumes recreate provenance once, and fails the affected
inspection capability closed on ambiguity or provenance exhaustion.

Prepared candidate and outside-target references retain one cleanup owner
through success, retry, conflict, timeout, Stop, abandonment, and preparation
failure. Dispatcher completion remains the sole generation-state commit path.

Real evidence confirms:

- Label change preserves object identity;
- controlled real-proxy Name callback invalidates identity on the GUI thread;
- delete/recreate receives a new object ID;
- wrong-thread callback fails object capability closed;
- Stop detaches the observer;
- Stop/Start creates fresh coordinator, dispatcher, server, observer, identity
  session, document ID, and object ID;
- old-generation callbacks/results do not affect the new generation;
- repeated Stop and subsequent restart remain safe;
- final listener, FreeCAD process, and credential-controller counts are zero.

## Non-mutation Review

The checked before/after maps are identical for active/open document state,
document Name/Label, object count, native membership order, object scalar
inventory, direct relationship fingerprint, modified state, GUI selection, and
active workbench. Recompute and undo/transaction state are honestly marked
`not_observable`; the operation does not recompute or change a transaction.

## Verification Review

The final recorded gate is coherent:

```text
git diff --check: passed
ruff check: passed
ruff format --check: passed, 74 files
pyright: 0 errors, 0 warnings, 0 informations
pytest: 512 passed
evidence-validator tests: 11 passed
packaging/loader: 11 passed
strict evidence validator: passed
two staged builds: 32 files each, zero manifest drift
source/staged parity: 32 files, zero differences
staged/installed code parity: 32 files, zero differences
backup-like dist directories: zero
```

Runtime-created installed `__pycache__` files are not source-of-truth add-on
files and are correctly excluded from code parity.

## Residual Risks

- FreeCAD 1.1.1 exposes no supported document-object Name rename operation in
  this smoke fixture. Name invalidation was therefore exercised by a
  controlled production-observer callback with the real live proxy on the GUI
  thread, while deterministic tests cover callback ordering and stale-proxy
  cases.
- The frozen verbose edge representation cannot carry 2,000 edges under the
  frozen 65,536-byte line ceiling. The byte ceiling is the expected earlier
  bound, and evidence must continue to avoid claiming otherwise.
- Exact FreeCAD proxy callback ordering remains pinned-runtime behavior and
  should be revalidated before claiming support for another FreeCAD release.

These are documented limitations, not blockers for the narrow pinned 006E
milestone.

## Recommendation

READY TO FREEZE 006E
