# Issue 006E ExecPlan: Direct Dependency Inspection

## Purpose

Plan one narrow, read-only internal bridge capability that answers:

```text
What directly depends on what inside the active FreeCAD document?
```

006E adds no production code during this planning gate. The implementation
milestone will expose exactly one internal bridge method,
`document.get_dependency_graph`, and return the already-frozen
`DependencyGraphSummary`.

## User and product value

006C established active-document inspection and document identity. 006D added
stable object summaries and object identity. 006E connects those existing
objects with a bounded direct dependency graph so a future agent can reason
about impact before any mutation capability exists.

The product value is deliberately limited:

- identify direct FreeCAD document-DAG links in the active document;
- preserve stable document and object IDs from the current bridge generation;
- distinguish the dependent endpoint from its dependency;
- state truncation and unsupported cases honestly;
- prove the read does not mutate the document or GUI.

006E does not explain why a link exists, infer design intent, evaluate
expressions, analyze geometry, or expose a public MCP tool.

## Frozen baseline

Repository state inspected on 2026-07-28:

- branch: `feat/006e-dependency-inspection`;
- HEAD: `1275d5fc915f12d69133d7886479d79817a391a3`;
- tag at HEAD: `object-summary-inspection-v0.5.0`;
- predecessor milestone:
  `docs/milestones/object-summary-inspection-v0.5.0.md`;
- final 006D runtime review:
  `docs/reviews/006d-object-summary-inspection-runtime-review-09.md`;
- frozen 006D evidence:
  `tests/evidence/object-summary-inspection/`;
- working tree before 006E planning: clean;
- existing 006E production implementation: none.

Frozen contracts reused by 006E:

- `DependencyGraphSummary` schema version `dependency-graph/0.1`;
- `DependencyNode`, `DependencyEdge`, `PageMetadata`, and
  `TruncationMetadata`;
- `InspectionResultEnvelope` known-result registration;
- `DocumentSessionId`, `ObjectSessionId`, and `InspectionSnapshotId`;
- `MAX_GRAPH_NODES=500`;
- `MAX_GRAPH_EDGES=2000`;
- exact `MAX_PAYLOAD_BYTES=65536`, including the response newline;
- edge direction `dependent_to_dependency`;
- edge relation `depends_on`;
- graph ordering `object_id_ascending`;
- one immutable `BridgeGenerationStateCoordinator`;
- prepared dispatcher completion under lock order:
  completion lock, then generation coordinator lock;
- fresh server, dispatcher generation, coordinator, and identity session after
  Stop -> Start.

The governing prepared-state architecture record is
`docs/adr/ADR-0003-prepared-inspection-generation-state.md`. 006E must update
that ADR, or add a narrowly superseding ADR, because it refines the distinction
between revision invalidation and object-identity invalidation. The one-state,
one-coordinator, one-observer, prepared-commit, and lock-order decisions remain
unchanged.

The frozen `ObjectSummaryCollection` and its 006D behavior are not changed.
In particular, 006E does not populate its `dependency_ids`,
`dependent_ids`, `parent_ids`, or `child_ids` fields.

## Work-artifact reconciliation

The following external sources under
`F:\Skill_WORK\CODE\Open_CAD_work_artifacts` were consulted as advisory input:

- Cycle 2 `research/K002_FREECAD_CAPABILITY_AND_API_MAP.md`;
- Cycle 2 `skill_cards/K003_SKILL_CARDS_GUIDE.md`;
- Cycle 3 `knowledge/reviews/K003_REVIEW_REGISTER.yaml`;
- Cycle 3 `knowledge/K004_SKILL_CARD_REVIEW_AND_VALIDATION_FRAMEWORK.md`;
- Cycle 3 `security/S003_PERMISSION_AND_HUMAN_APPROVAL_MODEL.md`;
- Cycle 2 `benchmark/B002_EXECUTABLE_FORGEBENCH_SCHEMA.md`;
- Cycle 3 `benchmark/B003_VALIDATOR_AND_GOLDEN_CAPTURE_PROTOCOL.md`;
- Cycle 3 project-control files, including `PROJECT_CONTROL.md`,
  `DEPENDENCY_MAP.md`, and `SUPERSEDED_STATUS_REGISTER.md`;
- the older Work Pack `markdown/PROJECT_CONTROL.md` and
  `markdown/DEPENDENCY_MAP.md`.

Reconciliation:

- K002 supports investigating `InList` and `OutList`, but its API statements
  remain advisory until fake tests and pinned FreeCAD 1.1.1 smoke confirm
  actual behavior.
- K003 skill cards remain draft and are not promoted, copied, or treated as
  runtime authority.
- K004 informs review discipline only; it does not replace frozen repository
  schemas.
- S003 reinforces `M0_OBSERVE`, no mutation, and no privilege expansion.
- B002/B003 inform evidence integrity, deterministic capture, negative cases,
  and sanitation; their schemas are not imported.
- Older project-control claims are superseded where they conflict with the
  006B through 006D repository tags and frozen contracts.

No ZIP, DOCX, PPTX, XLSX, generated Work schema, or Work-pack code is copied
into this repository.

## Scope

006E includes exactly:

- one internal bridge method: `document.get_dependency_graph`;
- exact `{}` request params;
- implicit active document;
- one bounded graph of direct default FreeCAD document-DAG links;
- frozen document, object, and snapshot identity;
- GUI-thread-only FreeCAD reads and proxy comparisons;
- deterministic node and edge output;
- exact node, edge, relation-scan, retry, and byte bounds;
- top-level `InspectionResultEnvelope` domain outcomes;
- existing bridge-level validation, timeout, shutdown, and authentication
  outcomes;
- fake-FreeCAD, bridge, packaging, and pinned-runtime smoke plans;
- explicit non-mutation and evidence-sanitation proof.

## Explicit non-goals

006E does not add:

- a public MCP tool or document client command;
- object-summary relationship enrichment;
- recursive or transitive graph traversal;
- arbitrary graph queries, roots, filters, depth, cursors, predicates, or
  property names;
- parent/child or containment results;
- semantic group, Body, Origin, feature-order, assembly, or Link
  classification;
- expression text, expression values, or expression evaluation;
- arbitrary property values or property dictionaries;
- Shape, topology, geometry, placement, intersection, or proximity reads;
- recompute, save, open, export, transactions, selection changes, visibility
  changes, or any CAD mutation;
- arbitrary Python, shell, filesystem, macro, screenshot, or network access;
- persistent graph or snapshot storage;
- edge IDs;
- a 006E schema freeze, implementation commit, or release tag during planning.

## Existing architecture

The frozen request path is:

```text
authenticated loopback socket handler
    -> strict method-specific params validation
    -> MainThreadDispatcher.submit()
    -> Qt queued execution on the FreeCAD GUI thread
    -> read-only adapter
    -> provisional identity and exact response preparation
    -> completion lock
    -> generation coordinator lock
    -> atomic state commit or prevalidated conflict outcome
    -> exact encoded response bytes
```

006E extends this path without adding another coordinator, identity map,
observer, dispatcher commit path, response encoder, or lock.

The relevant frozen implementation units are:

- `bridge_server.py` for authenticated routing and pre-dispatch validation;
- `gui_dispatcher.py` for bounded GUI execution and prepared completion;
- `generation_state.py` for one immutable generation state;
- `document_lifecycle.py` for one observer-backed document/object lifecycle;
- `identity_session.py` for provisional document, object, and snapshot IDs;
- `response_encoding.py` for canonical exact bytes;
- `object_listing_adapter.py` as the 006D reference capture pattern;
- `commands.py` for Start/Stop generation ownership;
- `scripts/build_freecad_addon.py` for staged self-contained packaging.

## Selected method contract

The only new remotely callable internal method is:

```text
document.get_dependency_graph
```

The name follows the frozen `document.get_active` and
`document.list_objects` document-method namespace. `get` is used because the
response is one active-document graph, not a paged list or arbitrary query.

Contract:

- params are exactly `{}`;
- the current active document is implicit;
- the caller supplies no `document_id`, `snapshot_id`, object IDs, limit,
  cursor, root, relationship kind, property, or depth;
- every successful call receives one fresh `snapshot_id`;
- document and object IDs are reused from the current 006D identity session;
- success covers a deterministic bounded native object prefix;
- the returned graph is never recursive or transitive;
- no public MCP registration is added.

Request:

```json
{
  "protocol_version": "0.1",
  "request_id": "dependency-example-1",
  "session_token": "<redacted>",
  "method": "document.get_dependency_graph",
  "params": {}
}
```

## Request schema

Implementation adds a strict `DocumentGetDependencyGraphRequest` and
`DOCUMENT_GET_DEPENDENCY_GRAPH_METHOD`. The request model accepts only a
mapping with zero fields.

Validation order:

1. decode the bounded JSON line;
2. validate the generic `RequestEnvelope`;
3. authenticate the bridge token;
4. reject forbidden method markers;
5. identify the exact method;
6. validate `DocumentGetDependencyGraphRequest`;
7. run the dispatcher's defense-in-depth method validator;
8. only then look up the operation, enqueue, emit Qt work, or wait.

