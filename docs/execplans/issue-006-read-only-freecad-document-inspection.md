# Issue 006 ExecPlan: Read-only FreeCAD Document Inspection

## 1. Purpose

Issue 006 adds the first bounded read-only view of the active FreeCAD document for
Codex and other MCP clients. The milestone must let clients inspect structured,
immutable snapshots of document and object metadata without mutating the document,
changing GUI state, or exposing arbitrary Python.

The milestone starts from the frozen Phase 1/2 bridge-handshake release:

- Commit: `6011dc5`
- Tag: `bridge-handshake-v0.1.0`
- Branch: `feat/read-only-document-inspection`
- Validated runtime: FreeCAD 1.1.1, Python 3.11.14, OCCT 7.8.1 on Windows 11

The handshake code and authentication semantics are not design targets for this
milestone except where a new read-only method must reuse the existing bridge
transport safely.

## Progress

006A - Main-thread dispatcher: Complete.

- Validated in real FreeCAD 1.1.1 GUI.
- Evidence: `tests/evidence/main-thread-dispatcher/`.
- Milestone: `docs/milestones/main-thread-dispatcher-v0.2.0.md`.
- No document inspection or mutation API was exposed.

## 2. Current Architecture

The current architecture is intentionally narrow:

```text
Codex/MCP client
    -> STDIO
OpenCAD MCP server
    -> authenticated loopback RPC
FreeCAD add-on bridge
    -> cached runtime snapshot collected by FreeCAD GUI command
FreeCAD GUI/main thread
```

The FreeCAD add-on currently starts a threaded loopback TCP server from the GUI
command lifecycle. Socket-handler threads validate the bridge envelope, compare
the per-session token, reject forbidden methods, and serve only
`bridge.handshake`. The handshake response is built from a cached immutable
runtime snapshot collected during `OpenCAD_StartBridge`.

That cached snapshot architecture is sufficient for connection health because it
does not need live FreeCAD document access after server start. It is insufficient
for read-only inspection because document objects, labels, dependency state,
dirty state, active document identity, and recompute state are live FreeCAD GUI
state. Socket-handler threads must not call FreeCAD APIs directly.

## 3. Proposed Architecture

Issue 006 introduces a main-thread dispatcher and a read-only snapshot adapter:

```text
MCP request
    -> MCP tool schema validation
BridgeClient request
    -> authenticated loopback RPC
Bridge socket-handler thread
    -> bounded dispatcher submission
Qt queued signal/event
    -> FreeCAD GUI/main thread
FreeCAD read-only adapter
    -> immutable typed snapshot
Bridge response
    -> MCP tool result
```

The new pieces must be separated:

- Protocol schemas: typed request/result/error models under `opencad_protocol`.
- FreeCAD main-thread dispatcher: one bounded queue, Qt wakeup, request
  correlation, deadline handling, and shutdown behavior.
- FreeCAD read-only adapter: allowlisted FreeCAD API reads that produce plain
  immutable snapshot dictionaries/dataclasses.
- Snapshot/identity layer: session-scoped IDs and stale-ID detection.
- Bridge RPC registration: route approved read-only methods to the dispatcher.
- MCP tools: small user-facing wrappers over the bridge client.

The bridge remains local-only and authenticated. No generalized plugin framework
is introduced.

## 4. Main-thread Dispatcher Design

The dispatcher must be the first implementation sub-milestone, Issue 006A. No
document inspection API should be exposed until the dispatcher is proven in real
FreeCAD.

FreeCAD 1.1.1 on the validated machine exposes PySide 6.8.3 with
`QtCore.QObject`, `QtCore.Signal`, `QtCore.QTimer`, and
`QtCore.Qt.QueuedConnection`. The preferred dispatcher is a `QObject` created
on the FreeCAD GUI/main thread during `OpenCAD_StartBridge`.

Planned mechanism:

1. `OpenCAD_StartBridge` creates a `MainThreadDispatcher(QObject)` before the
   bridge server starts.
2. The dispatcher owns a bounded in-memory queue of immutable `DispatchRequest`
   records and a pending-result table keyed by a generated `dispatch_id`.
3. The dispatcher defines a PySide `Signal(object)` or `Signal(str)` connected
   to a slot with `Qt.QueuedConnection`.
