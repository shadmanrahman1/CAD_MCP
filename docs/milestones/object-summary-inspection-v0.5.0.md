# Object Summary Inspection v0.5.0

## Scope

006D adds one authenticated, internal, read-only bridge method:

```text
document.list_objects
```

It returns a bounded native-order prefix of the active FreeCAD document's
objects as canonical frozen `ObjectSummary` values inside
`ObjectSummaryCollection`. It does not expose a public MCP document or object
tool.

## Request Contract

`params` must be present and exactly `{}`. Invalid parameters return the
non-retryable bridge error `INVALID_DISPATCH_PARAMS` before operation lookup,
dispatcher queue insertion, Qt signal emission, FreeCAD access, lifecycle
access, or identity allocation.

## Frozen Schema

The collection schema is frozen as:

```text
object-summary-collection/0.1
```

Fields:

- `schema_version`
- `document_id`
- `snapshot_id`
- `identity_session_id`
- `total_object_count`
- `objects`
- `page`
- `truncation`
- `ordering`
- `relationship_scope`

Collection invariants:

- IDs use the frozen `doc_`, `snap_`, `ids_`, and nested `obj_` grammar.
- Every nested object shares the collection document and snapshot IDs.
- Nested object IDs are unique.
- `page.limit=500`, `pagination_supported=false`, and `next_cursor=null`.
- Returned count equals the nested object count and cannot exceed the total.
- Complete results have no truncation details.
- Partial results report exact omitted count and object-limit truncation.
- Empty documents return zero objects and are not truncated.

## Object Honesty

006D freezes these nested values:

```text
has_shape = null
status = unknown
parent_ids = []
child_ids = []
dependency_ids = []
dependent_ids = []
property_categories = []
```

The collection uses:

```text
ordering = document_native
relationship_scope = not_inspected
```

`relationship_scope=not_inspected` means 006D performed no hierarchy,
dependency, group, or relationship traversal. Empty arrays do not assert that
relationships are absent.

## Capture And Ordering

All FreeCAD reads run on the GUI thread. The adapter performs at most two
bounded attempts and acquires `document.Objects` exactly once in each capture
phase. It derives count and the at-most-500 prefix from those acquired native
collections, compares document/object scalars and exact proxy membership, and
revalidates lifecycle state before prepared completion.

The returned prefix preserves `document.Objects` native order. 006D does not
sort, traverse, or synthesize object relationships.

## Count And Byte Truncation

Two independent ceilings apply:

1. At most 500 objects are inspected and eligible for return.
2. The canonical response line is at most 65,536 UTF-8 bytes including the
   newline.

The adapter selects the largest native prefix that fits both ceilings.
Truncation metadata reports exact total, returned, and omitted counts. A known
oversize typed response performs zero writes.

## Generation Coordinator

One `BridgeGenerationStateCoordinator` owns one immutable generation state for
document/object lifecycle records, identity mappings, tombstones, issued IDs,
and the active generation marker. Mutations build complete replacement states
and commit through one compare-and-swap-style coordinator operation.

The only nested lock order is:

```text
dispatcher completion lock
    -> generation coordinator lock
```

No FreeCAD API, random source, schema validation, encoding, Qt operation,
socket write, or logging occurs under the coordinator lock.

## Lifecycle And Identity

One combined observer handles:

```text
slotCreatedObject
slotDeletedObject
slotChangedObject
slotDeletedDocument
```

Wrong-thread, ambiguous, unmatched, duplicate, or unsafe object lifecycle
events fail object inspection closed without removing frozen handshake,
dispatcher probe, or 006C document inspection.

Within one bridge generation:

- the same live document keeps one `document_id`;
- the same live object and lifecycle epoch keep one `object_id`;
- label-only changes preserve object identity;
- Name lifecycle notifications rotate object identity;
- delete/recreate receives a new epoch and object ID;
- each successful collection gets a fresh `snapshot_id`.

Stop/Start creates fresh server, dispatcher, coordinator, observer, identity
session, document IDs, object IDs, and snapshot namespace. Detached callbacks
and old-generation results cannot affect the new generation.

## Prepared Completion

Successful adapters return `PreparedDispatchResult` containing canonical
domain data, exact encoded bytes, a complete proposed next state, and a
prevalidated conflict outcome. Dispatcher completion serializes deadline,
Stop, generation validation, state commit, result publication, and waiter
notification.

If timeout or Stop wins, the prepared state is discarded and no newly
prepared ID is published. If coordinator revision changed, the sanitized
identity-conflict outcome is returned without committing the stale state.

## Response Encoding

Preparation and socket writing share:

```python
json.dumps(
    envelope.model_dump(mode="json"),
    separators=(",", ":"),
    ensure_ascii=True,
    allow_nan=False,
).encode("utf-8") + b"\n"
```

The writer verifies prepared-byte parity, enforces the exact line ceiling,
and uses one `sendall`. Transport failure does not produce a second response.