`null`, arrays, strings, numbers, booleans, and objects with any field return
bridge-level `INVALID_DISPATCH_PARAMS`, `retryable=false`. They must not touch
the dispatcher queue, Qt runtime, adapter, lifecycle tracker, coordinator,
identity session, random generator, or ID set.

`MainThreadDispatcher._validate_dispatch_payload` must recognize the new
method and apply the same strict request model. Direct dispatcher submissions
with absent, non-object, or nonempty params must fail before operation lookup,
queue insertion, pending-table insertion, Qt emission, adapter invocation, or
identity access.

## Result/schema decision

Decision: **use frozen `DependencyGraphSummary` unchanged**.

No new result schema and no known-result registration change are needed because
`DependencyGraphSummary` is already a frozen
`InspectionResultEnvelope` result.

Field semantics:

| Field | 006E meaning |
| --- | --- |
| `schema_version` | Exactly `dependency-graph/0.1`. |
| `document_id` | Current identity-session ID for the active document. |
| `snapshot_id` | Fresh ID committed only with this successful graph. |
| `edge_direction` | Exactly `dependent_to_dependency`. |
| `nodes` | Returned active-document native-prefix objects, serialized by ascending `object_id`. |
| `edges` | Direct default FreeCAD DAG links among returned nodes, serialized by `(source_object_id, target_object_id, relation)`. |
| `page` | Node count contract; `limit=500`, no cursor. |
| `truncation` | Honest node/known-edge omission metadata. |
| `ordering` | Exactly `object_id_ascending`. |

The schema contains no `identity_session_id`. Its IDs remain meaningful only
inside the active bridge identity generation. Clients must not infer that an
ID is comparable across Stop -> Start. Pinned-runtime tests prove all document
and object IDs change after restart.

The schema contains no total-node or total-edge fields. Exact returned counts
come from array lengths and `page.returned_count`. Exact omitted node count is
reported when nodes are truncated. Exact omitted edge count covers only
relations that were actually inspected from captured source nodes; 006E does
not claim a total for sources outside the captured node prefix.

Success example:

```json
{
  "protocol_version": "0.1",
  "request_id": "dependency-example-1",
  "ok": true,
  "result": {
    "schema_version": "dependency-graph/0.1",
    "document_id": "doc_AAAAAAAAAAAAAAAAAAAAAA",
    "snapshot_id": "snap_BBBBBBBBBBBBBBBBBBBBBB",
    "edge_direction": "dependent_to_dependency",
    "nodes": [
      {
        "object_id": "obj_CCCCCCCCCCCCCCCCCCCCCC",
        "document_id": "doc_AAAAAAAAAAAAAAAAAAAAAA",
        "label": "Body",
        "type_id": "PartDesign::Body"
      },
      {
        "object_id": "obj_DDDDDDDDDDDDDDDDDDDDDD",
        "document_id": "doc_AAAAAAAAAAAAAAAAAAAAAA",
        "label": "Sketch",
        "type_id": "Sketcher::SketchObject"
      },
      {
        "object_id": "obj_EEEEEEEEEEEEEEEEEEEEEE",
        "document_id": "doc_AAAAAAAAAAAAAAAAAAAAAA",
        "label": "Pad",
        "type_id": "PartDesign::Feature"
      }
    ],
    "edges": [
      {
        "source_object_id": "obj_EEEEEEEEEEEEEEEEEEEEEE",
        "target_object_id": "obj_DDDDDDDDDDDDDDDDDDDDDD",
        "relation": "depends_on"
      }
    ],
    "page": {
      "limit": 500,
      "returned_count": 3,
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
    "ordering": "object_id_ascending"
  },
  "error": null
}
```

## Dependency semantics

006E defines one and only one relationship:

```text
source depends_on target
```

It means:

```text
During one stable GUI-thread capture, target occurred in source.OutList using
FreeCAD's default, non-recursive document-DAG link view.
```

This is an API-level direct-link fact. It does not identify the property,
expression, container, feature-order rule, or design intent that caused
FreeCAD to register the link.

The official FreeCAD `App::DocumentObject` source documentation describes
`getOutList()` as the objects an object points to by links and exposes separate
recursive APIs. Current binding source also keeps direct and recursive getters
separate. Those sources establish the candidate API only; pinned FreeCAD 1.1.1
smoke remains authoritative for availability and observed behavior.

Concept boundaries:

| Concept | 006E treatment |
| --- | --- |
| Direct dependency | Included only as default direct `OutList` membership. |
| Direct dependent | Derived by reversing returned edges; `InList` is not separately read. |
| Parent/child containment | Not inspected or asserted. |
| Group membership | Not classified. If FreeCAD exposes it through default `OutList`, only the generic direct DAG link is returned. |
| PartDesign feature order | Not inspected or classified. A direct DAG link may exist, but no order semantics are claimed. |
| Body/Origin ownership | Not inspected or classified. |
| App::Link reference | The linked target property is not read. If default `OutList` exposes a same-document target, it is only a generic direct DAG link. |
| Expression dependency | Expression text/value is never read or evaluated. If default `OutList` already exposes a registered link, it is only a generic direct DAG link. |
| Geometric intersection | Never inspected. |
| Derived semantic relationship | Never inferred. |

These are not merged semantic edge types. The sole edge type is the one
formal FreeCAD DAG-link relation selected by the API. Consumers are forbidden
from interpreting `depends_on` as containment, grouping, feature order,
assembly mating, geometric support, or expression cause.

Relationship absence may be claimed only when `truncated=false`, the default
direct-link API was available for every returned source, both captures
matched, and the result committed. A partial or unsupported capture never
means "no dependency."

## Node identity

Each node reuses the frozen 006D object identity:

- `object_id` is the current identity-session `ObjectSessionId`;
- `document_id` is the graph document's `DocumentSessionId`;
- label changes preserve object ID;
- internal `Name` changes follow the frozen lifecycle rule: the old identity
  entry is invalidated and a stable later capture receives a new object ID;
- delete/recreate receives a new lifecycle epoch and object ID;
- proxy reuse cannot revive a tombstoned epoch;
- document close invalidates all contained identities;
- Stop -> Start creates fresh document and object IDs;
- IDs are never derived from Name, Label, index, path, `id`, `hash`, `repr`, or
  memory address.

Native document order selects the candidate node prefix. Only objects included
in the final response may add provisional identities to the committed state.
Existing identities for omitted objects may remain because they were committed
by earlier successful methods; 006E does not delete them.

## Edge semantics and identity

Edges have no opaque edge ID. Identity is the canonical triple:

```text
(source_object_id, target_object_id, "depends_on")
```

Rules:

- source is the dependent object;
- target is its direct dependency;
- duplicate proxy occurrences for the same source/target pair collapse to one
  edge after exact proxy-to-lifecycle matching;
- deduplication uses ordered object-handle matching and canonical ID tuples,
  never set/hash iteration for output;
- self-links fail closed as
  `FREECAD_INSPECTION_FAILED/dependency_self_reference_unsupported` because
  the frozen schema forbids self-edges;
- a missing, dead, stale, or unmatchable target fails closed;
- a target whose `Document` is not the active document fails closed as
  `dependency_target_outside_active_document`;
- a same-document target outside the candidate node prefix receives a
  provisional lifecycle handle but no object ID; one per-attempt deduplicated
  target registry stores its exact proxy, sanitized Name, and handle;
- registry lookup uses ordered exact `is` comparisons, never `id`, hash, or set
  iteration; multiple sources targeting the same proxy reuse the one phase-one
  handle;
- phase two and final revalidation must reuse that exact handle and check
  `document.getObject(Name) is target`; a phase-two target absent from the
  phase-one registry is instability and does not receive a new handle;
- that non-node target handle is bounded by the phase relation-reference
  ceiling and is always discarded; it never enters `PreparedObjectBatch`,
  the generation's object identity entries, or the response;
- a same-document target outside the final node prefix creates no dangling
  edge and counts as one known omitted edge only for a retained source;
- edges from source objects outside the captured prefix are not inspected and
  are not included in `omitted_edge_count`.

## Object/lifecycle integration

006E reuses:

- one `DocumentLifecycleTracker`;
- one observer;
- one `BridgeGenerationStateCoordinator`;
- one `IdentitySession`;
- one immutable generation state and revision;
- `PreparedObjectBatch` prefix selection.

No second relationship observer or relationship identity map is introduced.

The implementation must separate two transitions:

1. Every valid current-generation `slotChangedObject` callback, regardless of
   property name, increments the existing generation `revision`. It may also
   increment a private `dependency_event_sequence`. It must preserve lifecycle
   epochs and every `object_entry` for Label and all non-Name properties.
2. Only `property_name == "Name"` performs the frozen 006D identity
   invalidation in addition to advancing revision: it removes the affected
   object identity entry so the next stable capture assigns a new object ID.

The callback must not read the changed property value. A callback between graph
preparation and commit therefore causes the existing prepared conflict outcome
without rotating identity for Label or unrelated property changes.

This callback signal is conservative and supplemental:

- a label or unrelated property callback may force one retry/conflict;
- a missing relationship callback cannot create success because stable
  double capture remains authoritative;