4. A socket-handler thread calls `dispatcher.submit(request, deadline)` and then
   waits on a per-request `threading.Event` or equivalent future.
5. `submit` stores the pending request, emits the Qt signal, and returns only
   after result, error, timeout, or shutdown.
6. The queued slot runs on the receiver object's Qt thread, verifies it is on
   the GUI thread where practical, drains a bounded number of queued requests,
   calls the read-only adapter, stores the immutable result/error, and wakes the
   waiting handler.

Request correlation:

- The bridge envelope `request_id` stays the external protocol correlation ID.
- The dispatcher generates a separate `dispatch_id` for internal queue/result
  correlation.
- Each result records the method name, `request_id`, `dispatch_id`, deadline,
  start/end monotonic timestamps, and a snapshot ID when a snapshot is produced.
- The bridge response always uses the original envelope `request_id`.

Timeout and cancellation behavior:

- The bridge client deadline remains total, not a per-step timeout.
- The socket handler computes remaining time before dispatcher submission.
- If the request is not yet executing when the deadline expires, the pending
  record is marked cancelled and skipped by the GUI slot.
- If the GUI slot has already begun an allowlisted FreeCAD read, it is not
  force-killed. The handler returns `DISPATCHER_TIMEOUT`; the late result is
  discarded when it completes.
- Adapter functions must be small and bounded so in-progress reads are expected
  to finish quickly.

Shutdown behavior:

- `OpenCAD_StopBridge` stops accepting new socket requests, closes active
  sockets, and tells the dispatcher to shut down.
- Dispatcher shutdown rejects new submissions with
  `FREECAD_SHUTDOWN_IN_PROGRESS`.
- Queued but not executing requests are marked cancelled and awakened.
- An executing GUI-thread inspection is allowed to finish, but stop waits only a
  bounded interval and drops any late result after shutdown.
- The dispatcher disconnects the Qt signal during teardown if the binding allows
  it, clears pending records, and releases identity records owned by the bridge
  session.

Deadlock prevention:

- The GUI thread never waits on socket-handler threads.
- Socket-handler threads never take locks while calling into Qt or while waiting
  for completion.
- The dispatcher queue is bounded and returns `BRIDGE_BUSY` or
  `DISPATCHER_UNAVAILABLE` instead of blocking indefinitely.
- There is no nested dispatch. Adapter code must not call back into the bridge
  client or socket server.
- Handler waits are deadline-bound and active requests are closed during bridge
  stop.

Exception handling:

- All exceptions raised on the GUI thread are caught at the dispatcher boundary.
- Client responses receive sanitized structured errors only. No traceback,
  filesystem path, token, local username, raw `repr()`, or FreeCAD object
  representation is returned.
- Detailed local diagnostics, if added later, must be redacted and opt-in.

Proof requirement:

- Unit/fake dispatcher tests are not enough. Issue 006A must include a real
  FreeCAD GUI smoke test proving that a request emitted from a socket-handler
  thread executes on the GUI/main thread through Qt queued dispatch.

## 5. Protocol Schemas

All schemas reject unknown fields and serialize deterministically. The existing
`RequestEnvelope` and `ResponseEnvelope` remain versioned by protocol `0.1`
unless a deliberate protocol bump is accepted in review.

### Document Summary

`DocumentSummary` should include:

- `schema_version`: e.g. `"document-summary/0.1"`
- `snapshot_id`: session-scoped snapshot ID
- `document_id`: session-scoped document ID
- `freecad_name`: internal FreeCAD document name, documented as local and not
  globally stable
- `label`: sanitized user-facing label, length-bounded and redacted if it looks
  like an absolute local path
- `is_active`: boolean
- `object_count`: non-negative integer
- `is_modified`: dirty/modified status where observable
- `recompute_status`: `"clean"`, `"touched"`, `"invalid"`, or `"unknown"`
- `protocol_version`

No file path, save path, or document filename is returned in this milestone.

### Object Summary

`ObjectSummary` should include:

- `schema_version`: e.g. `"object-summary/0.1"`
- `snapshot_id`
- `document_id`
- `object_id`: session-scoped object ID
- `freecad_name`: internal object name, documented as local and not globally
  stable
