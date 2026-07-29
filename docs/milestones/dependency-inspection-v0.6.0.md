# Dependency Inspection v0.6.0

## Scope

006E adds one authenticated, internal, read-only bridge method:

```text
document.get_dependency_graph
```

The method inspects only the active FreeCAD document. Its `params` member is
required and must be exactly `{}`. It exposes no public MCP document or graph
tool and adds no CAD mutation.

## Frozen Contract

006E reuses the frozen `DependencyGraphSummary` unchanged:

```text
dependency-graph/0.1
```

Nodes reuse 006D document and object identities. Each successful inspection
receives a fresh snapshot ID. The graph declares:

```text
edge_direction = dependent_to_dependency
relation = depends_on
ordering = object_id_ascending
```

Graph-domain success and errors use top-level `InspectionResultEnvelope`.
Authentication, validation, dispatcher, timeout, Stop, and shutdown failures
use the unchanged bridge `ResponseEnvelope`.

## Edge Semantics

One returned edge means exactly:

```text
During one stable GUI-thread capture, target occurred in source.OutList using
FreeCAD's default non-recursive document-DAG link view.
```

Source is the dependent and target is the dependency. 006E does not claim
transitive closure, containment, group semantics, PartDesign feature order,
App::Link cause, expression cause, geometry, topology, or design intent.

Pinned FreeCAD 1.1.1 returned exact built-in `list` values for `OutList`.
Production does not read `InList`, recursive getters, Group, Body, Origin,
Shape, properties, expressions, or geometry.

## Capture And Bounds

All FreeCAD reads and proxy comparisons run on the GUI thread. Capture uses at
most two attempts and compares exact active-document, object-membership,
lifecycle, scalar, and direct-relation fingerprints before preparing a result.

The hard ceilings are:

- 500 returned nodes;
- 2,000 returned edges;
- 500 references from one source;
- 4,096 references in one capture phase;
- 65,536 UTF-8 response bytes including the newline.

Native document order chooses the candidate prefix. Wire nodes and edges are
sorted by frozen opaque IDs. Node count is maximized first, then the canonical
edge prefix is fitted under the exact byte ceiling. Returned edges are
deduplicated, contain no self-edge, and always have two returned endpoints.

Same-document targets outside the retained prefix contribute to honest omitted
edge counts but receive no object ID. Relations from omitted source nodes are
unknown and are not counted.

## Identity And Lifecycle

006E reuses the immutable bridge-generation coordinator, document/object
lifecycle observer, and prepared completion path from 006D.

Within one generation:

- the same live document keeps one document ID;
- the same live object and lifecycle epoch keep one object ID;
- Label changes preserve object identity;
- a valid Name lifecycle callback rotates object identity;
- delete/recreate receives a new lifecycle epoch and object ID;
- each success receives a fresh snapshot ID.

FreeCAD 1.1.1 emits a valid Label change before `slotCreatedObject` for newly
created objects. The lifecycle implementation accepts exactly that proven
same-proxy, same-document sequence once. Stale, duplicate, mismatched,
wrong-thread, closed-document, deleted-object, and ambiguous callbacks fail
object inspection closed.

Exact tombstones and recreate candidates retain provenance until generation
teardown. Provenance is never evicted to make room; exhaustion fails the
affected inspection capability closed. Stop/Start creates fresh server,
dispatcher, coordinator, observer, identity session, document IDs, and object
IDs. Old callbacks and late results cannot affect the new generation.

## Prepared Completion And Cleanup

Candidate and outside-target proxy references have explicit one-owner cleanup
leases. Preparation, retry, conflict, timeout, Stop, abandonment, and
construction failure clear provisional references without committing prepared
IDs.

Dispatcher terminal completion remains the only state-commit path. The only
nested lock order is:

```text
dispatcher completion lock
    -> generation coordinator lock
```

No FreeCAD, Qt, random generation, schema validation, encoding, socket write,
logging, or proxy work occurs while the coordinator lock is held.

## Real FreeCAD Result

Final result: `PASS`

Environment:

- Microsoft Windows 11, x86_64
- FreeCAD 1.1.1
- Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3
- Qt 6.8.3
- protocol 0.1

Functional results:

- no-active, empty, isolated, one-edge, heterogeneous, PartDesign, group,
  App::Link, direct-chain, duplicate-dedup, and restart fixtures passed;
- 100/100 sequential requests passed with stable document/object identities,
  unique snapshots, and no deadlock;