- wrong-thread callbacks use the frozen fail-closed lifecycle path without
  dereferencing proxies;
- 006C and 006D behavior and response schemas remain unchanged.

Implementation review may omit the separate sequence field if the shared
revision is sufficient. The split transition above is mandatory and must be
recorded in the actual prepared-generation ADR. Tests must prove that
Label/unrelated callbacks invalidate a prepared result but preserve identity,
while Name callbacks invalidate both.

## FreeCAD API mapping

| API | Meaning / directness | 006E decision | Bounds and fallback |
| --- | --- | --- | --- |
| `object.OutList` | Candidate default direct document-DAG targets; recursive behavior is not requested. Returns proxies in observed FreeCAD implementations. | Selected. Read on GUI thread only. Do not rely on returned order. | Initially require exact built-in `list` or `tuple`, then one `len()` and indexed reads only; no iteration/materialization. A binding-specific concrete type requires pinned-runtime evidence and focused review before support. Hard per-source and per-phase scan ceilings apply. Missing/raising/wrong type -> `dependency_api_unavailable` or `dependency_relation_read_failed`. |
| `object.InList` | Candidate direct inverse links. | Not read. Incoming dependents are the inverse of returned edges. | Avoids double APIs and inconsistent captures. |
| `getOutList()` / `getInList()` | C++/binding direct getters documented separately from recursive variants. Python exposure can differ by runtime. | Not called by 006E; documentation supports the `OutList` candidate semantics only. | Pinned smoke records whether properties/methods exist without changing production choice. |
| recursive in/out APIs | Transitive closure. | Forbidden. | No fallback. |
| `Group` / GroupExtension | Container membership property with separate semantics. | Not read. | No absence claim. |
| PartDesign Body/Group properties | Body containment and feature ownership/order. | Not read. | Fixture records only whether default `OutList` yields generic DAG links. |
| `Origin` / `OriginFeatures` | Body/Part origin ownership. | Not read. | No origin graph. |
| App::Link linked-object property | Link target with link-specific semantics and possible cross-document behavior. | Not read. Same-document default `OutList` membership may be returned generically. | Cross-document target fails closed. |
| expression engine APIs | Expression source/cause/evaluation. | Forbidden. | No expression text/value evaluation. |
| `Shape`, geometry, placement | Geometric/topological state. | Forbidden. | No fallback. |

The adapter does not call recompute. The fake API models only `activeDocument`,
`listDocuments`, document `Objects`, document scalar/lifecycle reads, object
`Name`, `Label`, `TypeId`, `Document`, and `OutList`.

## Deterministic ordering

Selection and serialization have different frozen duties:

1. Acquire the active document's native `Objects` order.
2. Select a native prefix of at most 500 objects.
3. Allocate/reuse IDs for that prefix provisionally.
4. Select the final returned native prefix under byte constraints.
5. Build nodes for that prefix.
6. Sort nodes by ascending `object_id`, as the frozen schema requires.
7. Canonicalize edges by source and target object IDs.
8. Sort edges by `(source_object_id, target_object_id, relation)`.

The implementation must not select nodes by random opaque ID, label, type,
Name, or Python hash. Opaque ID order is serialization-only.

`OutList` ordering is ignored. Duplicate source/target pairs collapse
canonically. Incoming ordering is the same edge array viewed by target; no
second incoming array exists.

## Node/edge bounds

Frozen wire bounds:

- maximum returned nodes: `MAX_GRAPH_NODES=500`;
- maximum returned edges: `MAX_GRAPH_EDGES=2000`;
- maximum encoded response line: 65,536 bytes including newline;
- maximum attempts: two;
- page limit: 500;
- cursor: unsupported.

006E private adapter safety bounds, proposed for implementation but not wire
schema changes:

- candidate nodes per attempt: 500;
- `OutList` acquisitions per selected object: two per attempt, four per
  request across two attempts;
- maximum direct relation references in one object's acquired `OutList`: 500;
- maximum raw relation references scanned in one capture phase: 4,096;
- maximum raw relation references scanned across both phases of one attempt:
  8,192;
- maximum across two attempts: 16,384.

The 4,096 scan ceiling permits exact truncation of a graph above the 2,000
wire-edge limit while keeping GUI work bounded. Exceeding the per-object or
per-phase scan ceiling returns
`INSPECTION_LIMIT_EXCEEDED/dependency_relation_scan_limit_exceeded`; it does
not return a misleading partial graph. These are named module constants and
must receive boundary tests. They are not caller-configurable.

Every `OutList` acquisition is mechanically bounded:

1. read the attribute without calling or converting it;
2. require `type(value) is list` or `type(value) is tuple` before invoking
   collection hooks; reject subclasses, custom sequences, iterators, and
   binding-specific types by default;
3. call `len()` exactly once and reject negative, over-500, or raising values;
4. acquire exactly indices `0..length-1`;
5. reject any index failure or length inconsistency;
6. never call `list()`, `tuple()`, `iter()`, or consume an arbitrary iterator.

Exact trusted concrete types make under-reporting, over-reporting, and
boolean-returning custom `__len__` hooks impossible. If pinned FreeCAD 1.1.1
returns another concrete type, the initial implementation fails closed with
`dependency_api_unavailable`; adding that exact type requires captured
read-only behavior, bounded indexing proof, a plan/implementation amendment,
and focused review. It is never accepted through a broad `Sequence` check.

The per-phase 4,096 total is checked by summing validated lengths before proxy
mapping can exceed the ceiling. Candidate-node handles and unique non-node
target handles together are bounded by 500 + 4,096 per phase; provisional
non-node handles are discarded and never receive IDs.

The existing `MAX_DOCUMENT_OBJECT_COUNT` remains the active-document hard
collection limit. Exceeding it returns
`INSPECTION_LIMIT_EXCEEDED/document_object_count_limit_exceeded`.

## Truncation model

Node selection comes first. Edges never add target-only nodes.

For one stable captured attempt, define for each proposed final native node
prefix `P`:

```text
K(P) =
  every deduplicated direct relation key whose source is in P and whose target
  was validly captured in the active document; keys use exact lifecycle/proxy
  registry positions and require no target object ID

R(P) =
  members of K(P) whose target is also in P, converted to DependencyEdge and
  sorted by (source_object_id, target_object_id, relation)

C(P) = first 2000 members of R(P)

E(P) = largest exact-byte-fitting prefix of C(P)
```

Relations whose source is outside `P` do not belong to either set, even if
they were inspected while evaluating a larger candidate prefix. This keeps
edge arithmetic local to the final returned-source universe.

The selection algorithm is:

1. Let `candidate_count=min(total_object_count, 500)`.
2. Capture nodes and direct relations for that native object prefix.
3. Prepare identities for those candidate nodes.
4. Start with the largest candidate native prefix.
5. Build `K(P)` from exact proxy/lifecycle registry keys.
6. Build and ID-sort `R(P)` only for targets inside `P`.
7. Set `C(P)` to the first 2,000 members of `R(P)`. Outside-prefix targets
   contribute to omission counts but never consume this wire-edge budget.
8. Apply exact byte fitting lexicographically:
   maximize returned native-prefix node count first, then maximize canonical
   edge-prefix length for that node count.
9. If all selected nodes plus zero edges do not fit, reduce the native node
   prefix until they do.
10. With the largest fitting node count fixed, binary-search `C(P)` for the
    largest fitting prefix `E(P)` because adding one fixed encoded edge is
    monotonic.
11. If an active non-empty document cannot fit one node and zero edges, return
    `INSPECTION_LIMIT_EXCEEDED/response_size_limit_exceeded`.

Truncation fields:

- `omitted_node_count = total_object_count - returned_node_count` when
  positive;
- `object_limit_reached=true` exactly when that count is positive;
- `target_omissions = len(K(P)) - len(R(P))`;
- `edge_cap_omissions = len(R(P)) - len(C(P))`;
- `byte_omissions = len(C(P)) - len(E(P))`;
- `omitted_edge_count = target_omissions + edge_cap_omissions +
  byte_omissions = len(K(P)) - len(E(P))`;
- the three categories are disjoint; outside-prefix targets never consume the
  2,000 member `C(P)` edge budget and never need an object ID;
- `edge_limit_reached=true` exactly when that known edge omission count is
  positive;
- `truncated` is the OR of the object and edge flags;
- absent omission counts are `null`, never guessed zero.

If source nodes are omitted before relation capture because the document has
more than 500 objects, their relations are unknown and not counted as omitted
edges. Therefore:

- `truncated=false` means a complete active-document default direct-link
  graph at the stable snapshot;
- `truncated=true` means a partial graph;
- `omitted_edge_count` is not a global edge total when nodes were omitted;
- no returned edge dangles;
- no consumer may infer absent relationships for omitted nodes.

If byte fitting removes a captured source node, every relation from that source
leaves `K(P)` and has no effect on `omitted_edge_count` or
`edge_limit_reached`. A retained source pointing to that omitted target remains
in `K(P)` and contributes one target omission. Tests must cover
both cases in the same fixture.

No cursor is added. Secure cursor state, signing, expiry, mutation semantics,
and cleanup are outside 006E.

