# Issue 006D ExecPlan: Object Summary Inspection

## Purpose

Plan the next narrow read-only milestone after frozen 006C: one authenticated
internal bridge method that lists a bounded prefix of the active FreeCAD
document's objects as frozen `ObjectSummary` values.

This is a planning artifact. It does not implement 006D, change production or
test code, launch FreeCAD, replace the installed add-on, expose a public MCP
tool, commit, tag, or freeze the milestone.

## Milestone status

006D implementation and pinned-runtime validation are complete.
`ObjectSummaryCollection` (`object-summary-collection/0.1`) is frozen for
milestone v0.5.0 after Runtime Review 09 recommended
`READY TO FREEZE 006D`.

Final evidence:

```text
tests/evidence/object-summary-inspection/
Final result: PASS
Strict evidence validator: PASS
Context-aware sanitation scan: PASS
```

## User and product value

006C answers "which document is active?" 006D should answer the next bounded
question: "which entries are present in the active document's native object
collection, and what safe summary metadata can be observed for each?"

The capability provides:

- opaque object identity tied to one bridge identity session;
- a deterministic, bounded object list for the active document;
- names, labels, type IDs, and scalar visibility as observed facts, with
  explicit unknown/not-inspected shape, status, and property-category fields;
- explicit truncation and exact total-count reporting;
- evidence that object enumeration is read-only before dependency, detailed
  property, public MCP, or mutation work begins.

The response must not imply that relationship or dependency analysis has
already happened.

## Frozen baseline

Repository baseline verified before this plan:

```text
branch: feat/006d-object-summary-inspection
HEAD: 62f66e36cab820837be29adce0e11d6a5293f8c4
tag at HEAD: active-document-inspection-v0.4.0
initial working tree: clean
006C: frozen
006D production code: absent
public MCP document tool: absent
CAD mutation capability: absent
```

Frozen architecture and behavior:

- `bridge.handshake`, `dispatcher.probe`, and `document.get_active` are the
  current bridge methods.
- `document.get_active` requires a present, exact `{}` params object.
- Domain success/errors use top-level `InspectionResultEnvelope`.
- Bridge/auth/request/dispatcher errors use `ResponseEnvelope` with
  `ErrorDetails`.
- `ResponseEnvelope.error` is not a domain-error union.
- All FreeCAD reads execute through the terminal-lifecycle Qt dispatcher.
- 006C creates a fresh document identity session and observer binding on every
  Bridge Start.
- Real FreeCAD 1.1.1 requires observer-backed clearable strong references for
  non-weakrefable document proxies.
- Stop -> Start creates fresh server, dispatcher, lifecycle, and identity
  generations.

Frozen 006B contracts that 006D must preserve:

- IDs are prefix plus exactly 22 base64url-safe ASCII characters:
  `doc_`, `obj_`, `snap_`, and `ids_`.
- `ObjectSummary` schema version is `object-summary/0.1`.
- `ObjectSummary` exact fields are:
  `schema_version`, `object_id`, `document_id`, `snapshot_id`,
  `internal_name`, `label`, `type_id`, `visibility`, `has_shape`, `status`,
  `parent_ids`, `child_ids`, `dependency_ids`, `dependent_ids`, and
  `property_categories`.
- `MAX_OBJECTS_PER_RESPONSE=500`.
- `MAX_PAYLOAD_BYTES=65_536`.
- `PageMetadata.pagination_supported=false` and `next_cursor=null`.
- `TruncationMetadata` is the frozen safe-partial-result metadata.
- `INSPECTION_LIMIT_EXCEEDED` is non-retryable.
- `InspectionResultEnvelope` currently recognizes only `DocumentSummary`,
  `ObjectSummary`, and `DependencyGraphSummary` success schemas.
- Current socket response writing does not enforce `MAX_PAYLOAD_BYTES`; 006D
  must add enforcement before any object-list response can be sent.

Previous automated and real-runtime evidence at the frozen baseline:

```text
ruff check: passed
ruff format check: passed
pyright: 0 errors
pytest: 341 passed
real FreeCAD controller: 18/18 checks passed
sequential document inspections: 100/100 passed
concurrent document inspections: 8/8 passed
```

## Work-artifact reconciliation

External Work files were read as advisory sources only from:

```text
F:\Skill_WORK\CODE\Open_CAD_work_artifacts
```

Consulted sources:

| Source | Planning contribution | Authority/disposition |
| --- | --- | --- |
| Cycle 2 `research/K002_FREECAD_CAPABILITY_AND_API_MAP.md` | Candidate object APIs: `doc.Objects`, `Name`, `Label`, `TypeId`, object state, `PropertiesList`, `ViewObject.Visibility`, `InList`, and `OutList`; E0/E4 effect cautions. | Advisory and explicitly unvalidated in pinned FreeCAD. Repository code and real 006C evidence remain authoritative. |
| Cycle 2 `skill_cards/K003_SKILL_CARDS_GUIDE.md` and three YAML cards | Useful heterogeneous fixture vocabulary: `Part::Box`, `PartDesign::Body`, Sketch, Pad, and Pocket. | All cards remain `draft_unvalidated`; no card procedure or correctness claim is imported. |
| Cycle 3 `knowledge/K004_SKILL_CARD_REVIEW_AND_VALIDATION_FRAMEWORK.md` | Independent review, non-skipping gates, exact evidence scope, and no status inflation. | Draft governance support only. |
| Cycle 3 `security/S003_PERMISSION_AND_HUMAN_APPROVAL_MODEL.md` and policy YAML | Bounded inspection is `M0_OBSERVE`; it must not require mutation approval or inherit mutation authority. | Draft policy. Existing repository authentication and method allowlists are authoritative. |
| Cycle 2 `benchmark/B002_EXECUTABLE_FORGEBENCH_SCHEMA.md` | Strict negative fixtures, immutable fixture identity, evidence completeness, and no false pass. | Non-production reference; no Work validator or schema is imported. |
| Cycle 3 `benchmark/B003_VALIDATOR_AND_GOLDEN_CAPTURE_PROTOCOL.md` | Separate schema, semantic, and real capture evidence; two-capture/independent-review discipline; candidate is not golden. | Draft protocol; 006D smoke evidence is not called a ForgeBench golden. |
| Cycle 3 `semantics/006C_PRODUCT_SEMANTICS_SUPPORT.md` | Atomic capture, no partial race result, explicit empty state, and before/after non-mutation evidence. | Historical plan support. Frozen 006C implementation and evidence supersede its unresolved and not-evidenced statements. |
| Cycle 3 Project Control, Decision Log, Workstream Matrix, QA Report, and Superseded Status Register | Status/evidence discipline and explicit Work/repository boundary. | Historical control snapshot. Repository HEAD supersedes its 006C review-pending and implementation-not-evidenced statements. |

Superseded statements:

- Work statements that 006C is review-pending or not implemented are
  superseded by commit `62f66e3`, tag `active-document-inspection-v0.4.0`, the
  006C milestone, final review, and real evidence.
- K002's candidate API status is not upgraded by this plan. Exact Python
  binding, callback thread, proxy identity, and getter behavior remain
  real-runtime questions.
- K003 object sequences are fixture ideas only. They are not validated feature
  histories and do not define the 006D wire contract.
- S003 placeholder capability names and field names are not repository method
  or schema names.
- B002/B003 validators and manifests are not repository-integrated and are not
  production dependencies.
- No Work ZIP, Office file, generated pack, schema, fixture, or validator is
  copied into this repository.

Additional upstream reconnaissance confirms that current FreeCAD source
contains Python document-observer callbacks named `slotCreatedObject`,
`slotDeletedObject`, `slotBeforeChangeObject`, and `slotChangedObject`, and
passes object proxies to them. This does not prove FreeCAD 1.1.1 callback
threading, exact callback order, or exact-proxy reuse; those remain real smoke
gates.

## Scope

006D adds exactly one internal bridge capability:

```text
document.list_objects
```

It includes:

- one strict empty request schema;
- one narrowly proposed object-list collection result schema;
- active-document-only object enumeration;
- runtime generation of frozen `ObjectSummary`;
- object identity scoped to the existing `IdentitySession`;
- object deletion/lifecycle invalidation;
- at most two GUI-thread capture attempts;
- native-order deterministic prefix selection;
- no cursor or offset;
- safe truncation under object-count and byte-size ceilings;
- shared exact response-line encoding and pre-send byte enforcement;
- strict structured errors;
- unit, fake-FreeCAD, bridge, lifecycle, packaging, and real-smoke plans;
- non-mutation and sensitive-output evidence.

## Explicit non-goals

006D does not add:

- a public MCP document or object tool;
- an MCP-side document client;
- object lookup by ID;
- one-object inspection;
- arbitrary filters, search, sort expressions, query languages, page size,
  cursor, offset, or continuation token;
- relationship, hierarchy, or dependency inspection;
- dependency graph generation;
- unrestricted property names or values;
- expressions, placements, dimensions, geometry, shape contents, topology,
  BREP, mesh, mass properties, screenshots, or CAD-IR;
- recompute, save, open, export, selection change, visibility change, command
  execution, transaction, undo/redo, or any other mutation;
- persistent identity, database, graph memory, snapshot store, or cache;
- arbitrary Python, macro, shell, filesystem, process, network, or plugin
  capability;
- import of external Work artifacts.

The frozen `ObjectSummary` relationship arrays are present because they are
part of the frozen object schema. In 006D they are intentionally empty and are
qualified by the proposed collection's fixed
`relationship_scope="not_inspected"`. Empty arrays therefore do not assert
that the object has no relationships. Relationship population is deferred.

## Existing architecture

```text
Bridge socket-handler thread
    -> RequestEnvelope/auth/method/params validation
    -> MainThreadDispatcher.submit(...)
Qt queued signal
    -> operation on the FreeCAD GUI thread
    -> active-document adapter
    -> document lifecycle and IdentitySession
Bridge handler
    -> typed domain result or bridge error
    -> canonical JSON response line
    -> loopback socket
```

Relevant current files:

- `packages/protocol/opencad_protocol/inspection.py` freezes
  `ObjectSummary`, `PageMetadata`, and `TruncationMetadata`.
- `packages/protocol/opencad_protocol/inspection_errors.py` freezes domain
  errors and the known-result registry.