- 12/12 concurrent requests passed with exact correlation, stable identities,
  unique snapshots, and no deadlock;
- Label preservation, Name callback invalidation, delete/recreate rotation,
  GUI-thread callbacks, wrong-thread fail-closed behavior, observer detach,
  repeated Stop, restart, and old-generation isolation passed.

Bounds:

| Fixture | Elapsed | Native | Returned | Response bytes | Max heartbeat gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| High node | 1.333056 s | 501 nodes | 500 nodes | 64,033 | recorded |
| High edge | 1.212713 s | 2,001 edges | 466 edges | 65,514 | 750 ms |

The request deadline remained 2.0 seconds. In the high-edge fixture, the
frozen verbose wire schema reached the exact response-byte ceiling before it
could carry 2,000 edges. Evidence therefore records:

```text
status = not_reproduced
reason_code = response_byte_ceiling_precedes_edge_limit
```

This is not an untested edge cap. Deterministic automated tests cover the exact
2,000/2,001 edge boundary. The pinned runtime created 2,001 direct relations,
returned the largest fitting 466-edge prefix, and honestly reported 1,535
omitted edges.

Measured adjacent candidate responses were:

- 65,514 bytes: accepted;
- 65,636 bytes: rejected.

## Non-mutation

Before/after evidence matched exactly for:

- active and open document state;
- document Name and Label;
- object count and native membership order;
- object Name, Label, TypeId, and Visibility;
- direct relationship fingerprint;
- modified state;
- GUI selection;
- active workbench.

Precise recompute and undo/transaction states remain `not_observable` because
no reviewed read-only FreeCAD 1.1.1 source exists. Dependency inspection did
not call recompute or open/change a transaction.

## Evidence

Evidence is stored under:

```text
tests/evidence/dependency-inspection/
```

Twenty-seven JSON artifacts and one manual report pass the strict release
validator. The context-aware scan excludes only exact frozen opaque IDs before
checking for credential markers, authorization text, local paths, stack
traces, memory addresses, 64-hex strings, and long secret-like text. A
regression proves that excluding opaque IDs does not hide real address-like
text in another field.

Final cleanup:

- bridge listener count: zero;
- FreeCAD process count: zero;
- credential-controller process count: zero;
- observer detached;
- repeated Stop safe.

## Verification

Pre-freeze verification:

```text
git diff --check: passed
ruff check: passed
ruff format --check: passed, 74 files
pyright: 0 errors, 0 warnings, 0 informations
pytest: 512 passed
evidence-validator tests: 11 passed
packaging/loader: 11 passed
strict evidence validator: passed
staged add-on build: passed twice
source/staged parity: 32 files, zero differences
staged/installed code parity: 32 files, zero differences
backup-like dist directories: zero
```

## Review History

- Plan Reviews 01-07 resolved envelope, semantic, bounds, cleanup ownership,
  and real-runtime evidence requirements.
- Code Review 01 and Focused Reviews 02-07 found and drove narrow lifecycle,
  provenance, cleanup, and loader-mode corrections.
- Focused Review 08 found no remaining Critical, High, Medium, or Low findings
  and recommended `READY FOR REAL GUI SMOKE`.
- Runtime Review 03 found no remaining Critical, High, Medium, or Low findings
  and recommended `READY TO FREEZE 006E`:
  `docs/reviews/006e-dependency-inspection-runtime-review-03.md`.

## Freeze

006E is frozen by annotated tag:

```text
dependency-inspection-v0.6.0
```

No push is part of this freeze.

## Known Limitations

- No public MCP dependency tool exists.
- No pagination or cursor exists.
- A truncated graph cannot support absence claims for omitted nodes, omitted
  relations, or uninspected sources.
- Edge cause is not classified beyond direct default `OutList` membership.
- The exact 2,000-edge runtime wire result cannot coexist with the 65,536-byte
  ceiling under the frozen verbose schema; the lower byte ceiling wins.
- Precise recompute and undo/transaction states are not observable in the
  reviewed runtime.

## Deferred Work

- public MCP graph tools;
- caller-selected roots, filters, cursors, and persistent snapshots;
- parent/child, group, Body/Origin, assembly, App::Link, expression, and
  transitive semantics;
- detailed properties, geometry, topology, and CAD-IR graph integration;
- mutation impact execution, transactions, validation, and rollback;
- ForgeBench promotion.