## Snapshot consistency algorithm

The adapter runs only on the GUI thread and allows exactly two attempts. There
is no sleep, polling, nested event loop, recompute, or unbounded retry.

For each attempt:

1. Create one empty `_TargetReferenceLease` in state `ATTEMPT` and one empty
   `_CandidateReferenceLease` in state `HANDLES`. The attempt is enclosed in
   `try/finally`; its `finally` invokes both state-qualified pre-handoff cleanup
   methods on every exit.
2. Assert identity and lifecycle owner thread.
3. Require active object lifecycle capability.
4. Record the exact current generation-state reference and revision.
5. Read `first_document=FreeCAD.activeDocument()`.
6. Return `NO_ACTIVE_DOCUMENT` if no document has been observed; if a
   previously observed document disappeared, continue toward
   `DOCUMENT_CLOSED`.
7. Probe the active document lifecycle.
8. Read and sanitize stable document scalars used by frozen 006D:
   Name, Label, and reviewed modified-state source.
9. Acquire `first_collection=document.Objects`; validate its bounded scalar
   length.
10. Select its native prefix of at most 500 by indexed reads.
11. Probe one lifecycle handle per selected object. Add only provisional
    candidate `object_ref` values to `_CandidateReferenceLease`.
12. Read node label and TypeId, plus internal Name only for lifecycle and
    membership revalidation.
13. For each selected source, acquire default `OutList` once. Require exact
    built-in `list` or `tuple`, then use one validated `len()` plus indexed
    reads only. Reject every other concrete type and any over-limit collection
    without invoking custom iteration or conversion.
14. For each target in the candidate prefix, require its existing captured
    lifecycle handle. For each same-document target outside that prefix,
    look it up by ordered exact proxy comparison in one per-attempt target
    registry. On first phase-one occurrence only, capture sanitized Name,
    acquire one provisional lifecycle handle, and require
    `document.getObject(Name) is target`. If that handle is provisional, add
    only its `object_ref` to the lease while it is in `ATTEMPT`. Allocate no
    target ID.
15. Reject self, external, stale, missing, and unmatchable targets, then build
    a canonical proxy/lifecycle fingerprint without IDs.
16. Enforce per-source and per-phase relation-scan ceilings.
17. Re-read the active document and require the same exact proxy and lifecycle
    epoch.
18. Acquire `second_collection=document.Objects`; require same total length,
    same native prefix length, and exact proxy identity at every index.
19. Re-read document and node scalars and require exact equality.
20. Acquire every selected source's `OutList` a second time through the same
    strict indexed procedure, rebuild the canonical proxy/lifecycle
    fingerprint, and require exact equality with phase one. Reuse the exact
    phase-one registry handle for every outside-candidate target; a new target
    is instability, not a new probe.
21. Revalidate every non-node target by exact proxy, lifecycle handle,
    sanitized Name, `target.Document is document`, and
    `document.getObject(Name) is target`.
22. Require every candidate object lifecycle handle to remain current and every object
    to remain a current member of the same document under its captured Name.
23. Require the generation-state reference/revision to remain unchanged.
24. Read current live documents and prepare one `PreparedObjectBatch` for the
    stable candidate prefix. This provisionally creates/reuses document and
    object IDs and creates one fresh snapshot ID without committing. The
    candidate lease remains in `HANDLES` while the call executes. After the
    batch returns, require a non-throwing true
    `candidate_lease.handoff_to_batch()` before treating the batch as active.
    Until final prefix selection, the local adapter owns active-batch cleanup
    through `prepared_batch.select_prefix(0).discard()`.
25. Convert proxy fingerprints to canonical ID edges, apply deterministic
    prefix, edge, and byte selection, and build the frozen graph.
26. Validate `DependencyGraphSummary` and the top-level
    `InspectionResultEnvelope`.
27. Encode the exact success line and prevalidated conflict line.
28. Revalidate active document, document scalars, collection length and
    indexed membership, all candidate and non-node target lifecycle handles,
    non-node target Name/document membership, and the same generation-state
    reference. Failure still belongs to the local batch and `ATTEMPT` lease
    cleanup paths.
29. Select the final `inner_change` with
    `prepared_batch.select_prefix(final_node_count)`.
30. Construct an inactive graph wrapper around `inner_change` and the same
    lease. Call `transfer_to_graph()` and require a true return.
31. Construct the complete `PreparedDispatchResult`, including exact success
    and conflict bytes and the wrapper state change.
32. Mark the result handed off immediately before returning it to the
    dispatcher.

The adapter has explicit local cleanup phases:

- before `inner_change` exists, failure calls
  `prepared_batch.select_prefix(0).discard()` when a batch exists;
- after `inner_change` exists but before successful lease transfer, failure
  calls `inner_change.discard()`;
- after successful transfer but before handoff, failure calls
  `wrapper.discard()`;
- the outer attempt `finally` always calls `lease.clear_if_attempt_owner()`,
  which clears targets only while the target lease remains in `ATTEMPT`, and
  `candidate_lease.clear_if_handles_owner()`, which clears candidates only
  before successful batch handoff;
- after handoff, local guards are disarmed and the dispatcher owns the wrapper.

The phases are mutually exclusive; a single `finally` may implement them with
an enum/flags, but it must use `if/elif`, not independent cleanup calls.
Success, prepared conflict, timeout, Stop, and abandonment after handoff are
cleaned by the dispatcher through the wrapper. Provisional non-node target
handles are observation proofs, not identity entries.

Why two `OutList` captures are authoritative:

- FreeCAD relationship callbacks may not identify every dependency-relevant
  property reliably;
- all normal FreeCAD reads and GUI mutations are serialized on the GUI thread;
- exact phase-one/phase-two proxy fingerprints detect changes during capture;
- generation revision protects the preparation-to-commit interval when an
  observer callback occurs;
- no read operation invokes code intended to mutate relations.

Attempt one instability discards all provisional handles/batches and mints no
committed IDs. Attempt two may succeed. A second instability returns a
sanitized failure:

- disappeared document -> `DOCUMENT_CLOSED`;
- object collection or active document change ->
  `FREECAD_INSPECTION_FAILED/object_collection_unstable`;
- relation fingerprint change ->
  `FREECAD_INSPECTION_FAILED/dependency_snapshot_unstable`;
- field/getter failure -> stable field/API message code.

## Provisional allocation and prepared completion

006E uses the frozen 006D prepared-completion path.

Before the critical section, the GUI-thread adapter:

- performs all FreeCAD reads and proxy comparisons;
- generates provisional IDs and a snapshot ID;
- creates the full immutable next generation state;
- validates graph and envelopes;
- performs all sorting, deduplication, arithmetic, and random work;
- encodes exact success bytes;
- prevalidates and encodes the bounded conflict outcome;
- creates one `PreparedDispatchResult`.

The final selected node count calls `PreparedObjectBatch.select_prefix(count)`.
Provisional object entries outside that final native prefix are discarded and
cannot enter the committed state.

Before relation capture, each attempt creates one shared
`_TargetReferenceLease` with state:

```text
ATTEMPT -> GRAPH -> CLEARED
ATTEMPT ---------> CLEARED
```

Lease rules:

- it stores a deduplicated ordered list containing only `object_ref` values
  from provisional outside-target handles;
- `add(handle)` is allowed only in `ATTEMPT`, ignores non-provisional handles,
  and deduplicates references by exact reference-object identity;
- `clear_if_attempt_owner()` clears references only in `ATTEMPT`, transitions
  to `CLEARED`, and is otherwise a no-op;
- `claim_graph_cleanup()` returns the detached reference tuple and performs
  `GRAPH -> CLEARED` exactly once; it returns `None` in `ATTEMPT` or
  `CLEARED`;
- `transfer_to_graph() -> bool` is non-allocating and non-throwing; it returns
  true only after performing `ATTEMPT -> GRAPH`, and false without mutation for
  any other current state;
- every clear empties the reference tuple before calling the frozen idempotent
  cleanup helper;
- the lease has no coordinator, ID, FreeCAD callback, proxy dereference, or
  lock; all pre-dispatcher state transitions occur on the GUI thread.

After successful identity selection and result encoding:

1. construct `GraphPreparedStateChange(inner_change, lease)` while the lease
   remains in `ATTEMPT`; the wrapper is inactive because graph cleanup is a
   no-op in that state;
2. if construction raises, the attempt `finally` clears in `ATTEMPT`;
3. invoke `lease.transfer_to_graph()` and check that it returns true; false is
   a pre-transfer failure, so `inner_change.discard()` and attempt lease
   cleanup remain active;
4. after true, mark the inner change transferred so pre-transfer cleanup is
   disabled; attempt `finally` is a no-op and graph cleanup is the only active
   cleanup authority;
5. keep a post-transfer wrapper guard armed until a fully constructed
   `PreparedDispatchResult` is marked handed off; its `finally` calls
   `wrapper.discard()` on construction/return-preparation failure;
6. only the handoff mark disarms the post-transfer guard.

There is always one lease and one state-qualified authority. There is never a
no-owner or double-owner interval.