- `apps/freecad_addon/OpenCADBridge/readonly_adapter.py` implements the 006C
  two-attempt active-document capture.
- `identity_session.py` atomically commits document/snapshot IDs only after a
  stable capture.
- `document_lifecycle.py` owns document observer-backed lifecycle epochs.
- `bridge_server.py` validates dispatched methods and separates bridge/domain
  envelopes.
- `gui_dispatcher.py` validates params before queue insertion and prevents
  stopped-generation reuse and late-result delivery.
- `commands.py` creates and clears all generation-owned runtime state.
- `scripts/build_freecad_addon.py` creates the self-contained staged add-on.

## Proposed architecture

```text
Socket handler
    -> validate document.list_objects params == {}
    -> submit one static dispatcher operation
GUI-thread operation
    -> capture active document and bounded object prefix twice
    -> collect temporary sanitized scalar summaries
    -> prove document/object lifecycles and stable membership
    -> prepare a provisional document/object/snapshot identity batch
    -> choose the largest native-order prefix that fits 65,536 bytes
    -> validate ObjectSummaryCollection and InspectionResultEnvelope
    -> atomically commit only IDs present in the chosen response
    -> return typed domain result
Socket handler
    -> validate the proposed collection result
    -> encode with the same canonical response-line encoder
    -> enforce byte ceiling again
    -> send one complete line
```

Architecture rules:

- No handler thread calls a FreeCAD App or Gui API.
- No live document/object/view proxy crosses the dispatcher boundary.
- Remote callers cannot register operations.
- The adapter reads at most the configured prefix and never reads arbitrary
  property values.
- Relationship extraction is not performed.
- Domain and infrastructure error envelopes remain separate.
- The generic `ResponseEnvelope` schema is unchanged.
- Existing frozen result schemas remain unchanged.
- The known-result registry gains only the proposed collection schema.

An ADR is required during implementation because object lifecycle identity,
byte-bounded collection truncation, and atomic batch allocation materially
extend ADR-0002.

## Method contract

Selected internal method:

```text
document.list_objects
```

Why this name:

- It follows existing `document.get_active` namespace/naming.
- The active document remains the target.
- "list" accurately describes a bounded collection response.
- `document.get_objects` could imply arbitrary lookup.
- `object.list_for_document` would introduce a new namespace without benefit.

Target:

- The active document is implicit and resolved on the GUI thread.
- No `document_id` is supplied. Requiring one would add stale-ID resolution and
  force a two-call client workflow before a public document client exists.
- No `snapshot_id` is supplied. Every successful call creates a fresh immutable
  snapshot identity; the repository does not persist snapshot contents or page
  contexts.

Only one new bridge capability is added. Object observer callbacks and any
private identity helpers are implementation internals, not remotely invokable
methods.

## Request schema

Proposed protocol symbols:

```text
DOCUMENT_LIST_OBJECTS_METHOD = "document.list_objects"
DocumentListObjectsRequest
```

`DocumentListObjectsRequest` accepts only an object with no keys:

```json
{}
```

Request wire example:

```json
{
  "protocol_version": "0.1",
  "request_id": "objects-001",
  "session_token": "<local session token>",
  "method": "document.list_objects",
  "params": {}
}
```

The `params` field must be present. Omitted params, `null`, arrays, strings,
numbers, booleans, or any object with a field return bridge-level
`INVALID_DISPATCH_PARAMS`, `retryable=false`, before:

- operation lookup;
- dispatcher lookup;
- queue or pending-table insertion;
- Qt signal emission;
- FreeCAD access;
- document/object lifecycle access;
- identity access;
- random-byte generation.

Malformed generic envelopes remain `INVALID_REQUEST`. Authentication is checked
before method-specific params are dispatched, matching 006C.

## Result schema

No frozen collection/page model can contain multiple `ObjectSummary` values.
`DependencyGraphSummary` is not reusable because it has graph nodes/edges,
different semantics, and no object-summary fields. A new narrow schema is
required.

```text
PROPOSED FOR 006D - NOT YET FROZEN
name: ObjectSummaryCollection
schema_version: object-summary-collection/0.1
```

Exact fields and serialization order:

```text
schema_version
document_id
snapshot_id
identity_session_id
total_object_count
objects
page
truncation
ordering
relationship_scope
```

Field contract:

| Field | Contract |
| --- | --- |
| `schema_version` | Fixed `object-summary-collection/0.1`. |
| `document_id` | Frozen `DocumentSessionId`; same value on every nested object. |
| `snapshot_id` | Frozen fresh `InspectionSnapshotId`; same value on every nested object. |
| `identity_session_id` | Frozen current `IdentitySessionId`. |
| `total_object_count` | Exact `len(document.Objects)` observed consistently for the successful attempt, bounded by `MAX_DOCUMENT_OBJECT_COUNT`. |
| `objects` | Tuple/list of 0 to `MAX_OBJECTS_PER_RESPONSE` canonical frozen `ObjectSummary` values. |
| `page` | Frozen `PageMetadata`; `limit=500`, `returned_count=len(objects)`, `pagination_supported=false`, `next_cursor=null`. |
| `truncation` | Frozen `TruncationMetadata`; no edge fields are used. |
| `ordering` | Fixed `document_native`. |
| `relationship_scope` | Fixed `not_inspected`; all four nested relationship arrays must be empty. |

Cross-field invariants:

- Every object belongs to `document_id` and `snapshot_id`.
- Object IDs are unique.
- Object order equals the captured native `document.Objects` prefix.
- `0 <= len(objects) <= total_object_count`.
- `total_object_count == 0` if and only if `objects` is empty on a
  non-truncated successful response. A non-empty document cannot return an
  empty successful prefix.
- `page.returned_count == len(objects)`.
- If `len(objects) == total_object_count`, truncation is false.
- If `len(objects) < total_object_count`, truncation is true,
  `object_limit_reached=true`, and
  `omitted_node_count == total_object_count - len(objects)`.
- `edge_limit_reached=false` and `omitted_edge_count=null`.
- `relationship_scope` cannot vary by request.
- All `parent_ids`, `child_ids`, `dependency_ids`, and `dependent_ids` are empty.
- Every nested 006D summary has `has_shape=null`, `status="unknown"`, and
  `property_categories=[]`. These restrictions belong to
  `ObjectSummaryCollection`; the frozen standalone `ObjectSummary` continues
  to accept every previously frozen alternative.
- Empty relationship arrays carry no positive or negative relationship fact.
  They mean only "not inspected" while attached to this collection envelope.
  Consumers must not detach a nested `ObjectSummary` and interpret those arrays
  as complete. Validators reject a missing/wrong scope and every non-empty
  relationship array.
- If one canonical object cannot fit the payload ceiling, return
  `INSPECTION_LIMIT_EXCEEDED`.

`object_limit_reached=true` means the effective object-result limit was reached,
whether the constraining limit was 500 objects or the shared serialized byte
ceiling. The exact omitted object count remains visible.

`InspectionResultEnvelope` is extended only by registering
`object-summary-collection/0.1` as a known canonical success result. Its wire
shape, failure shape, and existing result members do not change.

Successful exact wire example:

```json
{
  "protocol_version": "0.1",
  "request_id": "objects-001",
  "ok": true,
  "result": {
    "schema_version": "object-summary-collection/0.1",
    "document_id": "doc_A123456789012345678901",
    "snapshot_id": "snap_B123456789012345678901",
    "identity_session_id": "ids_C123456789012345678901",
    "total_object_count": 1,
    "objects": [
      {
        "schema_version": "object-summary/0.1",
        "object_id": "obj_D123456789012345678901",
        "document_id": "doc_A123456789012345678901",
        "snapshot_id": "snap_B123456789012345678901",
        "internal_name": "Box",
        "label": "Fixture box",
        "type_id": "Part::Box",
        "visibility": "visible",
        "has_shape": null,
        "status": "unknown",
        "parent_ids": [],
        "child_ids": [],
        "dependency_ids": [],
        "dependent_ids": [],
        "property_categories": []
      }
    ],
    "page": {
      "limit": 500,
      "returned_count": 1,
      "pagination_supported": false,
      "next_cursor": null
    },
    "truncation": {
      "truncated": false,
      "object_limit_reached": false,
      "edge_limit_reached": false,
      "omitted_node_count": null,
      "omitted_edge_count": null
    },
    "ordering": "document_native",
    "relationship_scope": "not_inspected"
  },
  "error": null
}
```

Truncated success changes only `objects`, `page.returned_count`, and:

```json
{
  "truncated": true,
  "object_limit_reached": true,
  "edge_limit_reached": false,
  "omitted_node_count": 37,
  "omitted_edge_count": null
}
```

## Object identity design

Object IDs:

- use frozen `ObjectSessionId` grammar;
- are scoped to one `IdentitySession`;
- are stable for the same currently live object and unchanged internal Name;
- survive Label changes;
- are invalidated by object deletion;
- are invalidated if internal Name changes;
- are not revived by Name reuse, Python proxy reuse, undo recreation, document
  close/reopen, or Bridge Stop -> Start;
- are never derived from `id()`, Name, Label, path, hash, repr, memory address,
  document index, object index, timestamp, or UUID text.

Proposed private object entry:

```text
object_id
document_id
object_ref
object_lifecycle_epoch
document_lifecycle_epoch
internal_name_at_assignment
generation_marker
```

The object map is owned by the existing `IdentitySession`, not a second
identity namespace. Lifecycle and identity facades share one private
`BridgeGenerationStateCoordinator` with one lock and one immutable
`_BridgeGenerationState`:

```text
active
revision
generation_marker
document_lifecycle_records
object_lifecycle_records
object_tombstones
document_lifecycle_available
object_lifecycle_available
document_entries
object_entries
issued_ids
```

The coordinator builds a complete replacement state before commit and changes
the current generation with one reference assignment. Observer callbacks also
copy and replace this same state under the coordinator lock. There are no
separate lifecycle and identity locks whose revisions can diverge.

The existing 006C document lifecycle/identity facades must use this coordinator
and the same prepared-result completion path while preserving their frozen
wire values, retryability, ID stability, and dispatcher histories. 006D must
not leave the current sequential mutable list/set path beside the atomic
object-batch path.

Resolution rules:

1. Assert the identity owner thread.
2. Probe document/object lifecycle handles against one coordinator revision.
3. Prove each returned object belongs to that exact document and is still in
   the stable captured prefix.