- `label`: sanitized and length-bounded label
- `type_id`: sanitized `TypeId`
- `is_visible`: boolean or `null` when visibility cannot be read safely
- `parent_ids`: bounded list of session object IDs
- `child_ids`: bounded list of session object IDs
- `inbound_dependency_ids`: bounded list of session object IDs
- `outbound_dependency_ids`: bounded list of session object IDs
- `status`: `"ok"`, `"touched"`, `"invalid"`, `"error"`, or `"unknown"`
- `has_shape`: boolean or `null`; do not inspect shape geometry
- `property_categories`: bounded metadata only, such as category names and
  counts, with no arbitrary property values

The milestone must not expose unrestricted property values. It must not return
live FreeCAD objects or raw `repr()` values.

### Dependency Graph

`DocumentDependencyGraph` should include:

- `schema_version`: e.g. `"document-dependency-graph/0.1"`
- `snapshot_id`
- `document_id`
- `edge_direction`: fixed string `"dependent_to_dependency"`
- `nodes`: deterministic list of `{object_id, type_id, label}`
- `edges`: deterministic list of `{from_object_id, to_object_id, kind}`
- `limits`: applied `max_nodes`, `max_edges`, and `max_payload_bytes`
- `truncated`: boolean
- `truncation_reason`: null or stable reason string
- `next_page_token`: null unless pagination is implemented for the method

Edge direction is `dependent -> dependency`: if Pad uses Sketch, the edge is
`Pad -> Sketch`. Hierarchy is represented separately from dependency edges.

The graph is bounded by maximum nodes, maximum edges, maximum serialized payload,
and deterministic ordering. The first implementation may prefer truncation over
pagination; pagination should be added only if the identity/snapshot model can
make page tokens honest and stale-safe.

## 6. Identity Model

Identifiers returned to MCP clients are session-scoped and opaque:

- Documents: `doc_<uuid-or-nonce>`
- Objects: `obj_<uuid-or-nonce>`
- Snapshots: `snap_<monotonic-sequence>_<nonce>`

They are generated by an in-memory identity registry owned by the active bridge
session. They are not stable across FreeCAD restart, bridge restart, document
close/reopen, file save/open, or future database resets.

Internal resolution:

- Document IDs map to an internal record containing the FreeCAD document name,
  a session generation, and a private object identity/fingerprint when safely
  available. The private fingerprint is never returned to clients.
- Object IDs map to document ID plus FreeCAD object name and a private object
  identity/fingerprint when safely available.
- Snapshot IDs map to immutable serialized data or a short-lived page context,
  not to live FreeCAD objects.

Staleness:

- Document close or reopen invalidates document and object IDs for that document.
- Object deletion in a later milestone invalidates the object ID and returns
  `STALE_OBJECT_ID` or `OBJECT_NOT_FOUND`.
- Label rename does not invalidate an object ID if the same live object is still
  resolved.
- Internal object name changes, if FreeCAD permits them, invalidate the old ID.
- Identity mappings live only in memory for now. No graph memory or database is
  introduced.

Raw object names, `Face3`, `Edge7`, Python memory addresses, and FreeCAD object
`repr()` values must not be described as globally stable identifiers.

## 7. API/Tool Surface

Proposed operations and recommendations:

1. `get_active_document`: include document summary and recompute status. This is
   the first document-level read-only method after dispatcher validation.
2. `list_document_objects`: return bounded object summaries for a document ID or
   the active document. This should be paginated or truncation-aware from day one.
3. `inspect_object_summary`: return one bounded object summary by session-scoped
   object ID. It should not expose arbitrary properties.
4. `get_document_dependency_graph`: return a bounded graph using
   `dependent_to_dependency` edge direction.
5. `get_recompute_status`: defer as a standalone operation. Recompute status
   should be included in `get_active_document`; a separate tool can be added
   later only if clients need a lightweight status-only call.

Bridge method names should be explicit and narrow, for example:

- `document.get_active`
- `document.list_objects`
- `document.inspect_object`
- `document.get_dependency_graph`

MCP tool names should stay user-facing but exact:

- `get_active_document`
- `list_document_objects`
- `inspect_object_summary`
- `get_document_dependency_graph`

No create, edit, delete, save, recompute, macro, Python, shell, screenshot, file,
export, or GUI selection operations are included.

## 8. Error Taxonomy

Stable errors to add or map:

| Error | Retryable | Meaning |
| --- | --- | --- |
| `NO_ACTIVE_DOCUMENT` | false | No active FreeCAD document exists. |
| `DOCUMENT_CLOSED_DURING_INSPECTION` | true | The target document closed while a snapshot was being collected. |
| `OBJECT_NOT_FOUND` | false | The requested object does not exist in the target document. |
| `STALE_OBJECT_ID` | false | The session-scoped object ID no longer resolves to the same live object. |
| `DISPATCHER_UNAVAILABLE` | true | Bridge is reachable but no GUI dispatcher is running. |
| `DISPATCHER_TIMEOUT` | true | Request exceeded the dispatcher deadline. |
| `FREECAD_SHUTDOWN_IN_PROGRESS` | true | FreeCAD or the bridge is shutting down. |
| `OBJECT_COUNT_LIMIT_EXCEEDED` | false | The document exceeds the configured object limit for this method. |
| `RESPONSE_TRUNCATED` | false | Result was intentionally truncated to preserve limits. |
| `FREECAD_INTERNAL_ERROR` | false | A sanitized FreeCAD exception occurred. |
| `FREECAD_BRIDGE_MALFORMED_RESPONSE` | true | MCP-side client received malformed bridge data. |

Existing errors such as `AUTHENTICATION_FAILED`, `INVALID_REQUEST`,
`METHOD_NOT_FOUND`, `FORBIDDEN_METHOD`, `PAYLOAD_TOO_LARGE`, `BRIDGE_BUSY`, and
`INTERNAL_ERROR` remain valid. Error messages must be short and sanitized.

## 9. Security and Payload Limits

Planned limits:

- Maximum request payload: keep existing `MAX_PAYLOAD_BYTES` unless a protocol
  review changes it.
- Maximum response payload: same bridge payload ceiling, enforced before send
  where practical.
- Maximum object summaries per response: default 500.
- Maximum dependency nodes per graph: default 500.
- Maximum dependency edges per graph: default 2,000.
- Maximum label length: default 256 characters.
- Maximum type/property/category string length: default 128 characters.
- Maximum property categories per object: default 32.
- Maximum queue depth: configured dispatcher limit, default smaller than or
  equal to max concurrent bridge handlers.

Safety rules:

- Deterministic serialization and ordering.
- Sanitized labels, names, category names, and error messages.
- No arbitrary attribute traversal.
- Allowlisted FreeCAD API reads only.
- Explicit cycle detection for dependency graphs.
- Truncation metadata for pathological or large documents.
- No document paths or save paths. Redact labels that are absolute local paths.
- No raw geometry, BREP, mesh data, screenshots, or file exports.
- No mutation-capable FreeCAD calls, including intentional recompute.

## 10. Implementation Steps

1. Issue 006A: add `MainThreadDispatcher` behind the FreeCAD add-on lifecycle,
   without adding document RPC methods. Prove Qt queued dispatch in real FreeCAD.
2. Add protocol schemas for document summary, object summary, dependency graph,
   identity IDs, limits, and errors.
3. Add an in-memory session identity registry and immutable snapshot record
   types.
4. Add a fake FreeCAD read-only adapter for deterministic unit tests.
5. Add a real FreeCAD read-only adapter using only allowlisted reads.
6. Add bridge method routing for read-only document methods through the
   dispatcher.
7. Add adapter/client methods in `opencad_freecad_adapter`.
8. Add MCP tools with strict inputs and structured outputs.
9. Add non-mutation proof helpers and evidence capture for real FreeCAD tests.
10. Update setup docs and ADR if the dispatcher architecture is accepted.
11. Rebuild staged add-on and rerun staged loader tests.
12. Run real FreeCAD non-mutation smoke tests before declaring the milestone
    complete.

## 11. Test Strategy

Unit tests:

- Strict schemas reject unknown fields.
- Document/object/snapshot ID formats validate and reject raw FreeCAD names as
  external IDs.
- Dependency graph truncation and deterministic ordering.
- Response payload size enforcement.
- Error mapping and retryability.
- Sanitization of labels, property names, and exception messages.

Fake-FreeCAD tests:

- No active document.
- Empty document.
- One-object document.
- Body -> Sketch -> Pad hierarchy.
- Multiple independent objects.
- Cyclic fake dependencies.
- Object disappearing during inspection.
- Dispatcher timeout.
- FreeCAD exception sanitation.
- Shutdown during a queued request.