Candidate references have a separate pre-batch one-shot lease because they
exist before `PreparedObjectBatch` can own cleanup:

```text
HANDLES -> DELEGATED
HANDLES -> CLEARED
```

- `add(handle)` accepts only provisional candidate references in `HANDLES`,
  deduplicated by exact reference-object identity;
- `clear_if_handles_owner()` detaches and clears once only in `HANDLES`;
- after `prepare_object_snapshot()` returns a batch,
  `handoff_to_batch() -> bool` non-throwingly performs
  `HANDLES -> DELEGATED`; false leaves direct guard cleanup active;
- the batch is treated as inactive until that true handoff;
- after true, direct candidate cleanup is permanently disabled and the
  existing batch/inner-change/wrapper chain is the sole candidate cleanup
  route;
- non-provisional candidate references never enter the lease.

The graph adapter's narrow `GraphPreparedStateChange` implements the existing
`PreparedStateChange` protocol:

- `coordinator`, `base_state`, and `next_state` delegate unchanged to the
  selected identity state change;
- it references the shared lease but does not copy or separately own its
  references;
- each cleanup method first calls `lease.claim_graph_cleanup()`; `None` makes
  the entire method a no-op, including no call to `inner_change`;
- the one successful claimant invokes exactly one chosen inner operation:
  `inner_change.discard()` or `inner_change.release_after_commit()`;
- it clears the detached target-reference tuple in `finally`, so target cleanup
  occurs even if the inner operation raises;
- `release_after_commit()` therefore cannot be followed by a later discard of
  selected committed references, and discard cannot be followed by release;
- non-provisional target references never enter the lease and cannot be
  cleared by graph cleanup.

The wrapper adds cleanup routing only. It does not add a coordinator, lock,
generation-state transition, commit branch, proxy dereference, or work inside
the critical section. Every cleanup entry point acts through the same one-shot
lease.

The only critical section is:

```text
completion lock
    -> verify executing/current generation/before deadline
    -> generation coordinator lock
    -> compare exact base state and revision
    -> one immutable state-reference swap
```

No FreeCAD, Qt, schema, random, encoding, socket, logging, or proxy work occurs
inside it.

Outcomes:

- commit wins -> release provisional references and return the pre-encoded
  success;
- lifecycle/revision conflict wins -> discard state change and return the
  pre-encoded `identity_generation_failed` domain outcome;
- timeout/Stop/generation abandonment wins -> discard all provisional state
  and return the existing infrastructure error;
- old-generation results cannot satisfy a new request.

No second commit path is introduced. `document.get_active` and
`document.list_objects` behavior remains unchanged.

## Exact byte-size enforcement

`encode_response_line()` is the sole byte authority. It uses the frozen exact
JSON encoder and includes the newline.

For the actual request ID:

1. build a schema-valid candidate graph;
2. wrap it in top-level `InspectionResultEnvelope`;
3. encode the exact line;
4. compare `len(encoded_line)` to 65,536;
5. reduce edges, then nodes according to the lexicographic selection rule;
6. retain the exact bytes in `PreparedDispatchResult`;
7. supply those prepared bytes to the frozen writer for independent canonical
   re-encoding, equality verification, and size verification;
8. write exactly once only when the re-encoded bytes equal the prepared bytes
   and remain within the limit; mismatch or oversize writes zero bytes.

The adapter does not estimate size, substitute a shorter request ID, omit the
newline, or re-encode after committing identity state.

## Error mapping

Domain outcomes use top-level `InspectionResultEnvelope`. Infrastructure
outcomes use unchanged `ResponseEnvelope` and `ErrorDetails`.

| Condition | Contract |
| --- | --- |
| No active document at stable attempt start | `NO_ACTIVE_DOCUMENT/no_active_document`, retryable per frozen schema. |
| Observed document closes during both bounded attempts | `DOCUMENT_CLOSED/document_closed`. |
| Active document or object prefix remains unstable | `FREECAD_INSPECTION_FAILED/object_collection_unstable`. |
| Direct relationship fingerprint remains unstable | `FREECAD_INSPECTION_FAILED/dependency_snapshot_unstable`. |
| `OutList` missing, wrong type, or unsupported | `FREECAD_INSPECTION_FAILED/dependency_api_unavailable`. |
| `OutList` getter raises | `FREECAD_INSPECTION_FAILED/dependency_relation_read_failed`. |
| Target missing/stale | `FREECAD_INSPECTION_FAILED/dependency_target_unavailable`. |
| Target belongs to another document | `FREECAD_INSPECTION_FAILED/dependency_target_outside_active_document`. |
| Self-reference | `FREECAD_INSPECTION_FAILED/dependency_self_reference_unsupported`. |
| Object lifecycle unavailable | `FREECAD_INSPECTION_FAILED/object_lifecycle_unavailable`. |
| Frozen schema rejects internal result | `FREECAD_INSPECTION_FAILED/schema_validation_failed`. |
| Document hard object limit exceeded | `INSPECTION_LIMIT_EXCEEDED/document_object_count_limit_exceeded`. |
| Private direct-relation scan bound exceeded | `INSPECTION_LIMIT_EXCEEDED/dependency_relation_scan_limit_exceeded`. |
| One minimal non-empty graph cannot fit | `INSPECTION_LIMIT_EXCEEDED/response_size_limit_exceeded`. |
| Node/edge/byte cap can be represented honestly | Successful graph with `truncation`; not an error. |
| Params are not exactly `{}` | Bridge `INVALID_DISPATCH_PARAMS`, non-retryable, before dispatch. |
| Dispatcher timeout | Existing bridge `DISPATCHER_TIMEOUT`; executing late result is abandoned. |
| Shutdown or stopped dispatcher | Existing bridge `FREECAD_SHUTTING_DOWN` or dispatcher unavailable error. |
| Malformed envelope/JSON | Existing bridge `INVALID_REQUEST`. |
| Authentication failure | Existing bridge `AUTHENTICATION_FAILED`. |

No new inspection error enum value is required. Stable lower-snake-case
message codes distinguish the 006E conditions. Raw FreeCAD, Python, PySide,
schema, exception, path, repr, and token details never cross the bridge.

## Threading and lock order

Thread rules:

- socket handlers parse, authenticate, and validate only;
- handlers never dereference FreeCAD proxies or inspect identity state;
- all document, object, `OutList`, target-document, and proxy comparisons run
  on the FreeCAD GUI thread;
- arbitrary callables cannot be registered remotely;
- normal dispatcher queue bounds and deadlines remain in force;
- observer callbacks belong to the current generation and are owner-thread
  checked before any proxy access;
- a wrong-thread callback fails the frozen lifecycle capability without proxy
  dereference;
- double capture is authoritative when callback specificity is insufficient.

Lock order:

1. server `_active_lock` only adds/removes active sockets and is never held
   while waiting;
2. dispatcher `_lock` enqueues/dequeues and is released before Qt emit/wait;
3. GUI adapter performs FreeCAD reads with no completion/coordinator lock held;
4. completion lock protects terminal request state;
5. while holding completion lock, prepared completion may take the one
   coordinator lock;
6. no code under the coordinator lock calls FreeCAD, Qt, socket, encoder,
   random, logger, dispatcher, or another lock.

No relationship-specific lock is added.

## Start/Stop lifecycle

Start:

- creates a fresh coordinator, lifecycle tracker/observer, identity session,
  dispatcher, and server generation;
- statically registers `document.get_dependency_graph` with the existing
  operations map;
- accepts requests only after all generation-owned dependencies are ready.

Stop:

- rejects new socket work;
- cancels queued dispatcher work before execution;
- abandons executing work that loses its deadline/generation;
- discards every uncommitted graph state change;
- disables/removes the current observer through the frozen teardown;
- clears the identity/coordinator state;
- never reuses a stopped dispatcher or old identity session.

Stop -> Start:

- creates fresh document, object, and snapshot identity state;
- old callbacks/results cannot modify or satisfy the new generation;
- a still-open same-looking document receives new document and object IDs.

Repeated Stop and rapid Start -> Stop -> Start remain bounded and reuse the
frozen command lifecycle tests.

## Security and sanitization

006E preserves loopback-only authenticated transport and strict unknown-field
rejection.

The adapter exposes only:

- opaque document/object/snapshot IDs;
- sanitized node label and TypeId;
- fixed edge direction/relation;
- bounded arrays and metadata;
- stable domain message codes.

It never exposes:

- Name as an external ID;
- file paths or usernames;
- raw proxy reprs or memory addresses;
- property names or values;
- expressions;
- token, authorization, or bearer material;
- raw exception or traceback text.

Unsafe label or TypeId data fails schema validation and returns a sanitized
domain error. Evidence uses redacted request correlation and scans for secret,
path, traceback, repr, and memory-address patterns.

## Non-mutation proof

Fixture setup and inspection are separate phases. The real smoke records exact
read-only observation APIs before invoking `document.get_dependency_graph`.

Before/after evidence compares:

- active document safe identity fingerprint;
- open document names/count;
- document Name, Label, object count, and modified state;
- native object order by sanitized Name;
- each fixture object's Name, Label, TypeId, and Visibility;
- direct relationship fingerprint from the same reviewed default `OutList`
  API, recorded with sanitized fixture aliases rather than reprs;