4. Reuse an entry only when its generation, document, document epoch, object
   lifecycle epoch, exact proxy, and internal Name all match.
5. Label is never part of identity.
6. If internal Name differs, retire the old entry and allocate a new object ID.
7. If an object lifecycle cannot be proven, fail the whole inspection with
   `FREECAD_INSPECTION_FAILED`.
8. Build a replacement generation state that omits dead, deleted,
   wrong-generation, closed-document, and stale-epoch entries.
9. Revalidate the coordinator base revision and all handles inside the atomic
   completion-to-coordinator commit section.

Object entries use weak references when real proxies support them. A clearable
strong reference is permitted only while the real object observer is attached
and healthy, mirroring the reviewed 006C document rule.

## Object lifecycle design

Extend the existing document lifecycle module into one generation-owned
`FreeCADLifecycleTracker` and one `FreeCADLifecycleObserverBinding` for both
document and object events. One combined observer gives document-close and
object-delete transitions one ordering model and avoids two observer bindings
disagreeing during Stop.

Required observer callbacks:

```text
slotCreatedObject(object)
slotDeletedObject(object)
slotChangedObject(object, property_name)
slotDeletedDocument(document)
```

Private object lifecycle states:

```text
PROVISIONAL -> LIVE -> DEAD
                    \-> UNAVAILABLE
PROVISIONAL --------> UNAVAILABLE
```

- `PROVISIONAL` is an exact proxy/document/epoch proof created by a stable
  listing attempt but not yet accepted.
- `LIVE` is a callback-created or accepted epoch that may back an identity
  entry.
- `DEAD` is terminal for that epoch; its references are cleared.
- `UNAVAILABLE` is a tracker capability failure. It exposes no proxy or ID and
  disables only `document.list_objects` for the generation.

Transition rules:

1. Existing objects are probed lazily as `PROVISIONAL` only after exact
   membership in the current document prefix is proven.
2. Accepted prepared commit changes selected provisional epochs to `LIVE` and
   installs their identity entries in one replacement
   `_BridgeGenerationState`.
3. `slotCreatedObject` creates a distinct `LIVE` epoch without minting an ID.
   Reuse of a Python proxy cannot reuse an old identity entry because the old
   epoch and entry were removed by its ordered delete.
4. `slotDeletedObject` is accepted only when it exactly matches the current
   `LIVE` proxy. One state replacement marks the epoch `DEAD`, removes its
   identity entry, retains its issued ID as permanently issued, clears every
   weak/strong reference, and records a bounded reference-free tombstone.
5. A duplicate/unmatched delete, delete-before-create, proxy/document mismatch,
   or any ambiguous/out-of-order callback changes object tracking to
   `UNAVAILABLE`. Duplicate delete is deliberately not claimed idempotent.
6. Same-proxy delete/recreate is supported only if pinned FreeCAD proves
   synchronous GUI-thread callback order and no stale callback can arrive after
   the corresponding create. Without that proof, observing the ambiguous
   sequence changes object tracking to `UNAVAILABLE`; no Name/repr/id fallback
   is allowed.
7. `slotDeletedDocument` removes all object identity entries for that exact
   document, marks their epochs dead, clears every retained object reference,
   then invalidates the document epoch in one state replacement.
8. `slotChangedObject(..., "Label")` does not invalidate identity.
9. A proven internal-Name change retires the identity entry. Stable-capture and
   commit-time Name comparison remain authoritative because Name mutability and
   callbacks are pinned-runtime questions.
10. Unknown property callbacks read no arbitrary value and do not alter
    identity.
11. A callback after detach or from an old generation is ignored without
    touching current state. A current-generation callback on the wrong thread
    atomically marks only object tracking `UNAVAILABLE` without dereferencing
    the proxy.
12. A failed/discarded attempt removes all provisional records and nonweak
    references it created. After byte-prefix selection, unselected new
    provisional records are removed before prepared completion. Pre-existing
    valid LIVE records are preserved.

Lifecycle memory bounds:

```text
maximum current object records: MAX_DOCUMENT_OBJECT_COUNT
maximum per-request provisional records: MAX_OBJECTS_PER_RESPONSE
maximum reference-free dead tombstones: MAX_OBJECTS_PER_RESPONSE
```

Tombstones contain only generation-local epoch/event sequence data, never a
proxy, Name, repr, path, or external ID. The oldest tombstone may be pruned only
after its identity entry and all references are gone. Capacity overflow,
unprunable state, or a create callback exceeding the current-record cap marks
only object tracking `UNAVAILABLE`. Stop clears all records. Tests churn past
each cap and prove unselected byte-truncated nonweak candidates retain no
strong reference.

Callback threading is a real-runtime-only question. The callback first checks
the generation owner thread. A mismatch does not access more FreeCAD state or
marshal a proxy through an unreviewed queue; it marks the object tracker
unavailable. A future reviewed marshalling design may replace this fail-closed
rule.

Document lifecycle readiness and object lifecycle readiness are independent
capability flags inside the combined tracker. Failure of object tracking must
not remove frozen handshake, probe, or 006C `document.get_active` behavior.
`document.list_objects` alone returns
`FREECAD_INSPECTION_FAILED/object_lifecycle_unavailable`. A failure of the
already-frozen document lifecycle keeps the existing 006C degradation
semantics.

Before 006D can freeze, pinned FreeCAD 1.1.1 smoke must prove callback
availability, exact proxy/document association, callback ordering, callback
thread, detach behavior, and delete/recreate epoch separation. Duplicate
callbacks must either be proven absent/ordered or demonstrate the planned
fail-closed transition. If any required object event cannot be proven,
object-listing identity remains unavailable and 006D cannot freeze; no `id()`,
Name, or proxy-repr fallback is allowed.

## ObjectSummary field mapping

All reads occur on the GUI thread and are performed twice for the candidate
prefix. No getter may return a live proxy or arbitrary value across the
dispatcher boundary.

| Frozen field | Proposed source/conversion | Unavailable/error behavior | Consistency/cost |
| --- | --- | --- | --- |
| `schema_version` | Frozen constant `object-summary/0.1`. | Schema mismatch -> `FREECAD_INSPECTION_FAILED/schema_validation_failed`. | Pure constant. |
| `object_id` | Atomic identity batch after stable capture and size selection. | Identity failure -> sanitized inspection failure. | No ID before successful preparation. |
| `document_id` | Same atomic batch as object/snapshot IDs. | Document lifecycle failure -> closed or inspection failure. | Same on every object. |
| `snapshot_id` | One fresh ID for the successful collection. | Generation failure -> inspection failure. | Same on every object. |
| `internal_name` | Required `object.Name`, string. | Missing, raising, blank, unsafe, or overlong -> retry once then fail. | Compared before/after; sanitizer from frozen schema. Real probe required. |
| `label` | Required `object.Label`, string. | Same fail-closed behavior as Name. | Compared before/after; Label changes between calls preserve ID. |
| `type_id` | Required `object.TypeId`, string. | Missing, raising, invalid grammar, or overlong -> retry once then fail. | Compared before/after; no `isDerivedFrom()` classification. |
| `visibility` | If `object.ViewObject` exists and scalar `Visibility` is exactly bool: visible/hidden. Missing view object/API, raise, or non-bool -> `unknown`. | `unknown` is the frozen honest state; no call fails only for unavailable visibility. | Read twice. GUI-only. Never writes visibility. |
| `has_shape` | Fixed `null` in 006D. No reviewed non-evaluating API currently distinguishes absent, declared-null, and populated Shape. | Never accesses `PropertiesList`, `object.Shape`, `isNull`, tessellation, or geometry. | A later reviewed milestone may populate this field only after pinned-runtime proof. |
| `status` | Fixed `unknown` in 006D. | Does not read unbounded or object-type-dependent `State` metadata and makes no clean/error/touched claim. | A later reviewed milestone may add a bounded mapping. |
| `parent_ids` | Not read in 006D. Fixed empty. | Qualified by collection `relationship_scope=not_inspected`. | No hierarchy traversal. |
| `child_ids` | Not read in 006D. Fixed empty. | Same. | No hierarchy traversal. |
| `dependency_ids` | Not read in 006D. Fixed empty. | Same. | No `OutList` traversal. |
| `dependent_ids` | Not read in 006D. Fixed empty. | Same. | No `InList` traversal. |
| `property_categories` | Fixed empty tuple in 006D. | No `PropertiesList` or property value read occurs. Empty means no category metadata was inspected, not that the object has no properties. | Detailed property-category inspection is deferred. |

The adapter reads only `Name`, `Label`, `TypeId`, and the scalar
`ViewObject.Visibility` path. It does not use `PropertiesList`, `State`,
`getattr(object, user_input)`, iterate arbitrary property names/values, follow
links, access Shape, or touch expressions. Fixed `null`, `unknown`, and empty
values are intentional honesty states, not claims that shape, status, or
properties are absent.

## Deterministic ordering

Selected ordering:

```text
document_native
```

The returned order is the observed order of the prefix of `document.Objects`.

Reasons:

- It does not depend on Python hash iteration.
- It requires no sorting by untrusted labels or mutable display text.
- It does not sort by random opaque IDs, which would assign order as a side
  effect of identity allocation.
- It matches what FreeCAD exposes for one stable capture.
- Pairwise exact-proxy checks make repeated stable snapshots testable.

The schema's fixed `ordering` field makes this choice visible. Native order is
not promised stable across document mutation or bridge restart; only within
one successful snapshot.

## Pagination/bounds decision

006D introduces no cursor, offset, caller page size, or continuation token.

Selected strategy:

- Read the exact total count.
- Acquire `document.Objects` once per capture phase, then inspect at most the
  first `MAX_OBJECTS_PER_RESPONSE` entries from that acquired value.
- Return the largest non-empty native-order prefix that fits the exact response
  byte ceiling.
- Report exact omitted count with frozen truncation metadata.
- Require a fresh call for a fresh current snapshot; omitted objects are not
  retrievable through 006D.

This is intentionally not complete large-document pagination. A secure cursor
would require persisted immutable snapshot/page context, MAC/forgery policy,
expiry, stale-session behavior, mutation behavior between pages, and cleanup.
Those are larger than 006D.

Resource bounds:

```text
maximum attempts: 2
maximum document.Objects property accesses per attempt: 2
maximum candidate objects inspected per attempt: 500
maximum nested summaries returned: 500
maximum response line including newline: 65,536 bytes
maximum random-candidate attempts per atomic batch: 8
sleep/polling/recompute: 0
```

`MAX_OBJECTS_PER_RESPONSE` bounds per-object probes and summaries, not the
cost of FreeCAD producing `document.Objects`. The pinned API may materialize
the full collection before Python can inspect a prefix. The implementation may
index/slice only the candidate prefix after each acquisition and fails with
`document_object_count_limit_exceeded` when the acquired total exceeds
`MAX_DOCUMENT_OBJECT_COUNT`. It must not claim that acquisition itself is
bounded to 500. Fake tests distinguish acquisition from indexing; real smoke
records high-count acquisition latency and GUI responsiveness.

## Snapshot consistency algorithm

One object-listing snapshot means:

- the same active document lifecycle is observed before and after;
- required document consistency scalars are unchanged;
- exact total object count is unchanged;
- the candidate native-order object prefix is pairwise the same live proxies;
- every returned object's required scalar fingerprint is unchanged;
- object/document lifecycle handles remain current;
- all nested summaries share one fresh snapshot ID;
- IDs are committed only after canonical result and exact byte checks pass.

At most two attempts are allowed. A stable first attempt returns without a
second attempt; attempt 2 occurs only after first-attempt instability.

For each attempt:

1. Assert GUI/identity owner thread and active generation.
2. Read `first_document = FreeCAD.activeDocument()`.
3. If none before any live document is observed, return
   `NO_ACTIVE_DOCUMENT`.
4. Probe the current document lifecycle without allocating an external ID.
5. Read document Name, Label, and the reviewed document-bound modified state.
   Do not call the 006C helper that also reads object count.
6. Read `first_objects = first_document.Objects` exactly once for phase one.
7. Derive both `first_total_count` and the indexed/sliced candidate prefix from
   that same acquired value. Require an exact bounded integer length. If it
   exceeds `MAX_DOCUMENT_OBJECT_COUNT`, return
   `INSPECTION_LIMIT_EXCEEDED/document_object_count_limit_exceeded`.
8. Select only the first `min(first_total_count, 500)` proxies.
9. For each selected proxy, prove document ownership and probe an object
   lifecycle handle without allocating an external ID.
10. Capture the allowlisted temporary object fields.
11. Re-read the active document and require exact proxy/lifecycle equality.
12. Re-read document Name, Label, and modified state and require equality.
13. Read `second_objects = first_document.Objects` exactly once for phase two.
    Derive the second total and prefix from that one value, require the same
    total count, and compare the selected prefix pairwise with `is`.
14. Re-capture the selected object fields and require equality.
15. Re-check object/document lifecycle handles and live-document membership.
16. If stable, proceed to provisional identity, byte selection, completion
    reservation, and atomic commit.

If attempt 1 is unstable, discard all temporary values and try once more.
No external ID is minted or committed.

Terminal classification:

- no document initially -> `NO_ACTIVE_DOCUMENT`;
- document disappears after one was observed -> `DOCUMENT_CLOSED`;
- active document changes twice -> `FREECAD_INSPECTION_FAILED` with
  `active_document_changed`;
- total count or prefix membership changes twice ->
  `FREECAD_INSPECTION_FAILED` with `object_collection_unstable`;
- one object disappears/replaces twice ->
  `FREECAD_INSPECTION_FAILED` with `object_collection_unstable`;
- required object field changes twice ->
  `FREECAD_INSPECTION_FAILED` with `object_summary_unstable`;
- required field getter/schema validation fails twice ->
  `FREECAD_INSPECTION_FAILED` with a stable field/category code;
- lifecycle proof unavailable -> `FREECAD_INSPECTION_FAILED` with
  `object_lifecycle_unavailable`;
- shutdown/timeout -> existing bridge/dispatcher error and late result
  abandonment. If timeout/Stop wins the completion reservation race, no
  identity state is committed.

Truncation is allowed only after a stable capture. It is not a partial race
result.

## Atomic identity-allocation algorithm

Extend `IdentitySession` with a private provisional batch API. The batch covers:

- one existing or provisional document ID;
- one existing or provisional object ID per candidate prefix object;
- one provisional snapshot ID;
- immutable lifecycle/name proofs;
- the current immutable bridge-generation-state revision and a complete
  proposed next state;
- no committed side effect.

Algorithm:

1. On the GUI thread, probe lifecycle and identity against one coordinator
   base-state reference/revision, then release the coordinator lock.
2. Reuse matching current document/object IDs from that base state.
3. Generate fixed-length candidate IDs for missing mappings and one snapshot.
4. Reject collisions against all issued, existing, and same-batch candidates.
5. Build canonical `ObjectSummary` values for the full candidate prefix.
6. Build candidate collection envelopes for prefix lengths chosen by a
   deterministic largest-fitting-prefix search.
7. If no object fits for a non-empty document, discard the batch and return
   `INSPECTION_LIMIT_EXCEEDED`.
8. Build one complete `_BridgeGenerationState` replacement off-lock. It
   preserves valid pre-existing mappings, promotes selected provisional
   lifecycles to LIVE, removes proven stale entries, and adds:
   - any new document entry;
   - only newly mapped object entries in the chosen prefix;
   - only their new object IDs;
   - the one snapshot ID.
9. Recheck Name/proxy membership on the GUI thread before entering the
    completion/commit critical section.
10. Prebuild and validate a bounded commit-conflict domain outcome:
    `FREECAD_INSPECTION_FAILED/identity_generation_failed`.
11. Return a private `PreparedDispatchResult` containing the canonical success
    result/bytes, commit-conflict result/bytes, base state/revision, proposed
    next state, and a discard callback. It contains no arbitrary callable from
    a bridge client.

A dispatcher operation that returns `PreparedDispatchResult` is completed by
the dispatcher, not by the adapter:

1. `_DispatchCompletion.complete_prepared(...)` takes the completion lock and
   checks `state == EXECUTING`, generation equality, and
   `monotonic_time < request.deadline`.
2. If timeout or Stop already won, it does not call commit, leaves the existing
   terminal timeout/abandoned state unchanged, releases the completion lock,
   and only then invokes discard/clears private provisional references.
3. If completion wins, it enters an internal `COMMITTING` transition while
   still holding the completion lock. Timeout and Stop cannot reclassify it.
4. It takes the single generation-state coordinator lock. If active generation,
   exact base-state reference, or revision differs, it performs no swap and
   selects the prevalidated commit-conflict domain outcome.
5. If all checks match, it performs exactly one
   `coordinator._state = prepared.next_state` assignment. This one state
   contains both lifecycle promotions and identity changes. The critical
   section performs no FreeCAD, random, schema, encoding, Qt, socket, or
   logging work.
6. Before releasing the completion lock, the dispatcher stores either the
   canonical success or prevalidated conflict result, changes state to
   `COMPLETED`, and signals the event. There is no fallible operation after the
   state swap and before terminal completion.

Waiter and Stop outcome algorithm:

1. `submit()` waits only until the existing request deadline.
2. If `Event.wait()` reports expiry, it calls
   `_DispatchCompletion.expire_or_observe(timeout_error)`.
3. That method takes the same completion lock and returns one tagged terminal
   outcome:
   - `QUEUED` -> `TIMED_OUT_BEFORE_EXECUTION`;
   - `EXECUTING` -> `RESULT_ABANDONED`;
   - `COMPLETED` -> the stored result;
   - an existing terminal error -> that exact error.
4. `COMMITTING` cannot be observed after the lock is acquired because
   `complete_prepared` holds the lock through state swap, result storage, and
   event signal. The waiter therefore observes `COMPLETED` if commit won.
5. `submit()` returns a stored completed result even when its earlier
   `Event.wait()` returned false. It raises timeout/abandonment only when
   `expire_or_observe` itself won that terminal transition. No state decision
   is made without the completion lock.
6. Stop uses the same lock-backed `cancel_or_observe` decision. A completed
   result stays completed; a queued request cancels; an executing unreserved
   request is abandoned. Stop cannot overwrite a prepared commit that already
   won the lock.

The sole cross-component nested order is completion lock -> generation-state
coordinator lock. It makes waiter timeout, Stop, lifecycle validity, and
identity commit one ordered decision without extending the deadline or adding
a commit grace period. `document.get_active` is migrated to this prepared path
so 006C wire behavior and terminal histories remain unchanged while its
identity commit gains the same race ordering.

No newly prepared ID for an omitted, failed, timed-out, stopped, or discarded
request is committed. An omitted object may retain a valid mapping created by
an earlier successful request; the current request neither removes that valid
mapping nor issues a new omitted-object ID. The session identity and IDs from
earlier successful 006C/006D requests remain valid pre-existing state; this
batch adds nothing unless its own completion commit succeeds.

Collision or random-provider failure retries the whole uncommitted candidate
batch at most eight times. It cannot partially commit earlier candidates.

Injected failure at every pre-swap stage leaves the prior
`_BridgeGenerationState` object and all lifecycle/issued-ID/object/document/
snapshot counts unchanged. Base revision or generation conflict returns the
prevalidated `FREECAD_INSPECTION_FAILED/identity_generation_failed` outcome,
not success bytes or a bridge exception. A successful batch exposes all
selected lifecycle and identity entries through one state swap.

Lifecycle tracker epochs may be registered before external ID commit because
they are private liveness records, not externally visible identity allocation.
They must still be cleared on failure/Stop and cannot revive an old ID.

## Response byte-size enforcement

006D must add one shared pure canonical encoder used by both the GUI-side
preparation path and bridge socket writer. It pins the repository's existing
compact JSON behavior:

```text
encode_response_line(envelope)
    = json.dumps(
          envelope.model_dump(mode="json"),
          separators=(",", ":"),
          ensure_ascii=True,
          allow_nan=False,
      ).encode("utf-8") + b"\n"
```

Model field insertion order is canonical; keys are not sorted.
`ensure_ascii=True` preserves current envelope serialization, so non-ASCII BMP
characters and non-BMP surrogate pairs are measured as their JSON escapes, not
as raw Unicode code-unit counts.

The maximum includes the newline:

```text
len(encoded_line) <= MAX_PAYLOAD_BYTES
```

Selection algorithm:

1. Construct the exact `InspectionResultEnvelope` using the actual request ID.
2. Encode a candidate prefix with the shared encoder.
3. Find the largest native-order prefix from 1..min(total, 500) that fits.
   Because each candidate adds one canonical object and metadata counts, size
   is monotonic. A bounded binary search or bounded descending search is
   acceptable; tests must prove the chosen prefix is maximal and deterministic.
4. Empty documents encode one zero-object non-truncated success.
5. If a non-empty document's first object does not fit, return the small domain
   error `INSPECTION_LIMIT_EXCEEDED/response_size_limit_exceeded`.
6. Hand the fitted canonical bytes and provisional identity batch to the
   dispatcher completion/commit protocol. Identity commit occurs only if
   completion wins before the request deadline.

The socket writer reuses the same encoder and performs a defensive ceiling
check before `sendall`. No send is attempted for known-oversize output and one
complete buffer is passed to `sendall`; TCP interruption can still transmit a
partial stream before raising. The writer does not retry or send a second
envelope after a send failure.

For an unexpected oversize bridge/infrastructure response before any identity
commit, the writer sends a small bridge-level `PAYLOAD_TOO_LARGE` response if
possible and otherwise closes the connection. For a typed 006D domain result,
encoder parity tests make a post-commit size mismatch an invariant failure.
The connection closes without a replacement response. A socket failure or
client disconnect after accepted commit may leave valid internal identity
mappings even though the caller receives no response; the plan makes no false
all-or-zero delivery claim.

Provisional IDs are serialized only into a private in-process byte buffer for
exact sizing. They are never returned, logged, or sent before the atomic
completion/identity commit succeeds.

Required parity test:

```text
GUI preparation encoded bytes
==
bridge writer encoded bytes for the same canonical envelope
```

Exact-byte tests cover ASCII, BMP and non-BMP Unicode escapes, quotes,
backslashes, a 128-character request ID, 65,536 bytes including newline, and
one byte over. Long schema-valid labels and maximum TypeId strings are measured
from the canonical encoded bytes, not Python character count.

## Error mapping

| Condition | Envelope | Code/message code | Retryable |
| --- | --- | --- | --- |
| No active document at stable attempt start | `InspectionResultEnvelope` | `NO_ACTIVE_DOCUMENT/no_active_document` | Frozen true |
| Document observed then closed | `InspectionResultEnvelope` | `DOCUMENT_CLOSED/document_closed` | Frozen false |
| Active document repeatedly changes | `InspectionResultEnvelope` | `FREECAD_INSPECTION_FAILED/active_document_changed` | Frozen false |
| Object collection repeatedly changes | `InspectionResultEnvelope` | `FREECAD_INSPECTION_FAILED/object_collection_unstable` | Frozen false |
| Object fields repeatedly change | `InspectionResultEnvelope` | `FREECAD_INSPECTION_FAILED/object_summary_unstable` | Frozen false |
| Object lifecycle cannot be proven | `InspectionResultEnvelope` | `FREECAD_INSPECTION_FAILED/object_lifecycle_unavailable` | Frozen false |
| Required field read fails | `InspectionResultEnvelope` | `FREECAD_INSPECTION_FAILED/object_field_read_failed` | Frozen false |
| Domain/schema validation fails | `InspectionResultEnvelope` | `FREECAD_INSPECTION_FAILED/schema_validation_failed` | Frozen false |
| Acquired total exceeds `MAX_DOCUMENT_OBJECT_COUNT` | `InspectionResultEnvelope` | `INSPECTION_LIMIT_EXCEEDED/document_object_count_limit_exceeded` | Frozen false |
| No single object fits the exact wire ceiling | `InspectionResultEnvelope` | `INSPECTION_LIMIT_EXCEEDED/response_size_limit_exceeded` | Frozen false |
| Invalid/omitted params | `ResponseEnvelope` | `INVALID_DISPATCH_PARAMS` | false |
| Malformed request | `ResponseEnvelope` | `INVALID_REQUEST` or existing protocol error | existing |
| Authentication failure | `ResponseEnvelope` | `AUTHENTICATION_FAILED` | false |
| Dispatcher unavailable/queue full/timeout/cancel/abandon | `ResponseEnvelope` | existing dispatcher code | existing |
| Stop/shutdown | `ResponseEnvelope` | `FREECAD_SHUTTING_DOWN` or existing unavailable code | true |
| Unknown method | `ResponseEnvelope` | `METHOD_NOT_FOUND` | false |
| Forbidden marker | `ResponseEnvelope` | `FORBIDDEN_METHOD` | false |

`OBJECT_NOT_FOUND`, `STALE_OBJECT_ID`, `DOCUMENT_NOT_FOUND`,
`STALE_DOCUMENT_ID`, and `STALE_SNAPSHOT_ID` are not emitted because this
method accepts no IDs.

No raw exception, property value, object repr, path, memory address, callback
detail, token, or traceback crosses the bridge.

## Threading and lock ordering

Thread ownership:

- Handler thread: envelope/auth/method/params validation, dispatcher submit,
  typed outcome validation, canonical write.
- GUI thread: every FreeCAD App/Gui read, proxy comparison, lifecycle probe,
  object ID resolution, provisional preparation, and identity commit.
- Observer callback: must prove generation owner/GUI thread before tracker
  mutation; otherwise fail closed.

No proxy crosses to a handler thread. Dispatcher results contain only canonical
JSON-compatible data.

Lock order:

1. Socket `_active_lock` is held only to add/remove request sockets.
2. Dispatcher `_lock` is released before Qt emit and before waiting.
3. Lifecycle and identity facades share one generation-state coordinator lock;
   there is no lifecycle-to-identity lock nesting.
4. Random candidates, FreeCAD reads, proxy comparison, schema construction,
   and byte preparation occur without the coordinator lock.
5. Normal lifecycle probes/callbacks and generation-state snapshots take only
   the coordinator lock and call no FreeCAD, dispatcher, completion, socket,
   Qt, random, schema, encoding, or logging API while holding it.
6. The sole permitted nested order is completion lock -> coordinator lock
   inside `complete_prepared`. That section verifies one immutable base
   revision and performs one prepared generation-state reference swap.
7. Timeout, Stop, and completion serialize through the completion lock. None
   holds dispatcher or socket locks while waiting for it.
8. Observer callbacks take only the coordinator lock. They never acquire
   completion, dispatcher, socket, or server locks.
9. Fail-closed/discard cleanup occurs after releasing the completion lock and
   never waits for dispatcher, socket, or server locks.

This is a universal order for both `document.get_active` and
`document.list_objects`; there is no separate object path that preserves the
current identity-to-lifecycle inversion. Barrier tests exercise mixed
006C/006D resolution, callback failure, timeout, Stop, and commit interleavings.

## Start/Stop lifecycle

Start:

1. Validate token/host/port and collect runtime metadata.
2. Create one fresh generation-state coordinator and combined lifecycle tracker
   facade with independent document/object capability states.
3. Attach one observer binding. Preserve the frozen 006C behavior when the
   document capability is available; object-capability failure marks only
   `document.list_objects` unavailable.
4. Create a fresh `IdentitySession` facade over the same coordinator.
5. Create static operations for `document.get_active` and
   `document.list_objects`.
6. Create/start a fresh Qt dispatcher.
7. Create/start the bridge server after frozen handshake/probe/006C
   dependencies are ready. Object-listing readiness is method-specific and is
   checked inside its GUI operation.

Handshake and `dispatcher.probe` remain available when object lifecycle support
is absent. `document.get_active` preserves its frozen document-lifecycle
behavior. Only `document.list_objects` fails closed with
`object_lifecycle_unavailable`.

Stop:

1. Clear builtins/module generation globals first.
2. Reject/cancel/abandon new and pending dispatcher work through existing
   terminal semantics.
3. Stop the bridge server.
4. Detach the combined observer once.
5. Replace the old coordinator state once with an inactive empty state,
   clearing identity, lifecycle records, tombstones, and retained references.
6. Return a sanitized cleanup result after all cleanup attempts.

Stop remains idempotent. Stop -> Start creates fresh server, dispatcher
generation, observer instances, object/document lifecycle epochs,
`identity_session_id`, document IDs, object IDs, and snapshot IDs.

Old-generation callbacks and late dispatcher results may only fail/clear their
old trackers. They cannot access current globals or satisfy a new request.

## Security and sanitization

- Loopback only: `127.0.0.1`.
- Constant-time token comparison remains unchanged.
- Session token is never returned, logged, or written to evidence.
- Params are exact and fieldless.
- All success/error models reject unknown fields.
- Existing frozen text/type/ID sanitizers are reused.
- Labels and names are untrusted display data, not instructions.
- Only allowlisted metadata attributes are read.
- No dynamic attribute name comes from a request.
- No unrestricted `PropertiesList` values are read or serialized.
- No shape getter is invoked.
- No relation traversal is invoked.
- UTF-8 response bytes are bounded before socket write.
- Object/lifecycle private markers never enter model dumps, logs, or evidence.
- M0 read scope does not imply M1-M4 authority and requires no per-call
  mutation approval.

Scope guards must continue rejecting Python, shell, file, save, export, open,
macro, mutation, public MCP document tools, and relationship traversal.

## Non-mutation proof

Real smoke compares before/after values using the same reviewed read-only APIs:

| Observation | Required evidence |
| --- | --- |
| Active document | Exact App proxy identity unchanged. |
| Open document set | Safe count/fingerprint unchanged. |
| Document Name/Label | Exact scalar values unchanged. |
| Object count | Exact `len(document.Objects)` unchanged. |
| Object native membership/order | Safe pre/post scalar fingerprints for fixture objects; no raw repr/address. |
| Object Name/Label/TypeId | Exact values unchanged. |
| Modified state | Same reviewed document-bound MDI modified reader as 006C. |
| Shape/status/property categories | Confirm the fixed 006D `null`/`unknown`/empty outputs; no Shape, State, or PropertiesList getter is used. |
| Visibility | Same `ViewObject.Visibility` values; inspection must not write them. |
| GUI selection | `Gui.Selection.getSelection()` safe count/fingerprint unchanged. |
| Active workbench | Read-only active workbench name unchanged where practical. |
| Recompute state | `not_observable` unless a reviewed read-only source is proven; never recompute. |
| Undo/transaction state | Use a proven read-only API or record `not_observable`; never open a transaction. |