Domain success and inspection errors remain top-level
`InspectionResultEnvelope`. Authentication, validation, dispatcher, timeout,
and shutdown failures remain the unchanged bridge `ResponseEnvelope`.

## Real FreeCAD Result

Final result: `PASS`

Environment:

- Microsoft Windows 11 Home Single Language, x86_64
- FreeCAD 1.1.1
- Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3
- Qt 6.8.3
- Bridge 0.1.0 / protocol 0.1

Functional results:

- no-active, empty, one-object, heterogeneous, label-rename, delete/recreate,
  active-switch, and Stop/Start fixtures passed;
- 100/100 sequential inspections passed with stable object identities and 100
  unique snapshots;
- 12/12 concurrent inspections passed with correct correlation, stable shared
  identities, unique snapshots, and no deadlock;
- callbacks, document/object association, GUI-thread handling, close/delete
  invalidation, detach, ordering, and old-generation isolation passed;
- all supported non-mutation observations matched exactly.

High-count results:

| Fixture | Elapsed | Total | Returned | Omitted | Response bytes | Max heartbeat gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 objects | 0.494835 s | 500 | 160 | 340 | 65,139 | 500 ms |
| 501 objects | 0.446227 s | 501 | 160 | 341 | 65,139 | 407 ms |

The heartbeat interval was 50 ms and the request deadline was 2.0 seconds.
Nine monotonic gap samples are retained in evidence. One stable attempt
executed exactly two `document.Objects` acquisition sites.

Byte-boundary results:

- installed real prefix: 160 of 500 at 65,139 bytes;
- next prefix: 161 of 500 at 65,543 bytes and therefore rejected;
- exact writer line: 65,536 bytes, one write;
- one-byte-over line: 65,537 bytes, zero writes.

## Evidence

Evidence is stored under:

```text
tests/evidence/object-summary-inspection/
```

Sixteen JSON files and one manual report pass the strict release validator.
The context-aware scan covers all 17 artifacts and excludes only exact frozen
IDs before checking long base64url text. It found no unexpected credential,
authorization, local-path, stack-trace, object-representation, memory-address,
64-hex, or long-base64url match.

## Non-mutation

Before/after evidence matched for:

- active and open document state;
- document Name and Label;
- object count and native membership order;
- object Name, Label, TypeId, and Visibility;
- modified state;
- GUI selection;
- active workbench.

The inspection operation made zero forbidden getter calls and changed no
supported observable. Precise recompute and undo/transaction states remain
`not_observable` because no reviewed read-only FreeCAD 1.1.1 source exists;
inspection never called recompute or changed a transaction.

## Verification

Pre-freeze verification:

```text
ruff check: passed
ruff format --check: passed, 65 files
pyright: 0 errors, 0 warnings, 0 informations
pytest: 410 passed
focused 006D/shared: 125 passed
frozen 006C/shared: 188 passed
packaging/loader: 11 passed
evidence plus packaging gate: 20 passed
strict evidence validator: passed
staged add-on build: passed twice
critical source/staged parity: 11 of 11
installed/staged parity: 29 files
```

Independent freeze review:

```text
docs/reviews/006d-object-summary-inspection-runtime-review-09.md
READY TO FREEZE 006D
```

## Review History

- Reviews 01-03 required implementation and evidence-gate corrections.
- Review 04 recommended `READY FOR REAL GUI SMOKE`.
- Reviews 05-06 required scan-path packaging guard corrections.
- Review 07 restored `READY FOR REAL GUI SMOKE`.
- Runtime Review 08 required recomputable real measurements, strict checked-in
  evidence tests, pinned runtime validation, and coherent status.
- Runtime Review 09 found all Review 08 findings resolved and recommended
  `READY TO FREEZE 006D`.

## Known Limitations

- No public MCP object or document tool exists.
- No relationship, hierarchy, group, dependency, property, Shape, geometry,
  topology, expression, or recompute inspection exists.
- Returned object prefixes may be below 500 when the exact byte ceiling wins.
- Pagination is not supported.
- Active-switch, object-deletion, and timeout-at-prepared-commit exact timing
  races may be recorded as `not_reproduced` only when their deterministic fake
  barriers pass. The final active-switch fixture produced a stable success.
- Precise recompute and undo/transaction states are not observable in the
  reviewed runtime.

## Explicit Non-goals

- No CAD mutation, selection/visibility change, save, open, export, recompute,
  transaction, undo, or redo.
- No arbitrary Python, shell, filesystem, process, macro, screenshot, or
  network RPC.
- No database, persistent identity, graph memory, CAD-IR, RAG, ForgeBench
  golden, or imported external Work pack.

## Deferred 006E Work

006E may plan read-only relationship and dependency inspection, direct
dependency IDs, and dependency graph generation. It must preserve the frozen
006D identities, native ordering, byte ceiling, prepared completion, and
read-only/no-public-tool boundaries unless a later reviewed milestone changes
them. No 006E implementation is included here.