- GUI selection;
- active workbench;
- observable transaction/undo state;
- observable recompute state.

Unsupported observations are recorded as `not_observable` with a reason. No
mutating command is used to measure non-mutation. Fixture creation, relation
creation, label changes, deletion, and reopen operations happen before or
between inspection assertions and are explicitly excluded from the
before/after read-only interval.

Any observable change during one inspection interval fails the smoke.

## Unit-test plan

Protocol/schema tests:

- method constant is exactly `document.get_dependency_graph`;
- request accepts exactly `{}` and rejects every other shape/field;
- frozen `DependencyGraphSummary` field order and wire example;
- known-result registration already accepts the graph without modification;
- node IDs are unique, same-document, and sorted;
- edges are unique, sorted, non-self, and non-dangling;
- direction and relation literals cannot change;
- page count equals node count;
- truncation flag/count invariants and arithmetic;
- 65,535, 65,536, and 65,537 encoded-byte boundaries including newline;
- frozen 006B through 006D fixtures still validate unchanged.

Runtime-state tests:

- all current-generation object change callbacks advance revision;
- Label and unrelated callbacks preserve lifecycle epochs and object identity
  entries while conflicting a prepared graph;
- Name callbacks advance revision and invalidate only the affected object
  identity;
- callback does not read arbitrary property values;
- wrong-thread callback fails closed without proxy dereference;
- old-generation callback cannot affect new coordinator;
- adding private dependency revision state does not alter existing method wire.
- an ADR documentation-link guard points to
  `ADR-0003-prepared-inspection-generation-state.md` or its explicit
  successor.

## Fake-FreeCAD test plan

Dependency semantics:

- no active document;
- empty document -> empty complete graph;
- isolated objects -> nodes with no edges;
- one direct edge with source dependent and target dependency;
- incoming dependent is derivable by edge inversion;
- multiple heterogeneous edges;
- duplicate proxy occurrence deduplicates;
- self-link fails closed;
- missing/stale target fails closed;
- same-document target outside final prefix is omitted without dangling;
- cross-document target fails closed;
- group, Body/Origin, PartDesign chain, and App::Link fixtures prove only
  default `OutList` behavior is returned and no semantic property is read;
- expression fixture proves expression APIs are not called;
- recursive APIs, `InList`, Shape, placement, property dictionaries, and
  recompute raise if touched.

Identity/lifecycle:

- stable document and object IDs across repeated graph/list calls;
- label change preserves object ID and changes captured label;
- Name change follows frozen invalidation/new-ID rule;
- delete/recreate and proxy reuse cannot revive an old ID;
- document close and restart invalidate identities;
- truncated-away newly observed objects commit no IDs;
- failed, retried, timed-out, stopped, and conflict results commit no IDs or
  snapshot IDs;
- existing IDs remain usable across successful 006C/006D/006E calls.

Capture and bounds:

- first unstable relationship capture, second stable capture succeeds;
- two unstable captures fail with `dependency_snapshot_unstable`;
- object create/delete, reorder, rename, and active-document switch mid-capture;
- relation getter missing, raising, malformed, oversized per source, and
  oversized per phase;
- exact trusted list/tuple OutList at 0/500/501, plus rejected custom,
  subclassed, boolean-length, under-reporting, over-reporting, iterator-only,
  and binding-specific collection types before custom hooks are invoked;
- exact two `OutList` reads per selected source per attempt;
- at most two attempts;
- 500/501 node boundary;
- 2,000/2,001 edge boundary below scan ceiling;
- 4,096/4,097 raw relation boundary;
- deterministic result despite shuffled `OutList`;
- node-first and then edge-prefix byte truncation;
- exact omitted counts for inspected sources;
- byte truncation that removes a source excludes that source's links from the
  known-edge universe, while a retained source to an omitted target counts;
- mixed outside-prefix targets and more than 2,000 returnable edges prove
  target omissions do not consume or reorder `C(P)`;
- object 501 used as a target gets a bounded provisional lifecycle proof, one
  known omission, no ID, and fails if deleted/replaced;
- multiple references to one non-weak-referenceable object 501 acquire one
  phase-one handle, reuse it in phase two/final revalidation, and clear only
  that provisional reference on success, retry, conflict, timeout, and Stop;
- non-provisional outside-target references are never cleared by graph cleanup;
- pre-transfer phase-one failure, phase-two retry, preparation failure,
  selection failure, schema/encoding failure, and wrapper-construction failure
  clear each provisional target reference exactly once through the lease's
  `ATTEMPT` path;
- final-revalidation false return/exception occurs before selection/transfer:
  zero transfer calls, one active-batch cleanup, one target `ATTEMPT` clear,
  no wrapper cleanup, and no committed IDs;
- post-transfer prepared-result construction/return-preparation failure,
  success, conflict, timeout, Stop, and abandonment clear through the same
  lease's `GRAPH` claim, with no double clear;
- transfer-boundary hooks cover wrapper-construction failure,
  wrapper-created-but-inactive, and completed `ATTEMPT -> GRAPH`; invoking both
  cleanup entry points at every boundary clears each provisional reference
  once and leaves non-provisional references untouched;
- counting candidate and outside-target references cover failure after batch
  preparation, final revalidation return/exception, final selection,
  wrapper construction, rejected transfer, and prepared-result construction;
  the mutually exclusive batch, inner-change, wrapper, and dispatcher phases
  each clear exactly once and commit no IDs on failure;
- identity/random failure inside `prepare_object_snapshot()` before batch
  return uses the candidate `HANDLES` guard exactly once, target `ATTEMPT`
  cleanup separately, and retains no reference or ID across retry;
- wrapper discard/release before transfer, repeated after transfer, and in
  mixed order after successful release prove one `GRAPH -> CLEARED` claim, one
  chosen inner cleanup total, one target clear, and no later clearing of
  selected committed references;
- node truncation does not claim global omitted-edge total;
- one minimal node too large fails closed;
- 100 repeated calls and bounded concurrent requests.

## Bridge-integration test plan

- authenticated success returns top-level `InspectionResultEnvelope`;
- `NO_ACTIVE_DOCUMENT` and dependency-domain failures use that envelope;
- infrastructure failures use unchanged `ResponseEnvelope`;
- no graph envelope is nested in `ResponseEnvelope.result`;
- request ID correlation is exact;
- invalid params are rejected before queue, Qt emit, adapter, lifecycle,
  identity, random, and ID side effects;
- direct dispatcher submissions with absent/non-object/nonempty params fail
  before operation lookup, queue, pending table, Qt emit, or identity access;
- allowlist adds only `document.get_dependency_graph`;
- forbidden and unknown methods preserve existing results;
- timeout before execution runs no operation;
- executing timeout/Stop abandons and discards prepared graph state;
- lifecycle revision conflict returns prevalidated domain conflict;
- old generation cannot deliver to a new request;
- exact prepared encoded bytes reach writer;
- writer independently re-encodes; equal prepared bytes cause one write while
  mismatch or oversize causes zero writes;
- no token/raw exception leakage;
- MCP server registers no public dependency tool;
- existing handshake, probe, get-active, and list-objects tests remain green.

## Packaging plan

Expected staged additions:

- request protocol module/export as selected during implementation;
- `OpenCADBridge/dependency_graph_adapter.py`.

`scripts/build_freecad_addon.py` must list every new add-on source explicitly.
The existing bundled `opencad_protocol` copy remains authoritative inside the
staged add-on.

Tests:

- source/staged manifest parity;
- staged graph schema and request import;
- staged adapter package import;
- staged root-loader fallback import;
- fresh process with repository paths removed;
- relevant `sys.modules` entries cleared;
- backup scan-path guard;
- build twice with identical intended file inventory;
- no `__file__` or correct `__package__` dependency in `InitGui.py`;
- no editable repository package required by FreeCAD.

## Real FreeCAD smoke plan

Pinned target remains the validated environment:

- FreeCAD 1.1.1 x86_64;
- Windows 11;
- FreeCAD Python 3.11.14;
- OCCT 7.8.1;
- matching PySide/Qt metadata where available.

Mandatory fixtures:

1. no active document;
2. empty document;
3. isolated objects;
4. Box plus isolated object;
5. Body, Sketch, and Pad direct dependency chain;
6. group/container fixture;
7. same-document App::Link where practical;
8. object label change;
9. object delete/recreate;
10. 100 repeated calls;
11. bounded concurrent burst;
12. high-node fixture near 500;
13. high-edge fixture near 2,000 and relation-scan ceiling where practical;
14. long sanitized labels near the byte boundary;
15. Stop -> Start identity reset;
16. final listener/process cleanup.

Pinned-runtime API probe records:

- whether `OutList`, `InList`, direct getter methods, and recursive methods are
  present;
- exact default `OutList` behavior for simple property link, group, Body,
  Sketch/Pad, and App::Link fixtures;
- direct versus transitive observations;
- duplicate/self/external-target behavior where safely constructible;
- callback property names and generation revision change after a dependency
  edit;
- whether the reads alter modified/recompute/transaction state;
- latency summaries for empty, normal, high-node, and high-edge fixtures.