Real FreeCAD tests:

1. No active document.
2. Empty document.
3. Document containing a PartDesign Body.
4. Body containing Sketch and Pad.
5. Multiple independent objects.
6. Renamed object labels.
7. Document close during or immediately after inspection.

Body -> Sketch -> Pad expected structure before implementation:

- Core objects present: Body, Sketch, Pad.
- Core TypeIds: `PartDesign::Body`, `Sketcher::SketchObject`,
  `PartDesign::Pad`.
- Hierarchy: Body has Sketch and Pad as children in the inspection hierarchy.
- Dependency direction is `dependent_to_dependency`; Pad has an outbound
  dependency edge to Sketch.
- Containment is not the same as dependency. Body -> Sketch and Body -> Pad are
  hierarchy relations; Pad -> Sketch is a dependency relation.
- If FreeCAD 1.1.1 auto-origin or datum objects appear in `Document.Objects`,
  the first real fixture test must record and freeze the exact inclusion/filter
  rule before implementation proceeds beyond 006A.

Non-mutation proof tests:

- Capture before/after document object count.
- Capture before/after modified/dirty status.
- Capture before/after object names and labels.
- Capture before/after active document identity.
- Capture before/after GUI selection state.
- Capture before/after recompute/touched state where observable.
- Capture transaction state where FreeCAD exposes an observable public signal or
  property; otherwise assert no transaction open/commit/abort calls are made by
  the adapter and record the limitation in evidence.

Reliability tests:

- 1,000 repeated read-only inspections against a fake dispatcher.
- Concurrent read requests with bounded queueing.
- Bounded shutdown while requests are queued.
- No leaked threads, sockets, queued calls, or identity records after shutdown.

## 12. Real FreeCAD Smoke-test Plan

Before any document methods are exposed, 006A smoke test:

1. Build and install staged add-on.
2. Start FreeCAD 1.1.1 from a token-set shell.
3. Start Bridge from OpenCAD workbench.
4. Submit a diagnostic dispatcher request from the bridge socket-handler thread.
5. Confirm the diagnostic runs on the FreeCAD GUI/main thread through Qt queued
   dispatch.
6. Confirm timeout, shutdown, and duplicate Start/Stop remain safe.

After document methods exist:

1. Run `get_connection_status` and confirm the original handshake still passes.
2. Run each read-only MCP tool against the seven real fixtures.
3. For every fixture, capture before/after non-mutation evidence.
4. Save redacted evidence under `tests/evidence/read-only-inspection/`.
5. Scan evidence for tokens, authorization headers, local paths, tracebacks, and
   raw object `repr()` strings before commit.

## 13. Non-mutation Evidence Plan

Each real FreeCAD inspection evidence record should contain:

- FreeCAD/Python/OCCT versions.
- Bridge/protocol versions.
- Fixture name.
- Operation name.
- Before/after object count.
- Before/after document modified state.
- Before/after active document ID/name fingerprint, redacted where necessary.
- Before/after selected object count and selection labels if safe.
- Before/after object names and labels for fixture objects.
- Before/after recompute status where observable.
- Payload size, object count, edge count, and truncation metadata.
- A boolean `mutation_detected`.

Evidence must not contain session tokens, authorization headers, file paths,
full environment dumps, tracebacks, or raw FreeCAD object representations.

## 14. Risks and Alternatives

Risks:

- Qt queued dispatch may behave differently in real FreeCAD GUI than in fake
  tests. Mitigation: 006A real GUI proof before document APIs.
- Some FreeCAD reads may lazily touch state or expose unstable auto-origin
  objects. Mitigation: non-mutation evidence and fixture-specific expected
  structure.
- Large documents can exceed payload limits. Mitigation: strict limits,
  truncation metadata, and deterministic ordering.
- Identity mappings can become stale after document lifecycle changes.
  Mitigation: session-scoped opaque IDs and explicit stale errors.
- GUI shutdown can race with socket requests. Mitigation: bounded dispatcher
  shutdown and retryable structured errors.

Alternatives rejected for now:

- Calling FreeCAD APIs directly from socket-handler threads: unsafe and outside
  FreeCAD GUI-thread expectations.
- Returning raw FreeCAD object names as stable IDs: misleading and brittle.
- Returning arbitrary property values: too broad for the first read-only
  milestone.