Evidence setup mutations, such as creating/deleting fixture objects or changing
a Label, occur before the before-snapshot and are clearly separated from the
inspection call.

Any supported observable changed by `document.list_objects` fails the smoke.
`not_observable` is not converted into pass.

## Unit-test plan

Planned protocol tests in `tests/test_document_list_objects_protocol.py`:

- exact method string and exact `{}` request;
- omitted/non-object/unknown params rejected;
- proposed schema exact keys and order;
- schema version fixed;
- strict unknown-field rejection;
- nested `ObjectSummary` canonicalization;
- document/snapshot ownership invariants;
- unique object IDs;
- fixed native ordering and relationship scope;
- relationship arrays required empty under `not_inspected`;
- empty relationship arrays explicitly carry no completeness fact;
- collection rejects nested `has_shape` other than null, `status` other than
  unknown, and non-empty property categories;
- frozen standalone `ObjectSummary` still accepts its existing alternatives;
- exact total/page/truncation arithmetic;
- reject returned count greater than total, zero total with objects,
  omitted-count mismatch, and every impossible page/truncation combination;
- zero-object success;
- count-truncated and byte-truncated success;
- non-empty success cannot contain zero objects;
- pagination false and cursor null;
- max 500 objects;
- UTF-8 byte-oriented fixtures;
- exact success/error JSON;
- top-level `InspectionResultEnvelope`;
- no nesting in generic `ResponseEnvelope.result`;
- generic `ResponseEnvelope.error` remains `ErrorDetails`;
- old Document/Object/DependencyGraph results remain canonical and unchanged.

Planned object identity tests in `tests/test_object_identity.py`:

- valid object/session/snapshot ID grammar;
- same live object -> same object ID;
- Label rename -> same object ID;
- internal Name change -> new object ID;
- object deletion -> old entry invalidated;
- replacement with same Name -> new ID;
- same-proxy delete/recreate -> new lifecycle epoch and ID only with proven
  strict callback order; otherwise explicit object-capability failure;
- weakref and observer-backed nonweak proxies;
- document close/reopen invalidates all object IDs;
- Stop -> Start changes all identities;
- stale callback cannot alter a new generation;
- lifecycle unavailable fails closed;
- wrong callback thread fails closed;
- atomic batch all-or-none commit;
- copy-on-write next state and one reference-swap commit;
- lifecycle and identity changes share one generation-state swap;
- injected failure at every pre-swap stage leaves state unchanged;
- never-before-mapped omitted/truncated objects receive no new committed IDs;
- a previously mapped object omitted later retains its valid existing mapping;
- collision retry and eight-attempt exhaustion;
- coordinator revision conflict returns exact
  `FREECAD_INSPECTION_FAILED/identity_generation_failed`;
- invalid random source;
- no ID from Name/Label/repr/address/index;
- clear releases strong references.

## Fake-FreeCAD test plan

Planned adapter tests in `tests/test_object_listing_adapter_fake.py`:

- no active document;
- empty document;
- one object;
- multiple heterogeneous objects;
- Name, Label, TypeId, and scalar visibility mapping;
- no ViewObject -> unknown visibility;
- fixed `has_shape=null`, `status=unknown`, and empty property categories;
- `PropertiesList`, `State`, Shape, relation, and property getters explode if
  touched;
- unsafe/raising required field -> sanitized failure;
- optional field raise -> frozen unknown/null behavior;
- deterministic native order;
- Label rename preserves object ID and changes snapshot ID;
- internal Name change creates new object ID;
- object creation/deletion/replacement mid-capture;
- active-document switch;
- document close;
- scalar field changes;
- stable capture uses one attempt and exactly two `Objects` accesses;
- first-attempt instability uses exactly two attempts;
- alternating `Objects` getter proves count and prefix come from one acquisition
  per phase;
- no sleep/poll/recompute;
- no IDs on discarded/failed attempts;
- 500 per-object inspection/return bound;
- fake acquisition records full collection production separately from prefix
  indexing, which raises if code indexes/iterates beyond the candidate prefix;
- total above `MAX_DOCUMENT_OBJECT_COUNT` returns
  `document_object_count_limit_exceeded`;
- count truncation;
- byte truncation with long valid Unicode labels/type IDs;
- maximal-fitting-prefix selection;
- first object cannot fit -> limit error and no IDs;
- relationship APIs (`InList`, `OutList`, group APIs) explode if touched;
- shape getter explodes if touched;
- `PropertiesList`, `State`, and arbitrary property getters explode if touched;
- repeated 100 calls: stable object IDs, fresh snapshots;
- bounded concurrent submissions: correlation, stable IDs, unique snapshots;
- shutdown and late-result abandonment.

## Bridge-integration test plan

Planned tests in `tests/test_document_list_objects_bridge.py`:

- authenticated success exact top-level domain envelope;
- no active and inspection errors;
- invalid/omitted params before dispatcher/Qt/FreeCAD/lifecycle/identity/random;
- allowlist contains exactly one new public-to-bridge internal method;
- unknown/forbidden method precedence;
- request correlation;
- malformed adapter output -> sanitized schema failure;
- out-of-scope domain errors reclassified;
- dispatcher unavailable/timeout/shutdown remain bridge errors;
- executing timeout cannot return late success;
- barrier race: timeout wins before prepared commit and identity state is
  unchanged;
- barrier race: prepared commit wins and exactly one success/state swap occurs;
- force `Event.wait()` to return false while prepared completion owns the lock;
  `expire_or_observe` must return the stored success, not timeout;
- Stop-versus-prepared-commit has the same two exclusive outcomes;
- lifecycle invalidation versus prepared commit has the same two exclusive
  outcomes across one generation-state revision;
- base revision/generation commit conflict returns the prebuilt bounded
  `FREECAD_INSPECTION_FAILED/identity_generation_failed` domain error, sends no
  success bytes, swaps no state, and exposes no raw detail;
- mixed `document.get_active`/`document.list_objects` requests preserve 006C
  identity behavior and cannot deadlock;
- exact shared encoder parity;
- exact escaped bytes for BMP/non-BMP Unicode, quotes, backslashes, and a
  maximum-length request ID;
- success at `MAX_PAYLOAD_BYTES` boundary;
- one byte over makes zero send calls;
- simulated partial transport failure sends no replacement envelope and leaves
  any already accepted identity state valid;
- byte-driven truncation fits;
- hard limit error fits;
- no token/path/repr/traceback leakage;
- no public MCP document/object tool.

Lifecycle coverage in `tests/test_object_lifecycle.py` and command tests:

- combined attach/detach;
- provisional/live/dead/unavailable state transitions;
- create-before-first-inspection;
- duplicate/unmatched delete and delete-before-create fail object tracking
  closed;
- same-proxy delete/recreate creates a new epoch only under proven strict
  callback order; ambiguous/late delete fails closed;
- callback proxy/document mismatch fails closed;
- callback after detach/old generation is ignored;
- create/delete/change callbacks;
- document-delete cascade;
- callback generation isolation;
- callback thread guard;
- observer API missing;
- missing object support preserves handshake/probe and frozen
  `document.get_active` while only object listing fails;
- exceptional dispatcher/server/observer/identity Stop cleanup;
- repeated Stop;
- rapid Start -> Stop -> Start;
- current-record, provisional-record, and tombstone caps;
- churn beyond each cap fails closed or prunes only reference-free tombstones;
- byte-truncated unselected nonweak provisional records retain no strong refs;
- no retained strong refs;
- fresh operation/observer/session generation.

## Packaging and loader plan

New staged add-on modules expected:

```text
object_listing_adapter.py
response_encoding.py
```

`document_lifecycle.py` is extended to own the combined generation observer;
no second observer module/binding is staged.

New protocol module expected:

```text
opencad_protocol/object_listing.py
```

Packaging requirements:

- add all new add-on modules to `ADDON_FILES`;
- continue copying the complete protocol package;
- package and add-on-root loader imports both work;
- no `__file__` or correct `__package__` assumption in `InitGui.py`;
- fresh process has only the staged add-on parent on `sys.path`;
- repository and editable package paths are absent;
- clear relevant `sys.modules` before import;
- import and exercise the proposed request/result models, combined lifecycle,
  object listing adapter, response encoder, and command registration;
- build staged add-on twice;
- source/staged critical-file SHA-256 parity;
- installed/staged parity before real smoke;
- no stale or backup `OpenCADBridge` folder under any FreeCAD Mod/add-on scan
  directory.

Learned installation rule:

```text
Backups must be stored outside every FreeCAD Mod/add-on scan directory.
```

Packaging tests extend `tests/test_addon_packaging.py` and add no production
dependency.

## Real FreeCAD smoke plan

Real smoke occurs only after implementation, focused code review, full
automated verification, staged build, and explicit authorization to replace
the installed add-on.

Supported environment:

```text
Windows 11 x86_64
FreeCAD 1.1.1
Python 3.11.14
OCCT 7.8.1
PySide 6.8.3
Qt 6.8.3
```

Deterministic fixtures:

1. No active document.
2. Empty active document.
3. One `Part::Box`.
4. Multiple heterogeneous objects: Box plus a Part Design Body/Sketch/Pad
   fixture where practical.
5. Label rename.
6. Object deletion and recreation with the same requested base Name.
7. 100 repeated calls.
8. Bounded concurrent burst.
9. Active-document switch between stable calls.
10. Stop/Start identity reset.
11. Long valid labels near response-size boundary.
12. Lightweight 500-object and 501-object documents for count/byte truncation,
    acquisition latency, completion within the configured deadline, and GUI
    responsiveness.
13. Final Stop/listener/process cleanup.

High-count pass/fail measurement:

- use the default configured bridge request deadline, recorded as
  `2.0 seconds`;
- install a read-only Qt heartbeat timer at 50 ms before the fixture requests;
- record request elapsed time and the maximum heartbeat inter-tick gap covering
  each request;
- each 500/501 request must complete within 2.0 seconds;
- maximum heartbeat gap must be at most 500 ms;
- timeout, a larger heartbeat gap, missing samples, or an unresponsive UI is a
  smoke failure, not `not_reproduced`.

Real-runtime-only probes:

- whether document object proxies support weak references;
- exact proxy supplied to create/delete/change callbacks;
- callback order for object delete and document close;
- callback thread identity;
- whether Name is immutable and whether any Name-change callback exists;
- same-proxy behavior after delete/undo/recreate;
- `document.Objects` order, auto-origin inclusion, indexing/materialization
  behavior, and acquisition latency;
- `ViewObject`, scalar `Visibility`, and TypeId shapes;
- whether visibility reads are observably non-mutating;
- real UTF-8 payload boundary and bridge responsiveness.

Mid-capture timing scenarios that cannot be deterministically triggered are
recorded `not_reproduced`, not passed. Only these timing-injection races may be
not reproduced: active switch exactly between phases, delete exactly during
one capture, and timeout exactly at prepared commit. Fake barriers still prove
their algorithm deterministically.

Pinned-runtime feasibility is mandatory. Environment/version, observer attach,
callback proxy/thread/order, nonweak cleanup, delete/recreate identity,
500/501 deadline/heartbeat, field mapping, non-mutation, sanitation,
source/staged/installed parity, and final cleanup must all pass in real FreeCAD
1.1.1. A required item recorded unsupported, missing, or `not_reproduced`
prevents freeze.

## Evidence plan

Evidence directory after implementation:

```text
tests/evidence/object-summary-inspection/
```

Planned files:

```text
environment.json
no-active-document.json
empty-document.json
one-object.json
heterogeneous-objects.json
label-rename.json
delete-recreate.json
repeated-100-summary.json
concurrent-burst-summary.json
active-switch-summary.json
restart-identity-summary.json
response-size-boundary.json
high-count-latency.json
observer-callback-summary.json
non-mutation-before.json
non-mutation-after.json
manual-test-report.md
```

The manual report records:

- exact staged/installed hash parity;
- exact method and schema versions;
- returned/total/truncation counts and response bytes;
- identity stability/reset outcomes;
- observer callback proxy/thread observations without repr/address;
- 500/501 request deadlines, 50 ms heartbeat samples, maximum gap, and explicit
  pass/fail;
- field API map and unsupported states;
- non-mutation before/after comparison;
- deterministic versus `not_reproduced` scenarios;
- cleanup;
- exact sensitive-output scan command and result.

A release-evidence test/parser rejects freeze when any mandatory
pinned-runtime field is absent, unsupported, failed, or marked
`not_reproduced`. Only the three explicitly listed mid-capture timing races may
use `not_reproduced`, and those still require deterministic fake barrier tests.

Evidence excludes tokens, authorization/bearer text, local paths/usernames,
tracebacks, raw reprs, memory addresses, arbitrary property values, 64-hex
secret-like strings, and long base64/base64url secret-like strings. The scan
must exclude only exact frozen `doc_`, `obj_`, `snap_`, and `ids_` grammar
before checking long base64url text.

## Expected files

Planning stage changes only:

```text
docs/execplans/issue-006d-object-summary-inspection.md
docs/reviews/006d-object-summary-inspection-plan-review-01.md
docs/reviews/006d-object-summary-inspection-plan-focused-review-*.md
docs/project-control/006d-planning-status.md
```

Expected implementation-stage production/docs changes:

```text
packages/protocol/opencad_protocol/object_listing.py
packages/protocol/opencad_protocol/limits.py
packages/protocol/opencad_protocol/inspection_errors.py
packages/protocol/opencad_protocol/__init__.py
apps/freecad_addon/OpenCADBridge/document_lifecycle.py
apps/freecad_addon/OpenCADBridge/object_listing_adapter.py
apps/freecad_addon/OpenCADBridge/response_encoding.py
apps/freecad_addon/OpenCADBridge/identity_session.py
apps/freecad_addon/OpenCADBridge/bridge_server.py
apps/freecad_addon/OpenCADBridge/gui_dispatcher.py
apps/freecad_addon/OpenCADBridge/commands.py
scripts/build_freecad_addon.py
docs/adr/ADR-0003-object-summary-inspection.md
```

Expected implementation-stage tests/docs:

```text
tests/test_document_list_objects_protocol.py
tests/test_object_identity.py
tests/test_object_lifecycle.py
tests/test_object_listing_adapter_fake.py
tests/test_document_list_objects_bridge.py
tests/test_dispatcher.py
tests/test_addon_commands.py
tests/test_addon_packaging.py
tests/test_object_summary_evidence.py
tests/test_scope_guards.py
docs/milestones/object-summary-inspection-v0.5.0.md
tests/evidence/object-summary-inspection/
```

Files that must not change for 006D:

```text
apps/mcp_server/opencad_mcp/server.py
apps/mcp_server/opencad_mcp/tools/
packages/freecad_adapter/opencad_freecad_adapter/
packages/protocol/opencad_protocol/dependency_graph.py
```

## Implementation issue breakdown

006D-A - Proposed protocol contract:

- Add exact empty request.
- Add `ObjectSummaryCollection`.
- Register one new known inspection success schema.
- Add exact wire/strictness/bounds/truncation tests.

006D-B - Object lifecycle and identity:

- Extend the existing observer into one combined generation-owned
  document/object lifecycle state machine.
- Extend IdentitySession with object entries, immutable copy-on-write state,
  and an all-or-none provisional batch.
- Prove deletion, Name/Label, proxy reuse, document close, and restart behavior.

006D-C - GUI-thread adapter:

- Add the two-attempt bounded capture.
- Map every frozen field without relation/property/shape traversal.
- Add deterministic native-prefix selection and no-ID-on-failure tests.

006D-D - Bridge and byte gate:

- Add pre-dispatch method validation and routing.
- Add shared canonical response-line encoder.
- Add prepared-result completion reservation so timeout/Stop and identity
  commit are one ordered decision.
- Enforce exact byte ceiling before completion commit and before send.
- Preserve envelope separation and old-generation abandonment.

006D-E - Lifecycle/packaging integration:

- Wire fresh combined observer/session state through Start/Stop.
- Add staged modules and clean loader tests.
- Prove exceptional cleanup and old-generation isolation.