Mandatory assertions:

- graph direction is dependent -> dependency;
- every returned edge endpoint is a returned node;
- repeated stable calls reuse document/object IDs and mint fresh snapshot IDs;
- graph node IDs agree with `document.list_objects`;
- label-only change preserves ID;
- delete/recreate and Stop -> Start change IDs;
- `truncated=false` fixtures match an independently captured direct
  relationship fingerprint;
- no mutation and no secret/path/repr leakage.

Timing races such as exact timeout-versus-commit and close-during-capture are
attempted only when deterministic and safe. If not reproduced, the report says
`not_reproduced` and relies on automated race tests; it never records a false
runtime pass.

The high-edge status is mandatory evidence. It may be either:

- `reproduced`, with validated edge/truncation/latency facts; or
- `not_reproduced`, with the exact safe-fixture limitation and automated
  boundary-test references.

It may not be omitted or represented by an unvalidated PASS statement.

No real FreeCAD launch, installed add-on replacement, or smoke occurs during
planning or initial implementation.

## Evidence plan

Planned directory:

```text
tests/evidence/dependency-inspection/
```

Planned files:

- `environment.json`;
- `api-capability-map.json`;
- `no-active-document.json`;
- `empty-document.json`;
- `isolated-objects.json`;
- `partdesign-chain.json`;
- `group-container.json`;
- `app-link.json`;
- `identity-lifecycle-summary.json`;
- `repeated-100-summary.json`;
- `concurrent-burst-summary.json`;
- `bounds-summary.json`;
- `restart-summary.json`;
- `non-mutation-before.json`;
- `non-mutation-after.json`;
- `manual-test-report.md`.

Evidence includes schema/protocol/runtime versions, fixture aliases, exact
method, request correlation summary, returned counts, truncation, safe ID
continuity summaries, direct-link fingerprints, callback observations,
non-mutation comparison, and cleanup.

Evidence excludes token/auth/bearer text, full local paths, usernames, raw
FreeCAD reprs, tracebacks, memory addresses, arbitrary exception text,
expressions, and secret-like values.

The manual report records and runs a case-insensitive scan for:

- `OPENCAD_BRIDGE_TOKEN`, `token`, `authorization`, `bearer`;
- `traceback`, `C:\Users\`, `/home/`;
- `0x[0-9A-Fa-f]+`;
- 64-hex strings;
- long base64/base64url secret-like strings.

The checked-in validator constructs sensitive literals from fragments so the
report can describe its scan without matching itself. It scans every evidence
artifact, including the report; there is no blanket file or line exclusion.
Before long-base64 detection it permits only exact frozen `doc_`, `obj_`,
`snap_`, and `ids_` opaque-ID forms in schema-approved fields. The exact
command and zero-unexpected-finding result are preserved.

Implementation adds
`scripts/validate_dependency_inspection_evidence.py` and negative unit tests.
The validator must parse and recompute rather than trust PASS text:

- pinned runtime, protocol, method, schema, and fixture inventory;
- node/edge ordering, uniqueness, direction, no self-edge, and no dangling
  endpoint;
- page and truncation arithmetic, including final-prefix known-edge counts;
- exact response-line byte lengths;
- stable identity across calls, fresh snapshots, delete/recreate, and restart;
- repeated/concurrent sample counts and latency arithmetic;
- mandatory high-node/high-edge status, allowing only the explicit
  `reproduced` or `not_reproduced` shapes;
- non-mutation before/after comparison;
- listener, observer, and process cleanup;
- context-aware sanitation across every artifact.

Mutated-fixture tests must reject false counts, wrong versions, inconsistent
timing, missing high-edge status, dangling edges, false PASS, and planted
secret/path/repr/address material.

## Expected files

Production files expected during implementation, not modified by this
planning gate:

- `packages/protocol/opencad_protocol/dependency_inspection.py` - method
  constant and exact empty request model;
- `packages/protocol/opencad_protocol/__init__.py` - request/method exports;
- `apps/freecad_addon/OpenCADBridge/dependency_graph_adapter.py` - bounded
  GUI-thread graph adapter;
- `apps/freecad_addon/OpenCADBridge/generation_state.py` - conservative
  dependency-relevant revision state if required;
- `apps/freecad_addon/OpenCADBridge/document_lifecycle.py` - advance revision
  for valid current-generation object-change callbacks;
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py` - defense-in-depth exact
  request validation for direct submissions;
- `apps/freecad_addon/OpenCADBridge/bridge_server.py` - method validation and
  routing;
- `apps/freecad_addon/OpenCADBridge/commands.py` - static operation wiring;
- `scripts/build_freecad_addon.py` - staged adapter inclusion.
- `docs/adr/ADR-0003-prepared-inspection-generation-state.md`, or one narrow
  successor ADR - record revision-only versus Name identity invalidation,
  bounded non-node target lifecycle proof, and unchanged lock order.

Protocol result files not expected to change:

- `packages/protocol/opencad_protocol/dependency_graph.py`;
- `packages/protocol/opencad_protocol/inspection_errors.py`;
- `packages/protocol/opencad_protocol/envelope.py`;
- `packages/protocol/opencad_protocol/object_listing.py`.

Public MCP files not expected to change:

- `apps/mcp_server/opencad_mcp/server.py`;
- `apps/mcp_server/opencad_mcp/tools/`;
- `packages/freecad_adapter/`.

Planned tests:

- `tests/test_dependency_inspection_protocol.py`;
- `tests/test_dependency_graph_adapter_fake.py`;
- `tests/test_dependency_graph_bridge.py`;
- focused additions to lifecycle, dispatcher, packaging, scope-guard, and
  evidence-validation tests.
- `scripts/validate_dependency_inspection_evidence.py`;
- `tests/test_validate_dependency_inspection_evidence.py`.

Planned post-review evidence/docs:

- `tests/evidence/dependency-inspection/`;
- one 006E runtime review;
- one 006E milestone document only after real smoke passes.

## Implementation issue breakdown

006E-A - Strict request and routing:

- add exact request model and method constant;
- validate before dispatcher side effects;
- add exactly one bridge allowlist route;
- preserve envelope split.

006E-B - Dependency revision and identity integration:

- reuse one coordinator, observer, lifecycle tracker, and identity session;
- advance revision conservatively on valid object-change callbacks;
- preserve wrong-thread fail-closed behavior;
- add no edge IDs or second identity map.

006E-C - GUI-thread dependency adapter:

- implement exact two-attempt algorithm;
- capture native node prefix, scalars, lifecycle handles, and direct OutList
  fingerprints twice;
- enforce private relation scan bounds;
- reject semantic, recursive, cross-document, self, and stale cases as
  specified.

006E-D - Graph preparation:

- provisionally resolve 006D identities;
- canonicalize/deduplicate direct edges;
- select node prefix then edge prefix;
- build frozen graph and exact truncation;
- enforce exact bytes;
- return one `PreparedDispatchResult`.

006E-E - Automated verification and packaging:

- add protocol, fake, lifecycle, bridge, dispatcher race, scope, and staged
  tests;
- run ruff, format check, pyright, pytest;
- build staged add-on twice;
- run clean loader tests independently.

006E-F - Independent implementation review:

- review scope, semantics, bounds, identities, lifecycle, capture, prepared
  commit, errors, byte path, loader, and regression coverage;
- remediate before real smoke;
- require exact recommendation `READY FOR REAL GUI SMOKE`.

006E-G - Pinned runtime and freeze:

- rebuild and replace installed add-on only after approval;
- run mandatory fixtures and non-mutation evidence;
- sanitize/scan evidence;
- write runtime review and milestone;
- commit/tag only after every gate and explicit instruction.

## Risks and alternatives

Risks:

- FreeCAD 1.1.1 `OutList` exposure or behavior may differ from current
  documentation.
- Default `OutList` intentionally collapses underlying causes into one
  document-DAG link and cannot answer semantic "why."
- Relationship callbacks may be absent or too broad.
- Cross-document App::Link targets cannot fit the frozen same-document node
  contract.
- Random stable object IDs require native-prefix selection to avoid random
  membership while frozen wire ordering still requires ID sorting.
- Very dense graphs can exceed GUI work, wire edges, or byte bounds.
- Frozen truncation lacks a global omitted-edge count when source nodes are
  omitted.
- A relation may change after capture through an unusual external-thread
  mechanism; GUI serialization, lifecycle revision, and prepared state
  comparison must all hold.

Chosen alternatives:

- use default direct `OutList`, not `InList`, recursive traversal, semantic
  properties, or geometry;
- use frozen graph unchanged, not ObjectSummary enrichment or a new edge list;
- use exact `{}` active-document method, not caller-selected roots/filters;
- fail closed for cross-document targets rather than return dangling or
  misleading same-document nodes;
- hard-fail beyond the private 4,096 relation scan ceiling rather than perform
  unbounded work;
- use no cursor;
- report only known omitted edge counts and define partial completeness
  explicitly;
- use double capture plus revision, not callback-only consistency;
- preserve one prepared commit path.

Owner-decision stop condition:

- If pinned FreeCAD 1.1.1 proves default direct `OutList` is unavailable,
  mutating, recursive-only, or cannot be represented as the frozen generic
  `depends_on` relation without making a false semantic claim, implementation
  stops before freeze for an owner decision. It must not silently substitute
  InList, Group, expression, property, or geometry reads.

## Acceptance criteria

006E implementation is acceptable only when:

- `document.get_dependency_graph` is the sole new internal method;
- params are exactly `{}` and invalid params have zero GUI/identity side
  effects;
- frozen `DependencyGraphSummary` is unchanged;
- default direct non-recursive `OutList` membership is the sole relationship;
- source means dependent and target means dependency;
- no containment, grouping, order, Link cause, expression cause, geometry, or
  derived semantics are claimed;
- all FreeCAD reads and proxy comparisons occur on the GUI thread;
- node candidates use native document order;
- wire nodes and edges satisfy frozen ID ordering;
- IDs reuse 006D identity and no failed/abandoned result commits provisional
  IDs;
- double capture, lifecycle handles, generation revision, and prepared commit
  prevent partial race success;
- maximum nodes, edges, relation reads, attempts, and bytes are enforced;
- truncation is honest, with no dangling IDs or false global edge count;
- domain/infrastructure envelope split remains frozen;
- no raw errors, paths, reprs, memory addresses, or secrets escape;
- existing 006C/006D behavior and tests remain green;
- staged add-on works without repository paths;
- independent review recommends `READY FOR REAL GUI SMOKE`;
- pinned runtime proves API feasibility, identity behavior, non-mutation, and
  evidence sanitation;
- no public MCP tool or CAD mutation is added.

## Definition of Done

006E is done only after:

- this independently approved plan is implemented;
- all focused production reviews are resolved;
- ruff, format check, pyright, and full pytest pass;
- staged add-on builds twice and clean-loader tests pass;
- real FreeCAD 1.1.1 smoke passes mandatory fixtures;
- evidence under `tests/evidence/dependency-inspection/` is complete and clean;
- runtime review recommends freeze;
- milestone document records exact semantics and limitations;
- commit/tag occur only after explicit approval.

Planning readiness is not implementation completion and does not freeze 006E.

## Rollback

006E stores no persistent graph data and performs no mutation.

Implementation rollback:

- stop the bridge;
- remove the single method route and static operation;
- remove the graph adapter and request model/export;
- restore object-change callback revision behavior if 006E added only a
  private conservative sequence;
- remove staged adapter inventory;
- rebuild/reinstall the frozen 006D add-on if real smoke had begun.

No document migration, property cleanup, file conversion, database rollback,
or FreeCAD model repair is required.

## Deferred work

Deferred:

- public dependency MCP tools;
- parent/child and containment graphs;
- group/Body/Origin semantic classification;
- feature order;
- App::Link or assembly-specific graph contracts;
- expression source/cause inspection;
- transitive closure and graph query;
- cursor/persistent snapshots;
- detailed property inspection;
- geometry/topology relationships;
- mutation impact execution, transactions, validation, and rollback;
- CAD-IR graph integration;
- ForgeBench promotion.

## Decision log

1. Reuse frozen `DependencyGraphSummary` unchanged. It already carries the
   required bounded same-document graph and is a known inspection result.
2. Select one method, `document.get_dependency_graph`, with exact `{}` params
   and implicit active document.
3. Define `depends_on` only as default non-recursive `OutList` membership,
   with source dependent and target dependency.
4. Do not separately read `InList`; incoming dependents are graph inversion.
5. Do not read Group, Body, Origin, Link-target, expression, Shape, geometry,
   or arbitrary properties.
6. Select nodes by native document prefix, then serialize by frozen opaque-ID
   order.
7. Add no edge ID. Canonical source/target/relation is sufficient.
8. Reuse one coordinator, lifecycle tracker, observer, identity session, and
   prepared completion path.
9. Use double relation capture as authoritative and conservative revision
   advancement as supplemental race protection.
10. Bound returned nodes at 500, returned edges at 2,000, one-source relation
    references at 500, one-phase scanned references at 4,096, attempts at two,
    and exact response bytes at 65,536 including newline.
11. Maximize native-prefix node count before canonical edge count under bytes.
12. Fail closed for self, stale, or cross-document targets and for scan work
    beyond the private bound.
13. `truncated=false` is the only complete-graph claim. Known omitted edges do
    not pretend to include uninspected omitted sources.
14. Keep domain outcomes in `InspectionResultEnvelope` and infrastructure
    outcomes in unchanged `ResponseEnvelope`.
15. Keep 006D ObjectSummary relationship arrays unchanged and add no public
    MCP tool.
16. Review 01 H1 accepted: every valid object-change callback advances
    revision, but only Name invalidates object identity.
17. Review 01 H2 accepted: edge omission arithmetic is defined over the final
    retained-source known-edge universe.
18. Review 01 H3 accepted: outside-prefix targets receive bounded provisional
    lifecycle/membership proof, no ID, and final revalidation.
19. Review 01 M1-M3 accepted: add defensive dispatcher validation, update the
    actual prepared-generation ADR, and require indexed non-materializing
    OutList extraction.
20. Review 01 M4-M5 accepted: add a strict recomputing evidence validator and
    context-aware all-artifact scan.
21. Review 01 L1 accepted: preserve writer re-encoding/equality checks and
    zero-write mismatch behavior.
22. Focused review 02 H1 accepted: formalize `K(P)`, `R(P)`, `C(P)`, and
    `E(P)` so no-ID targets count as target omissions but never consume or
    reorder the wire-edge cap.
23. Focused review 02 H2 accepted: one per-attempt deduplicated target registry
    reuses phase-one handles, and one cleanup-only prepared-state wrapper owns
    every provisional outside-target reference across all terminal paths.
24. Focused review 02 M1 accepted: accept only exact built-in list/tuple
    `OutList` initially; reject custom/subclass/binding-specific collections
    before hooks, and require evidence plus focused review for another concrete
    runtime type.
25. Focused review 03 H1 accepted: provisional outside-target references need
    an owner from first acquisition through every early failure and after
    prepared-result creation, without adding a commit path.
26. Focused review 04 H1 accepted: implement that requirement with one
    `_TargetReferenceLease` in `ATTEMPT`, `GRAPH`, or `CLEARED`. Attempt and
    graph cleanup are state-qualified calls on the same lease; the wrapper is
    inactive until a non-throwing transition, so no transfer boundary has zero
    or two logical owners.
27. Focused review 05 H1 accepted: make prepared handoff total as well as target
    handoff. Before transfer, local cleanup owns either `PreparedObjectBatch`
    or `inner_change`; after checked boolean transfer, a wrapper guard owns both
    candidate and target cleanup until a complete `PreparedDispatchResult` is
    marked handed off. The phases are mutually exclusive.
28. Focused review 06 H1 accepted: wrapper cleanup first claims the same
    one-shot `GRAPH -> CLEARED` lease; only the successful claimant may invoke
    one inner discard/release operation. Repeated or mixed cleanup is a total
    no-op and cannot clear selected committed references.
29. Focused review 06 H2 accepted: provisional candidate handles have a
    separate `HANDLES` guard from first probe until a checked batch handoff, so
    failure inside identity preparation cannot leak a strong reference.
30. Focused review 06 M1 accepted: final revalidation remains pre-selection and
    pre-transfer; its tests require batch plus target-ATTEMPT cleanup and zero
    graph-wrapper cleanup.
31. Focused review 07 found no Critical, High, Medium, or Low findings,
    confirmed every prior remediation, and recommended exactly
    `READY FOR IMPLEMENTATION`.

Independent review findings and remediation decisions will be appended here
before the planning gate is closed.

## Independent-review checklist

- Is one internal method the narrowest useful product answer?
- Does frozen graph reuse avoid changing 006D contracts?
- Is the sole edge meaning precise enough to avoid semantic overclaim?
- Are parent/child, group, Body/Origin, Link, expression, and geometry
  boundaries explicit?
- Is source dependent and target dependency everywhere?
- Can relationship absence be inferred only from a complete stable graph?
- Does native-prefix selection coexist correctly with frozen ID ordering?
- Can any edge dangle, duplicate, or self-reference?
- Can cross-document targets leak or be silently omitted?
- Are omitted node/edge counts honest when source nodes are uninspected?
- Are per-object, per-phase, edge, node, retry, and byte bounds sufficient?
- Is the lexicographic byte-selection algorithm deterministic and monotonic?
- Are exact FreeCAD API acquisitions and fallback rules specified?
- Are all proxy reads and comparisons GUI-thread-only?
- Is callback behavior supplemental to exact double capture?
- Can any callback/Stop/timeout/revision race commit IDs after losing?
- Is there exactly one prepared state commit path and correct lock order?
- Are errors stable, sanitized, and carried in the correct envelope?
- Do tests cover semantic fixtures without promoting semantic claims?
- Do fake tests prohibit forbidden getters and prove bounded reads?
- Does staged loader coverage exclude repository paths?
- Does real smoke prove pinned API behavior and non-mutation?
- Is there still no public MCP tool, mutation, Work schema, commit, or tag?