- Polling-only dispatcher with `queue.Queue`: insufficient unless paired with a
  real Qt wakeup mechanism and real FreeCAD proof.
- Database-backed identity or graph memory: unnecessary for read-only session
  snapshots.

## 15. Explicit Non-goals

- No object creation.
- No object deletion.
- No property writes.
- No active document changes.
- No GUI selection changes.
- No opening or saving files.
- No intentional recompute.
- No arbitrary Python.
- No shell execution.
- No screenshots.
- No unrestricted property enumeration.
- No live FreeCAD objects in responses.
- No raw `repr()` values.
- No raw geometry, face, edge, BREP, mesh, or manufacturing data.
- No persistent graph memory or database.
- No generalized plugin framework.

## 16. Acceptance Criteria

- The dispatcher executes bridge-submitted inspection work on the FreeCAD
  GUI/main thread through Qt queued dispatch, proven in real FreeCAD.
- Handshake behavior from `bridge-handshake-v0.1.0` remains compatible.
- All read-only methods use strict schemas and reject unknown fields.
- MCP tools expose only bounded, read-only summaries.
- No FreeCAD document mutation is detected in real fixture tests.
- Identity IDs are session-scoped, opaque, and stale-safe.
- Dependency graph edge direction is documented and tested.
- Large/pathological documents produce bounded, deterministic, truncation-aware
  responses.
- Structured errors cover the taxonomy in this plan.
- Ruff, format check, Pyright, pytest, staged add-on build, staged loader tests,
  diagnostics, and real FreeCAD smoke tests pass.

## 17. Files Expected to Be Created or Modified

Planning and docs:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md`
- `docs/adr/ADR-0003-freecad-main-thread-dispatcher.md` if dispatcher design is
  accepted
- `docs/setup/freecad-read-only-inspection.md`
- `docs/milestones/read-only-inspection-v0.2.0.md`

Protocol:

- `packages/protocol/opencad_protocol/document.py`
- `packages/protocol/opencad_protocol/identity.py`
- `packages/protocol/opencad_protocol/limits.py`
- `packages/protocol/opencad_protocol/errors.py`

FreeCAD add-on:

- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py`
- `apps/freecad_addon/OpenCADBridge/readonly_adapter.py`
- `apps/freecad_addon/OpenCADBridge/identity.py`
- `apps/freecad_addon/OpenCADBridge/bridge_server.py`
- `apps/freecad_addon/OpenCADBridge/commands.py`
- `scripts/build_freecad_addon.py`

Adapter and MCP:

- `packages/freecad_adapter/opencad_freecad_adapter/document_client.py`
- `apps/mcp_server/opencad_mcp/tools/document.py`
- `apps/mcp_server/opencad_mcp/server.py`

Tests and evidence:

- `tests/test_dispatcher.py`
- `tests/test_document_protocol.py`
- `tests/test_readonly_adapter_fake.py`
- `tests/test_document_tools.py`
- `tests/test_readonly_nonmutation.py`
- `tests/evidence/read-only-inspection/`

Existing handshake tests may be extended only to prove compatibility; they
should not be rewritten to hide regressions.

## 18. Recommended Issue Breakdown

006A - Main-thread dispatcher

- Add dispatcher lifecycle only.
- Prove Qt queued dispatch in real FreeCAD.
- No document inspection methods exposed yet.

006B - Read-only identity and snapshot schemas

- Add strict protocol schemas, ID validation, limits, and fake identity tests.

006C - Active document inspection

- Add `get_active_document`, document summary, recompute status, no-active-doc
  behavior, and non-mutation proof for empty and active documents.

006D - Object summary listing

- Add bounded object summaries, hierarchy metadata, visibility status, and fake
  plus real fixtures.

006E - Dependency graph summary

- Add deterministic bounded graph, cycle protection, edge direction tests, and
  truncation metadata.

006F - MCP tool exposure

- Add user-facing MCP tools over the bridge client, keeping strict schemas and
  structured errors.

006G - Real FreeCAD non-mutation smoke suite

- Run and commit redacted evidence for the seven real FreeCAD fixtures and the
  Body -> Sketch -> Pad benchmark.

The next code milestone should be 006A only. Document APIs should not be exposed
until the dispatcher has passed real FreeCAD validation.