006D-F - Automated verification and independent code review:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
.\scripts\build-freecad-addon.ps1
```

- Build twice.
- Run focused protocol/identity/lifecycle/adapter/bridge tests.
- Run staged fresh-process loader tests.
- Run source/staged parity.
- Obtain `READY FOR REAL GUI SMOKE`.

006D-G - Real smoke and freeze:

- Replace installed add-on only after approval.
- Run the pinned real smoke.
- Capture/scan evidence.
- Remediate and re-review any findings.
- Write milestone/ADR closeout.
- Commit/tag only after explicit authorization and all gates pass.

## Risks and alternatives

Primary risks:

- Frozen `ObjectSummary` relationship arrays do not carry their own
  completeness marker. The proposed collection-level
  `relationship_scope=not_inspected` is required to prevent false empty
  relationship claims and requires independent approval.
- FreeCAD 1.1.1 object proxies may be non-weakrefable.
- Object callbacks may not run on the assumed thread or may supply a different
  Python proxy.
- Object delete/undo/recreate may reuse a proxy or Name.
- `ViewObject.Visibility` shape may differ by object type.
- Reading `ViewObject` is GUI-only and must not change view state.
- `has_shape`, status, and property categories intentionally remain
  null/unknown/empty because safe bounded sources are not proven.
- Native object order or auto-origin inclusion may surprise fixtures.
- Accessing `document.Objects` may materialize the full collection even though
  per-object inspection is bounded to 500.
- 500-object double capture and exact sizing may approach the existing
  dispatcher deadline.
- A 65,536-byte envelope may fit far fewer than 500 summaries.
- Existing bridge writer currently has no response-size gate.

Rejected alternatives:

- Reuse `DependencyGraphSummary`: wrong fields and semantics.
- Return a raw list in generic `ResponseEnvelope`: bypasses frozen typed domain
  result handling.
- Widen `ResponseEnvelope.error`: breaks frozen envelope separation.
- Require document/snapshot IDs: adds stale lookup and page-context work.
- Add cursor/offset: requires snapshot storage, signing, expiry, and mutation
  semantics.
- Sort by object ID: random allocation changes semantic order.
- Sort by Label: mutable and untrusted.
- Derive IDs from Name or Python identity: stale/reuse unsafe.
- Read `Shape` or arbitrary properties: expensive and out of scope.
- Populate dependency arrays early: moves 006E into 006D.
- Leave relationship arrays empty without an explicit scope qualifier: false
  precision.
- Commit IDs before sizing: leaves identity side effects for a result that
  cannot be sent.

Fallbacks:

- If the collection-level relationship qualifier is judged incompatible with
  frozen `ObjectSummary`, stop with an owner-visible frozen-contract conflict
  rather than silently claiming complete empty relationships.
- If object lifecycle cannot be proven in real FreeCAD, fail closed and do not
  freeze 006D.
- If a metadata getter is unproven, use the frozen unknown/null/empty state
  only where the field contract permits it; required scalar failures remain
  errors.
- If one object cannot fit, return the frozen hard-limit error.

## Acceptance criteria

006D implementation is acceptable only when:

- `document.list_objects` is the only new bridge capability.
- Params are present and exactly `{}`.
- Invalid params cannot touch dispatcher, Qt, FreeCAD, lifecycle, identity, or
  random state.
- The active document is implicit; no input ID or cursor exists.
- `ObjectSummaryCollection` is independently approved and strictly validated.
- Existing frozen schema shapes and generic error envelope remain unchanged.
- Every success uses top-level `InspectionResultEnvelope`.
- Every nested item is a canonical frozen `ObjectSummary`.
- The collection additionally enforces fixed 006D `has_shape=null`,
  `status=unknown`, and empty property categories without narrowing standalone
  `ObjectSummary`.
- Relationship arrays are empty and explicitly qualified as not inspected.
- Total count, returned count, truncation, and omitted count are honest.
- Native prefix ordering is deterministic for a stable snapshot.
- At most 500 objects are indexed, inspected, and returned after each
  `document.Objects` acquisition; acquisition itself may materialize the full
  collection and is measured honestly.
- A stable attempt accesses `document.Objects` exactly twice, once per phase.
- Exact response line is at most 65,536 UTF-8 bytes.
- No non-empty document returns empty success.
- Timeout/Stop that wins before prepared completion, every pre-commit failure,
  and every oversize result commits no new IDs.
- Completion commit is one copy-on-write generation-state swap containing
  lifecycle and identity changes; a later socket failure may leave that valid
  accepted mapping and causes no retry.
- Wait expiry and Stop use the same completion-lock observe/expire decision and
  cannot report timeout after prepared completion wins.
- Same live object and Name keeps an ID; Label rename keeps it.
- deletion, Name change, proxy/Name reuse, close/reopen, and restart cannot
  revive an old object ID.
- All FreeCAD reads and proxy identity work occur on the GUI thread.
- Callback thread ambiguity fails closed.
- Missing object-lifecycle support does not regress handshake, probe, or
  `document.get_active`; only object listing fails closed.
- Stop and exceptional cleanup clear observer-backed strong refs and all
  generation state.
- Late old-generation results/callbacks cannot affect a new generation.
- Lifecycle records/tombstones are bounded and unselected provisional strong
  references are cleared.
- No relation traversal, shape access, arbitrary property value, public MCP
  tool, or mutation is added.
- Staged loader/parity checks and all automated checks pass.
- Independent code review recommends `READY FOR REAL GUI SMOKE`.
- Real smoke proves field feasibility, lifecycle behavior, byte bounds,
  500/501 deadline/heartbeat responsiveness, non-mutation, sanitation, and
  cleanup; mandatory runtime gates cannot be waived as `not_reproduced`.

## Definition of Done

006D is done only after:

- this plan and all approved review amendments are implemented;
- the proposed collection schema is frozen through tests/docs/review;
- all automated and staged checks pass;
- a focused independent code review has no blocker;
- mandatory pinned FreeCAD 1.1.1 smoke passes every required feasibility,
  lifecycle, high-count responsiveness, non-mutation, sanitation, parity, and
  cleanup gate;
- only the three explicitly listed mid-capture timing races may be recorded
  `not_reproduced`, and each has a passing deterministic fake barrier test;
- evidence is parsed, scanned, and reviewed;
- source/staged and installed/staged parity pass;
- ADR and milestone closeout are complete;
- no public MCP tool or mutation capability exists;
- explicit authorization is given before commit/tag;
- final commit/tag/clean tree are recorded.

Planning approval alone does not satisfy this Definition of Done.

## Rollback

006D stores no persistent identity or CAD data.

Rollback after implementation:

- Stop the bridge to clear object/document identity state.
- Remove `document.list_objects` from method and dispatcher allowlists.
- Remove the proposed collection result registration.
- Revert combined object-lifecycle additions and remove adapter/encoder modules
  from staged packaging.
- Rebuild/reinstall frozen 006C staged add-on.
- No document migration, object cleanup, filesystem rollback, or database
  migration is required.

## Deferred work

- relationship/hierarchy extraction;
- direct dependency IDs and dependency graph;
- cursor/pagination and immutable page contexts;
- object lookup/one-object inspection;
- detailed typed property inspection;
- exact shape/geometry inspection;
- public MCP tools and bridge client helpers;
- persistent identity/snapshot storage;
- recompute attribution;
- all mutation, transaction, CAD-IR, save/export, and repair work;
- ForgeBench runner/golden integration.

## Decision log

| ID | Decision | Status |
| --- | --- | --- |
| 006D-D01 | Use one method: `document.list_objects`. | Approved in focused review 03. |
| 006D-D02 | Params are exact `{}` and active document is implicit. | Approved in focused review 03. |
| 006D-D03 | Add `ObjectSummaryCollection` because no frozen collection result exists. | Frozen for v0.5.0 after real FreeCAD PASS and Runtime Review 09. |
| 006D-D04 | Keep cursor/offset/page-size out; return a native-order bounded prefix with frozen truncation metadata. | Approved in focused review 03. |
| 006D-D05 | Add fixed `relationship_scope=not_inspected`; relationship arrays remain empty in 006D. | Approved in focused review 03. |
| 006D-D06 | Use one generation coordinator with combined-observer lifecycle, copy-on-write identity, and atomic provisional batches. | Approved in focused review 03. |
| 006D-D07 | Use one fresh snapshot for the collection and every nested summary. | Approved in focused review 03. |
| 006D-D08 | Pin canonical escaped-JSON bytes, reserve completion, atomically commit, then defensively re-encode/send. | Approved in focused review 03. |
| 006D-D09 | Keep domain errors in `InspectionResultEnvelope` and infrastructure errors in unchanged `ResponseEnvelope`. | Approved in focused review 03. |
| 006D-D10 | Defer relationship, dependency, detailed property, public MCP, and mutation work. | Approved in focused review 03. |
| 006D-R01-C1 | Serialize timeout/Stop against one prepared-result copy-on-write commit through the completion lock. | Resolved; verified in focused review 03. |
| 006D-R01-H1 | Define one combined observer and explicit PROVISIONAL/LIVE/DEAD/UNAVAILABLE object lifecycle state machine. | Resolved; verified in focused review 03. |
| 006D-R01-H2 | Access `document.Objects` once per phase and derive count/prefix from the same acquired value. | Resolved; verified in focused review 03. |
| 006D-R01-H3 | Keep `has_shape=null` until a non-evaluating populated-shape source is proven. | Resolved; verified in focused review 03. |
| 006D-R01-H4 | Do not read `PropertiesList` or `State`; keep status/categories honest and fixed. | Resolved; verified in focused review 03. |
| 006D-R01-H5 | Use one coordinator state and sole completion-to-coordinator nested order. | Resolved; verified in focused review 03. |
| 006D-R01-H6 | Build complete generation state off-lock and commit with one state-reference swap. | Resolved; verified in focused review 03. |
| 006D-R01-H7 | Add strict returned/total/zero/truncation cross-field invariants. | Resolved; verified in focused review 03. |
| 006D-R01-H8 | State that 500 bounds inspection, not FreeCAD collection acquisition; measure high-count cost. | Resolved; verified in focused review 03. |
| 006D-R01-M1 | Make object readiness method-specific and preserve frozen handshake/probe/006C behavior. | Resolved; verified in focused review 03. |
| 006D-R01-M2 | Distinguish document-count overflow from response-byte overflow by stable message code. | Resolved; verified in focused review 03. |
| 006D-R01-M3 | Pin separators, order, ASCII escaping, NaN rejection, newline, and exact byte tests. | Resolved; verified in focused review 03. |
| 006D-R01-M4 | Add 500/501-object deadline, acquisition-latency, and GUI-responsiveness smoke. | Resolved; verified in focused review 03. |
| 006D-R01-L1 | Replace all-or-zero TCP wording with zero-send-for-known-oversize and honest partial-transport behavior. | Resolved; verified in focused review 03. |
| 006D-R01-L2 | Specify at most two attempts and no redundant second attempt after stability. | Resolved; verified in focused review 03. |
| 006D-R01-L3 | Limit omitted-ID guarantee to newly prepared IDs while preserving prior valid mappings. | Resolved; verified in focused review 03. |
| 006D-R02-C1 | Add lock-backed waiter/Stop expire-or-observe so losing `Event.wait()` cannot overwrite prepared completion. | Resolved; verified in focused review 03. |
| 006D-R02-H1 | Put lifecycle and identity in one coordinator state and swap them together under completion -> coordinator order. | Resolved; verified in focused review 03. |
| 006D-R02-H2 | Treat duplicate/unmatched/ambiguous deletes as capability failure unless pinned callback order proves safe recreation. | Resolved; verified in focused review 03. |
| 006D-R02-H3 | Correct exact JSON and enforce fixed 006D honesty fields at the collection boundary only. | Resolved; verified in focused review 03. |
| 006D-R02-H4 | Make pinned FreeCAD feasibility evidence mandatory; only three timing races may be `not_reproduced`. | Resolved; verified in focused review 03. |
| 006D-R02-M1 | Bound current/provisional/tombstone lifecycle records and clear unselected nonweak references. | Resolved; verified in focused review 03. |
| 006D-R02-M2 | Prebuild exact `identity_generation_failed` commit-conflict outcome before the critical section. | Resolved; verified in focused review 03. |
| 006D-R02-M3 | Gate 500/501 requests on 2 s deadline and 50 ms heartbeat with at most 500 ms gap. | Resolved; verified in focused review 03. |
| 006D-R03 | Fresh focused re-review found no remaining findings. | `READY FOR IMPLEMENTATION`. |
| 006D-R08 | Runtime review required strict checked-in evidence tests, recomputable heartbeat/prefix/writer measurements, pinned versions, and coherent status. | Resolved with real measurement rerun, validator/test hardening, and status reconciliation. |
| 006D-R09 | Fresh runtime re-review found Review 08 fully resolved and no remaining findings. | `READY TO FREEZE 006D`. |

Every confirmed review finding must be appended here with its resolution and
review file.

## Independent-review checklist

The reviewer must independently verify:

- Is one active-document method the narrowest useful capability?
- Are exact `{}` params rejected before all dispatch/runtime side effects?
- Is a new collection schema necessary and minimal?
- Does registering it preserve frozen envelope and existing result behavior?
- Does `relationship_scope=not_inspected` honestly reconcile frozen
  relationship arrays with deferred dependency scope?
- Can any empty relationship array be mistaken as complete?
- Is object identity safe under delete, Name/Label change, proxy reuse,
  document close, and restart?
- Are object observer callback availability, exact proxy, order, and threading
  treated as real-runtime gates?
- Is native prefix ordering deterministic and testable?
- Is no-cursor truncation honest?
- Is total count exact and truncation arithmetic complete?
- Does the two-attempt algorithm avoid mixed document/object fields?
- Are IDs provisional until stable capture and exact response sizing pass?
- Can a failed batch partially commit?
- Is the exact 65,536-byte line enforced before send?
- Can one-byte-over output leak a partial response?
- Are all FreeCAD reads/proxy operations GUI-thread-only?
- Is lock ordering acyclic?
- Can Stop or old callbacks/results affect a new generation?
- Are required versus unknown/null field fallbacks honest?
- Does `has_shape` avoid Shape evaluation?
- Are arbitrary properties, relationships, geometry, and secrets excluded?
- Is non-mutation evidence executable?
- Are fake, bridge, lifecycle, packaging, and real smoke cases sufficient?
- Is staged loader mode independent of repository paths?
- Is there any public MCP, dependency-graph, property, or mutation scope creep?

The plan is not implementation-ready until a fresh independent review records
exactly:

```text
READY FOR IMPLEMENTATION
```
