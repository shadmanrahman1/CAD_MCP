# Issue 006C ExecPlan: Active FreeCAD Document Inspection

## 1. Purpose

Define and record the completed narrow read-only bridge milestone: one internal
RPC method,
`document.get_active`, that inspects the active FreeCAD document through the
validated GUI-thread dispatcher and returns either a strict frozen
`DocumentSummary` or a strict frozen inspection error such as
`NO_ACTIVE_DOCUMENT`.

This document began as the implementation plan and is now the completion record.
The reviewed implementation, staged add-on, and real FreeCAD evidence satisfy
the acceptance criteria. Commit and tag creation remain the final freeze step.

## 2. User And Product Value

006C is the first milestone where OpenCAD Forge can answer a CAD-state question
from the live FreeCAD process instead of reporting bridge health only. It gives
the user a safe "what document am I looking at?" capability without listing
objects, traversing dependencies, exposing properties, or mutating CAD state.

The product value is trust before action:

- The system stops guessing about active document state.
- Future object listing and dependency inspection can build on a real identity
  session and snapshot contract.
- The milestone creates evidence that read-only inspection can be deterministic,
  bounded, and non-mutating in real FreeCAD before public MCP document tools are
  exposed.

## 3. Current Verified Baseline

Repository baseline:

- Branch: `feat/006c-active-document-inspection`
- Commit: `16b845d`
- Tag: `read-only-schemas-v0.3.0`
- Working tree before this plan: clean
- 006B milestone: `docs/milestones/read-only-schemas-v0.3.0.md`
- 006B final focused review:
  `docs/reviews/006b-read-only-snapshot-schemas-focused-review-04.md`
- Latest user-provided verification: `ruff`, format check, `pyright`, and
  `pytest` passed; `git diff --check` passed with CRLF warnings only.

Frozen 006A capabilities:

- Authenticated loopback bridge on `127.0.0.1`.
- Start/Stop command lifecycle in the FreeCAD add-on.
- Qt-backed `MainThreadDispatcher`.
- Dispatcher lifecycle: `created -> running -> stopping -> stopped`.
- `STOPPED -> RUNNING` is rejected for the same dispatcher instance.
- Command-level Stop -> Start creates a fresh dispatcher and generation.
- `dispatcher.probe` validates `{}` before GUI dispatch.
- Late executing results are abandoned rather than returned as success.

Frozen 006B capabilities:

- `DocumentSessionId`, `InspectionSnapshotId`, and `IdentitySessionId` grammar:
  prefix plus exactly 22 base64url-safe ASCII characters.
- Prefixes are `doc_`, `snap_`, and `ids_`.
- `DocumentSummary` fields are frozen:
  `schema_version`, `document_id`, `snapshot_id`, `identity_session_id`,
  `internal_name`, `label`, `is_active`, `object_count`, `is_modified`,
  `recompute_status`.
- `InspectionErrorDetails` fields are frozen:
  `schema_version`, `code`, `retryable`, `message_code`.
- Frozen retryability includes `NO_ACTIVE_DOCUMENT=true` and
  `DOCUMENT_CLOSED=false`.

Advisory Work Pack notes:

- The external Work Pack supports sequencing, risk, and roadmap context.
- Some advisory 006B proposals are superseded by frozen repository contracts,
  including alternate `ocf_*` ID grammar, `dirty` recompute naming, and
  `NO_ACTIVE_DOCUMENT=false`.
- Implementation must follow the frozen repository contracts, not superseded
  advisory proposals.

## 4. Scope

006C scope is exactly one internal bridge capability:

```text
document.get_active
```

It includes:

- A strict empty request schema for `document.get_active`.
- A minimal runtime `IdentitySession`.
- A session-scoped `identity_session_id` minted for each bridge identity
  generation.
- Stable `document_id` assignment for the same currently live FreeCAD document
  within one identity session.
- Fresh `snapshot_id` assignment for each successful active-document snapshot.
- A FreeCAD read-only adapter that runs only on the GUI thread.
- Bridge routing through `MainThreadDispatcher`.
- Strict `DocumentSummary` response validation.
- Frozen inspection-error response handling.
- Unit, fake-FreeCAD, bridge integration, staged add-on, and real FreeCAD smoke
  plans.
- Non-mutation evidence for the real smoke.

## 5. Explicit Non-goals

006C must not add:

- Object listing.
- Runtime `ObjectSummary` generation.
- Object identity map.
- Dependency graph traversal.
- Detailed property inspection.
- Public MCP document tools.
- Document creation, close command, save, open, export, or recompute.
- GUI selection mutation.
- CAD mutation.
- Transactions or undo/redo control.
- Database, persistent identity storage, or graph memory.
- Arbitrary Python, shell, filesystem, macro, screenshot, CAD-IR, RAG, or
  ForgeBench runner behavior.

`apps/mcp_server/opencad_mcp/server.py` should not expose a document tool in
006C. Bridge integration tests can call the internal bridge method directly.

## 6. Existing Architecture

Current runtime architecture:

```text
Codex/MCP client
    -> STDIO
OpenCAD MCP server
    -> authenticated loopback RPC
FreeCAD add-on bridge
    -> cached handshake metadata or dispatcher submission
Qt queued signal
    -> FreeCAD GUI/main thread
```

Important existing files:

- `apps/freecad_addon/OpenCADBridge/bridge_server.py`
  owns loopback socket handling, request envelope validation, token comparison,
  forbidden-method rejection, `bridge.handshake`, and `dispatcher.probe`.
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py`
  owns the bounded GUI-thread dispatcher, lifecycle, queue, pending table,
  generation ID, and `dispatcher.probe` operation.
- `apps/freecad_addon/OpenCADBridge/commands.py`
  owns FreeCAD Start/Stop commands, runtime metadata collection, server
  creation, dispatcher creation, and teardown.
- `scripts/build_freecad_addon.py`
  creates the self-contained staged add-on and must include every new add-on
  Python module.
- `packages/protocol/opencad_protocol/inspection.py`,
  `identity.py`, and `inspection_errors.py`
  contain the frozen 006B read-only schemas.

The current bridge `ResponseEnvelope` has one transport-level `error` type:
`ErrorDetails`. 006C must not widen that generic bridge envelope. Frozen
inspection-domain outcomes must use the already-frozen top-level
`InspectionResultEnvelope`.

## 7. Proposed Architecture

Recommended 006C architecture:

```text
Bridge socket-handler thread
    -> strict document.get_active envelope and params validation
    -> MainThreadDispatcher.submit(operation="document.get_active")
    -> Qt queued slot on FreeCAD GUI/main thread
    -> active-document read-only adapter
    -> IdentitySession document/snapshot ID assignment
    -> immutable DocumentSummary or InspectionErrorDetails
    -> bridge response serialization
```

Architecture rules:

- Bridge handlers never call `FreeCAD.ActiveDocument`,
  `FreeCAD.activeDocument()`, or any other FreeCAD document API directly.
- The dispatcher operation is statically registered when the dispatcher is
  created. Remote callers cannot register operations.
- The adapter returns only strict protocol data or a strict inspection error.
- No live FreeCAD document object crosses the GUI-thread boundary, dispatcher
  boundary, or bridge serialization boundary.
- The bridge result uses one top-level envelope per response. Domain outcomes
  from `document.get_active` use `InspectionResultEnvelope`. Bridge,
  authentication, validation, dispatcher, timeout, malformed request, and
  shutdown failures keep using `ResponseEnvelope` with `ErrorDetails`.
- `InspectionResultEnvelope` must not be nested inside
  `ResponseEnvelope.result`.
- `ResponseEnvelope.error` must remain unchanged and must not become a union.
- Dispatcher errors must not be duplicated as inspection errors.

Client parsing rule:

1. `document.get_active` domain outcomes validate as
   `InspectionResultEnvelope`.
2. Bridge/auth/validation/dispatcher failures validate as `ResponseEnvelope`.

This keeps the generic transport envelope stable while using the frozen 006B
inspection envelope for document-domain success and document-domain errors.

## 8. `document.get_active` Request/Response Flow

Request wire shape:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "session_token": "<local session token>",
  "method": "document.get_active",
  "params": {}
}
```

Request validation:

- `RequestEnvelope` validates protocol version, request ID, token, method, and
  params object shape.
- `DocumentGetActiveRequest` validates that params is exactly `{}` and rejects
  unknown fields.
- Invalid `document.get_active` params, including `null`, arrays, strings,
  numbers, booleans, and objects containing any field, are rejected before
  operation lookup, dispatcher lookup, queue insertion, Qt signal emission,
  identity access, or adapter execution.
- Invalid params return `INVALID_DISPATCH_PARAMS` with `retryable=false` in a
  bridge-level `ResponseEnvelope`; they are not inspection failures.
- Non-object or malformed envelopes remain `INVALID_REQUEST`.
- Wrong token remains `AUTHENTICATION_FAILED`.
- Forbidden method markers remain `FORBIDDEN_METHOD`.

Successful `DocumentSummary` domain response, validated as
`InspectionResultEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "ok": true,
  "result": {
    "schema_version": "document-summary/0.1",
    "document_id": "doc_A123456789012345678901",
    "snapshot_id": "snap_B123456789012345678901",
    "identity_session_id": "ids_C123456789012345678901",
    "internal_name": "Unnamed",
    "label": "Bracket fixture",
    "is_active": true,
    "object_count": 1,
    "is_modified": false,
    "recompute_status": {
      "status": "unknown",
      "failed_object_ids": [],
      "pending_object_ids": [],
      "message_code": "RECOMPUTE_STATUS_UNAVAILABLE"
    }
  },
  "error": null
}
```

`NO_ACTIVE_DOCUMENT` domain response, validated as `InspectionResultEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "ok": false,
  "result": null,
  "error": {
    "schema_version": "inspection-error/0.1",
    "code": "NO_ACTIVE_DOCUMENT",
    "retryable": true,
    "message_code": "no_active_document"
  }
}
```

`DOCUMENT_CLOSED` domain response, validated as `InspectionResultEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "ok": false,
  "result": null,
  "error": {
    "schema_version": "inspection-error/0.1",
    "code": "DOCUMENT_CLOSED",
    "retryable": false,
    "message_code": "document_closed"
  }
}
```

`FREECAD_INSPECTION_FAILED` domain response, validated as
`InspectionResultEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "ok": false,
  "result": null,
  "error": {
    "schema_version": "inspection-error/0.1",
    "code": "FREECAD_INSPECTION_FAILED",
    "retryable": false,
    "message_code": "schema_validation_failed"
  }
}
```

`INVALID_DISPATCH_PARAMS` bridge response, validated as `ResponseEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "ok": false,
  "result": null,
  "error": {
    "code": "INVALID_DISPATCH_PARAMS",
    "retryable": false,
    "message": "Dispatcher request parameters are invalid."
  }
}
```

`DISPATCHER_TIMEOUT` bridge response, validated as `ResponseEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "ok": false,
  "result": null,
  "error": {
    "code": "DISPATCHER_TIMEOUT",
    "retryable": true,
    "message": "The FreeCAD GUI dispatcher request timed out before completion."
  }
}
```

Malformed bridge request response, validated as `ResponseEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "unknown",
  "ok": false,
  "result": null,
  "error": {
    "code": "INVALID_REQUEST",
    "retryable": false,
    "message": "Bridge request is not a valid protocol envelope."
  }
}
```

Authentication failure response, validated as `ResponseEnvelope`:

```json
{
  "protocol_version": "0.1",
  "request_id": "caller-correlation-id",
  "ok": false,
  "result": null,
  "error": {
    "code": "AUTHENTICATION_FAILED",
    "retryable": false,
    "message": "The bridge session token was rejected."
  }
}
```

Dispatcher/system response rule:

- Uses existing `ErrorDetails`, for example `DISPATCHER_TIMEOUT`,
  `DISPATCHER_UNAVAILABLE`, `FREECAD_SHUTTING_DOWN`, or
  `FREECAD_BRIDGE_MALFORMED_RESPONSE`.
- These errors are not duplicated as inspection errors.
- Bridge/auth/validation/dispatcher failures validate as `ResponseEnvelope`.

Internal dispatcher result:

- The GUI-thread operation may use a private internal outcome object or dict to
  distinguish `DocumentSummary` from `InspectionErrorDetails`.
- That private outcome must be validated as an `InspectionResultEnvelope`
  domain response before writing it.
- A schema-invalid internal outcome maps to `FREECAD_INSPECTION_FAILED` with
  `message_code="schema_validation_failed"` and discards partial data.

Planned exact-wire-shape regression tests:

- Domain success validates as `InspectionResultEnvelope` and canonicalizes
  `DocumentSummary`.
- `NO_ACTIVE_DOCUMENT`, `DOCUMENT_CLOSED`, and
  `FREECAD_INSPECTION_FAILED` validate as `InspectionResultEnvelope`.
- `INVALID_DISPATCH_PARAMS`, `DISPATCHER_TIMEOUT`, malformed bridge request,
  and authentication failure validate as `ResponseEnvelope`.
- `InspectionResultEnvelope` is never nested inside `ResponseEnvelope.result`.
- `ResponseEnvelope.error` remains `ErrorDetails` only.

## 9. Runtime Identity-session Design

Identity session ownership:

- `OpenCAD_StartBridge` creates a fresh `IdentitySession` after runtime metadata
  is collected and before the dispatcher/server are exposed.
- The identity session owns one `identity_session_id`, document mappings, a
  snapshot ID generator, and a lock.
- `OpenCAD_StopBridge` clears the identity session after rejecting new work and
  settling pending dispatcher requests.
- Command-level Stop -> Start creates a new bridge server, new dispatcher, new
  dispatcher generation, and new `identity_session_id`.

ID generation:

- Generate 128 bits of CSPRNG data for each ID token.
- Encode with base64url without padding to produce exactly 22 characters.
- Prefix with the frozen 006B prefixes: `ids_`, `doc_`, `snap_`.
- Validate generated values by constructing `IdentitySessionId`,
  `DocumentSessionId`, and `InspectionSnapshotId`.
- Never derive IDs from FreeCAD `Name`, `Label`, file path, object type,
  document content, index, timestamp, UUID string, or Python memory address.

Document identity mapping:

- The adapter computes an internal live-document key on the GUI thread.
- The implementation must not key live-document identity only by
  `id(document)`, `document.Name`, `document.Label`, file path, Python hash,
  raw `repr()`, or any externally visible memory-address-like value.
- Preferred strategy:
  1. use `weakref.ref(document)` when FreeCAD document proxies support weak
     references reliably;
  2. compare `weak_ref() is document` only on the FreeCAD GUI thread;
  3. purge dead weak references;
  4. purge entries no longer present in the live document set;
  5. optionally use a reviewed FreeCAD document observer for explicit close or
     removal cleanup.
- If weak references are unsupported, require a proven document-close observer
  or equivalent explicit cleanup. Do not silently fall back to `id(document)`
  alone.
- If safe identity continuity cannot be proven, fail closed with
  `FREECAD_INSPECTION_FAILED`.
- Internal weak-reference, observer, generation, or private marker material is
  never serialized, logged, returned, or exposed in evidence.
- The identity map is purged against the current live document set before
  assigning or reusing a document ID.

DocumentEntry shape:

- `document_id`: frozen opaque `DocumentSessionId`.
- private weak reference or proven lifecycle marker.
- dispatcher/bridge generation marker.
- no externally visible private identity data.

Identity lifecycle requirements:

- Same currently live document in one identity session -> same `document_id`.
- Label-only change -> same `document_id`.
- Every successful `document.get_active` -> fresh `snapshot_id`.
- Close -> old mapping purged or marked stale.
- Reopen same FCStd file -> new live document identity and new `document_id`.
- Python wrapper or private identity reuse must not revive an old document ID.
- Bridge restart -> new `identity_session_id` and new document IDs, even for a
  document that appears unchanged to the user.
- No identity state is written to a database, file, document property, or
  environment variable.

Concurrency:

- The dispatcher currently serializes GUI-thread operations, but the
  `IdentitySession` should still use an internal lock so future dispatcher
  changes cannot assign different IDs under concurrent bridge requests.
- The lock protects ID generation and map mutation.
- All methods accepting, comparing, dereferencing, purging, or resolving live
  FreeCAD document proxies run only inside the dispatched GUI-thread operation.
- Handler threads may hold/pass the identity session object but may not inspect
  the live-document mapping, dereference FreeCAD proxies, compare document
  identity, or call document identity methods.
- The lock is not held while performing FreeCAD API reads.

## 10. Atomic Snapshot Design

006C cannot create a real FreeCAD transaction for read-only capture. Its atomic
claim is bounded consistency, not isolation from all user activity.

Recommended capture algorithm:

There are exactly two bounded attempts. No sleep, polling loop, unbounded retry,
or recompute call is allowed. Do not resolve or mint `document_id`, and do not
mint `snapshot_id`, until one entire capture attempt passes all stability
checks.

For each attempt:

1. Confirm the current dispatcher/bridge generation is running.
2. Read `first_doc = FreeCAD.activeDocument()` on the GUI thread.
3. If `first_doc is None`:
   - attempt 1 with no prior live document: return `NO_ACTIVE_DOCUMENT`;
   - attempt 2 after observing a prior document: return `DOCUMENT_CLOSED` where
     appropriate.
4. Capture a temporary internal live-document marker without minting IDs.
5. Read into temporary local values:
   - `internal_name`;
   - `label`;
   - `object_count`;
   - `is_modified` or the honest fail-closed fallback;
   - fixed 006C recompute summary.
6. Prefer `len(doc.Objects)` or an equivalent scalar length read. Do not
   materialize `tuple(doc.Objects)` merely to count.
7. Re-read the active document.
8. Verify the same live document remains active.
9. Re-read the minimum consistency-sensitive scalar values.
10. Compare active document identity, internal name, label, object count,
    modified-state observation, and shutdown/generation state.
11. Validate all temporary strings and scalar bounds.

When stable:

12. Atomically resolve or mint one `document_id`.
13. Mint one fresh `snapshot_id`.
14. Construct frozen `DocumentSummary`.
15. Validate frozen `InspectionResultEnvelope`.
16. Return immutable domain result.

When attempt 1 is unstable:

- Discard all temporary values.
- Mint no IDs.
- Begin attempt 2 from a new first active-document read.

When attempt 2 is unstable:

- document disappeared: `DOCUMENT_CLOSED`;
- active document repeatedly switches: `FREECAD_INSPECTION_FAILED` with a
  stable message code;
- scalar values repeatedly change: `FREECAD_INSPECTION_FAILED`;
- getter repeatedly fails: `FREECAD_INSPECTION_FAILED`;
- shutdown begins: existing bridge/dispatcher shutdown error.

Operation semantics:

Return the active document observed at both the start and end of the successful
attempt. A discarded first attempt may observe document A and a successful
second attempt may return document B, but no ID may be minted for document A.

Specific cases:

- Active document is `None` at the first read:
  `NO_ACTIVE_DOCUMENT`.
- A document exists at the start but disappears during capture:
  retry once; if it remains unavailable, `DOCUMENT_CLOSED`.
- Active document changes to another document during capture:
  discard the attempt, mint no IDs, retry once from a new first active-document
  read, and capture only the document stable within that successful attempt.
- Object count, internal name, label, or modified state changes between reads:
  retry once; if still unstable, `FREECAD_INSPECTION_FAILED`.
- Shutdown starts before dispatch:
  existing `FREECAD_SHUTTING_DOWN`.
- Shutdown starts while executing:
  dispatcher may return `DISPATCHER_RESULT_ABANDONED` or
  `DISPATCHER_TIMEOUT`; the late result must be discarded.

ID minting timing:

- No document ID is resolved or minted during a discarded attempt.
- No snapshot ID is minted during a discarded attempt.
- The first ID side effect occurs only after a complete attempt passes all
  stability checks.

Success is "atomic enough" for 006C when:

- The same active live document is observed before and after capture.
- Required scalar fields match the before/after fingerprint.
- `DocumentSummary.model_validate(...)` succeeds.
- No raw live FreeCAD object, repr, path, traceback, or secret appears in the
  result.

## 11. `DocumentSummary` Field Mapping

All field reads occur on the FreeCAD GUI thread inside the adapter.

| Field | Source | Unavailable/error behavior | Sanitization and consistency |
| --- | --- | --- | --- |
| `schema_version` | Frozen constant `document-summary/0.1` from `DocumentSummary`. | If a different schema is produced, fail closed as `FREECAD_INSPECTION_FAILED` or malformed adapter result. | Validated by `DocumentSummary.model_validate`. |
| `document_id` | `IdentitySession.document_id_for_live_document(...)`. | If a safe runtime key cannot be established, fail closed as `FREECAD_INSPECTION_FAILED`. | Opaque `doc_` ID only; no FreeCAD names or memory addresses. |
| `snapshot_id` | `IdentitySession.new_snapshot_id()`. | If generation or validation fails, fail closed as `FREECAD_INSPECTION_FAILED`. | Opaque `snap_` ID only; new for every success. |
| `identity_session_id` | Current bridge-owned `IdentitySession.identity_session_id`. | Missing identity session is `FREECAD_INSPECTION_FAILED` and indicates lifecycle wiring failure. | Opaque `ids_` ID only; changes on bridge restart. |
| `internal_name` | FreeCAD document `Name` read from the active document. | If missing, non-string, blank, raises, or changes after retry, fail closed. | Validated by `DocumentSummary`; rejects paths, traceback text, token markers, control/bidi characters. |
| `label` | FreeCAD document `Label` read from the active document. | If missing, non-string, blank, raises, or changes after retry, fail closed. | Same bounded text sanitization as `internal_name`; label-only change before the request does not change `document_id`. |
| `is_active` | Result of before/after active-document identity check. | If active document cannot be rechecked, return `DOCUMENT_CLOSED` or `FREECAD_INSPECTION_FAILED` depending on whether it disappeared or the API failed. | Always `true` on success for `document.get_active`. |
| `object_count` | Prefer `len(doc.Objects)` or equivalent scalar collection length on the active document. | If the scalar count is unavailable, raises, requires unbounded iteration, or exceeds `MAX_DOCUMENT_OBJECT_COUNT`, fail closed. | Do not iterate or materialize objects merely to count. Before/after count must match or retry once. |
| `is_modified` | Use only a reviewed read-only FreeCAD document-level source, for example `bool(doc.isModified())` if callable and stable in FreeCAD 1.1.1. | Because the frozen schema requires a boolean, the honest fallback when no reviewed source exists is to fail closed; do not guess `false`. | Before/after value must match or retry once. |
| `recompute_status` | Fixed 006C summary: `status="unknown"`, `failed_object_ids=()`, `pending_object_ids=()`, `message_code="RECOMPUTE_STATUS_UNAVAILABLE"`. | Do not infer `clean`, `pending`, or `failed`; do not call recompute; do not traverse objects for recompute state. | Any future precise recompute mapping belongs to a later reviewed milestone. |

The adapter must not expose:

- Full file path or document filesystem location.
- Local username.
- Raw FreeCAD object, raw `repr()`, traceback, arbitrary exception text, or
  arbitrary property dictionaries.
- Environment variables, bridge token, authorization header, or bearer token.

## 12. Error Mapping

| Error | Trigger | Retryability | Visible shape | GUI dispatch | Partial result |
| --- | --- | --- | --- | --- | --- |
| `NO_ACTIVE_DOCUMENT` | GUI-thread adapter sees no active document at the start of a stable attempt. | Frozen 006B: `true`. | `InspectionErrorDetails` with `message_code="no_active_document"`. | Yes. | None. |
| `DOCUMENT_CLOSED` | A document existed at attempt start but closed or became stale before stable capture after bounded retry. | Frozen 006B: `false`. | `InspectionErrorDetails` with `message_code="document_closed"`. | Yes. | Discarded. |
| `DOCUMENT_NOT_FOUND` | Not expected for `document.get_active` because no document ID is supplied. Reserve for future ID-based methods. | Frozen 006B: `false`. | Not emitted by 006C unless review adds an internal lookup case. | N/A. | N/A. |
| `FREECAD_INSPECTION_FAILED` | Required FreeCAD field read raises, scalar data is unstable after retry, schema validation fails, sanitizer rejects result text, or identity allocation cannot be proven safe. | Frozen 006B: `false`. | `InspectionErrorDetails` with stable lower-snake-case `message_code`. | Usually yes. | Discarded. |
| `DISPATCHER_UNAVAILABLE` | Bridge has no dispatcher or dispatcher is not running. | Existing bridge error: `true`. | `ErrorDetails`. | No. | None. |
| `DISPATCHER_TIMEOUT` | Request expires before completion. If already executing, late success is abandoned. | Existing bridge error: `true`. | `ErrorDetails`. | Maybe. | Discard late result. |
| `FREECAD_SHUTTING_DOWN` | Dispatcher is stopping or stopped when work is submitted. | Existing bridge error: `true`. | `ErrorDetails`. | No new dispatch. | None. |
| Malformed request | Invalid JSON, wrong envelope shape, unsupported protocol, non-object params where envelope validation fails. | Usually `false`, except timeout/unavailable cases. | Existing `ErrorDetails` such as `INVALID_REQUEST` or `INVALID_PROTOCOL_VERSION`. | No. | None. |
| Invalid `document.get_active` params | Params are not exactly `{}`: null, array, string, number, boolean, or object with any fields. | `false`. | Bridge-level `ResponseEnvelope` with `INVALID_DISPATCH_PARAMS`. | No. | None; queue, runtime, adapter, and identity untouched. |
| Malformed adapter result | GUI operation returns a dict that is neither valid `DocumentSummary` nor valid `InspectionErrorDetails`, or returns domain data that violates the frozen schema. | Frozen 006B: `false`. | `FREECAD_INSPECTION_FAILED` with `message_code="schema_validation_failed"`. | Yes. | Discarded. |
| Schema-validation failure | `DocumentSummary`, `InspectionErrorDetails`, or `InspectionResultEnvelope` validation rejects the domain data. | Frozen 006B: `false`. | `FREECAD_INSPECTION_FAILED` with `message_code="schema_validation_failed"`. | Yes. | Discarded. |

Raw FreeCAD, PySide, Pydantic, or Python exception strings must not cross the
bridge. The adapter may log protected local diagnostics later, but 006C public
evidence and bridge responses must use stable codes only.

Do not map malformed adapter or domain schema output to
`FREECAD_BRIDGE_MALFORMED_RESPONSE` unless the actual bridge transport bytes or
generic bridge envelope are malformed. No partial snapshot may escape.

## 13. Threading And Lock-order Analysis

Threads and locks:

- Socket-handler threads are created by `_ThreadingBridgeServer`.
- The GUI-thread dispatcher queue is protected by `MainThreadDispatcher._lock`.
- Per-request completion state is protected by `_DispatchCompletion._lock`.
- The identity map is protected by `IdentitySession._lock`.
- The socket server active request set is protected by `_active_lock`.

Required lock order:

1. Socket server request accounting may take `_active_lock` only to add/remove
   sockets. It must not be held while waiting on dispatcher completion.
2. `MainThreadDispatcher.submit` may take dispatcher `_lock` to enqueue work,
   then must release it before `runtime.emit()` and before waiting.
3. The GUI-thread operation runs after dispatcher `_lock` has been released.
4. The adapter performs FreeCAD reads without holding `IdentitySession._lock`.
5. The adapter takes `IdentitySession._lock` only to purge, lookup, or mint IDs
   from already-computed key material.
6. Identity code must not call back into the dispatcher, socket server, bridge
   client, or Qt event loop while holding its lock.
7. Identity methods that accept, compare, dereference, purge, or resolve live
   FreeCAD proxies are GUI-thread-only. Handler threads may not call them or
   read their mappings.
8. Old-generation completions cannot update a new `IdentitySession`; generation
   markers are checked before writing domain outcomes.

This avoids cycles between socket locks, dispatcher locks, identity locks, and
the GUI thread.

Forbidden threading patterns:

- Handler-thread FreeCAD API calls.
- Nested Qt event loops.
- Busy polling for GUI completion.
- Arbitrary callables supplied by bridge clients.
- Remote operation registration.
- Raw JSON forwarding into the adapter.

Concurrent inspections:

- Multiple socket-handler threads may submit `document.get_active`.
- The dispatcher serializes GUI execution through the Qt slot.
- `IdentitySession._lock` ensures the same live document cannot receive two
  different `document_id` values if dispatcher internals change later.
- Snapshot IDs must be unique even under concurrent submissions.
- Concurrent first inspections for the same live document resolve to one
  `document_id` within the session.

## 14. Lifecycle And Shutdown

Start lifecycle:

- `OpenCAD_StartBridge` validates token, host, and port.
- Runtime metadata is collected on the FreeCAD side.
- A new `IdentitySession` is created.
- A dispatcher is created with a static operations map containing
  `dispatcher.probe` and `document.get_active`.
- The bridge server is created with the dispatcher and identity-aware operation
  wiring.
- The server starts accepting loopback requests only after the dispatcher and
  identity session are ready.

Stop lifecycle:

- New requests are rejected by server/dispatcher shutdown.
- Active sockets are closed by the bridge server.
- Queued dispatcher work is cancelled before execution.
- Executing dispatcher work is allowed to finish or be abandoned by timeout.
- Late old-generation results cannot satisfy new-generation requests.
- The identity session is cleared after pending work is settled.

Restart lifecycle:

- Stop -> Start creates a new server instance, dispatcher instance, dispatcher
  generation ID, and identity session ID.
- A same-looking still-open document gets a new `document_id` after restart.
- Old identity mappings are not reused after restart.

Module reload and FreeCAD shutdown:

- Module-level/builtins state must be cleared through the existing Stop path.
- A module reload must not preserve a previous identity session if the bridge is
  not actively running.
- During FreeCAD shutdown, new submissions receive `FREECAD_SHUTTING_DOWN` or
  a structured bridge unavailable error, never raw tracebacks.

## 15. Security And Sanitization

006C security posture remains local-only and read-only:

- Bind only to `127.0.0.1`.
- Require the per-session token.
- Compare tokens with constant-time comparison.
- Do not log, return, or write the token to evidence.
- Do not expose arbitrary Python, filesystem, shell, macro, screenshot, or CAD
  mutation methods.
- Reject forbidden method markers before dispatch.
- Reject unknown fields in request and response models.

Sanitization:

- `DocumentSummary` validators reject local paths, memory addresses, reprs,
  tracebacks, token/auth markers, control characters, and bidi controls.
- `InspectionErrorDetails` exposes only `schema_version`, `code`, `retryable`,
  and `message_code`.
- Error `message_code` values are stable lower-snake-case codes.
- `RecomputeSummary.message_code` values are stable uppercase codes.
- If sanitizer/schema validation rejects a label or name, return
  `FREECAD_INSPECTION_FAILED` and discard the unsafe value.

Evidence scan terms:

- `OPENCAD_BRIDGE_TOKEN`
- `token`
- `authorization`
- `bearer`
- local sensitive paths
- `traceback`
- memory-address-like strings
- 64-character secret-like values

## 16. Non-mutation Proof

Real FreeCAD smoke must capture before/after evidence proving
`document.get_active` does not change:

- Active document identity.
- Document internal name.
- Document label.
- Object count.
- Modified/dirty state.
- GUI selection.
- Observable recompute state.
- Active workbench, where practical.
- Undo/transaction state, where safely observable.

Evidence rules:

- Capture before evidence through a local test controller or Python console
  helper, not by adding a public MCP tool.
- Before real smoke, document the exact read-only FreeCAD API used for each
  observation.
- Run the `document.get_active` bridge method.
- Capture after evidence through the same helper.
- Compare exact scalar values and safe fingerprints.
- If a FreeCAD state is not safely observable, record `not_observable` and the
  reason in `manual-test-report.md`.
- Any changed observable value fails the smoke unless the change is explicitly
  caused by the user fixture setup before the inspected request.
- Do not use mutating commands merely to measure non-mutation.

The proof must not rely only on "the adapter uses getters." It must compare
observable state.

Required observation API map in `manual-test-report.md`:

| Observation | Planned evidence rule |
| --- | --- |
| active document | Record the exact read-only API used and a safe non-path fingerprint. |
| internal name | Read the document internal name without writing document state. |
| label | Read the document label without normalizing or writing it. |
| object count | Use scalar count only; do not enumerate object details for evidence. |
| modified state | Use the same reviewed document-level source as the adapter, or record `not_observable`. |
| GUI selection | Use a read-only GUI selection query, or record `not_observable`. |
| active workbench | Use a read-only GUI workbench query where practical, or record `not_observable`. |
| undo/transaction state | Use only a safe public read if one is known; otherwise record `not_observable`. |
| recompute state | Record fixed 006C `unknown` or a safe read-only observable if reviewed; do not call recompute. |

The manual report must include before values, after values, the diff result,
unsupported observations, and why each observation method is read-only.

## 17. Unit-test Plan

Unit tests should cover:

- `IdentitySession` creates a valid `ids_` value.
- Generated `doc_`, `snap_`, and `ids_` values match frozen 006B grammar.
- No generated ID contains whitespace, UUID braces, raw FreeCAD names, paths, or
  memory-address-like text.
- Same live-document key maps to the same `DocumentSessionId`.
- Different live-document keys map to different `DocumentSessionId` values.
- Label changes do not affect document ID.
- Close/purge removes stale keys.
- Snapshot IDs are fresh for every successful call.
- Bridge-generation reset creates a new identity session and new document IDs.
- `DocumentGetActiveRequest` accepts only `{}`.
- `DocumentGetActiveRequest` rejects null, arrays, strings, numbers, booleans,
  and objects with any fields as `INVALID_DISPATCH_PARAMS` before dispatch.
- `DocumentSummary` success responses validate and serialize in frozen key
  order.
- Domain success and domain errors validate as top-level
  `InspectionResultEnvelope`.
- Generic bridge `ResponseEnvelope.error` remains `ErrorDetails` only and is not
  widened.
- `InspectionResultEnvelope` is never nested inside `ResponseEnvelope.result`.
- `InspectionErrorDetails` retryability cannot be overridden.
- Sanitization rejects unsafe names/labels/error codes.
- Malformed internal adapter outcomes are rejected and cannot be serialized as
  success.
- Malformed adapter/domain schema output maps to `FREECAD_INSPECTION_FAILED`
  with `message_code="schema_validation_failed"`.
- Fixed 006C recompute summary is `unknown` and tests fail on any recompute
  call.
- Existing `bridge.handshake` and `dispatcher.probe` schema tests still pass.

## 18. Fake-FreeCAD Test Plan

Fake-FreeCAD tests should run without real FreeCAD and cover:

- No active document -> `NO_ACTIVE_DOCUMENT`.
- Empty document -> valid `DocumentSummary` with `object_count=0`.
- One simple object -> valid `object_count=1`.
- Renamed label -> same `document_id`, new `snapshot_id`.
- Modified state unavailable -> `FREECAD_INSPECTION_FAILED`.
- Recompute state unavailable -> success with `recompute_status.status=unknown`.
- Field read raises for internal name, label, objects, or modified state ->
  sanitized `FREECAD_INSPECTION_FAILED`.
- Document closes during inspection -> `DOCUMENT_CLOSED` after bounded retry.
- Active document changes during inspection -> one bounded retry and stable
  result, or `FREECAD_INSPECTION_FAILED` if still unstable.
- Object count changes during inspection -> one bounded retry and stable result,
  or `FREECAD_INSPECTION_FAILED`.
- Discarded first attempts mint no `ids_`, `doc_`, or `snap_` IDs for the
  discarded document.
- One retry may succeed; two unstable attempts fail closed.
- A fake object collection that supports scalar `len(...)` but raises on
  iteration still succeeds, proving object count does not materialize objects.
- 100 repeated inspections -> same document ID, 100 unique snapshot IDs.
- Bounded concurrent inspections -> same document ID, no cross-delivery, unique
  snapshot IDs.
- Concurrent first inspections for one live document resolve one `document_id`.
- Stop/restart -> new identity session and document ID.
- Shutdown during queued request -> existing dispatcher shutdown error.
- Weakref support, dead-reference purge, and observer cleanup where applicable.
- Deliberate private identity reuse after close/reopen -> new document ID or
  fail closed, never old ID reuse.
- GUI-thread-only document comparison and identity-map purge.
- Fail-closed behavior when safe identity continuity cannot be proven.
- Identity-map cleanup -> closed document mappings do not survive.
- Stale document reference -> stale mapping is purged or rejected.
- Reopen same document path/name -> new live document ID.
- Module reload does not preserve a stale identity session when the bridge is
  not running.

Fake modules must model only the FreeCAD API surface 006C uses. They must not
become a broad fake CAD implementation.

## 19. Bridge-integration Test Plan

Bridge integration tests should cover:

- Authenticated `document.get_active` success through a fake dispatcher
  operation.
- Authenticated `document.get_active` no-active-document inspection error.
- Invalid params rejected before dispatcher queue insertion and before GUI
  dispatch, returning `INVALID_DISPATCH_PARAMS`.
- Invalid params do not increase dispatcher queue or pending counts, do not emit
  a Qt signal, do not invoke the adapter, do not touch `IdentitySession`, do not
  mint `ids_`, `doc_`, or `snap_` IDs, and are not reported as
  `FREECAD_INSPECTION_FAILED`.
- Method allowlist accepts only `bridge.handshake`, `dispatcher.probe`, and
  `document.get_active`.
- Forbidden method markers still return `FORBIDDEN_METHOD`.
- Unknown methods still return `METHOD_NOT_FOUND`.
- Request ID correlation is preserved.
- Dispatcher timeout returns `DISPATCHER_TIMEOUT` and cannot be converted into a
  late success.
- Schema-invalid adapter output cannot escape as success.
- Schema-invalid adapter output maps to inspection
  `FREECAD_INSPECTION_FAILED`, not `FREECAD_BRIDGE_MALFORMED_RESPONSE`, unless
  actual bridge transport bytes/envelope are malformed.
- Structured errors only; no raw exception strings.
- No token leakage in responses.
- No public MCP document tool is registered.
- Existing `get_connection_status` behavior remains compatible.

## 20. Real FreeCAD Smoke Plan

Real smoke is not part of this planning task. It belongs after implementation,
focused review, and staged add-on rebuild.

Supported environment target:

- FreeCAD 1.1.1
- Windows 11 x86_64
- FreeCAD Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3 / Qt 6.8.3 when present, matching 006A evidence

Fixtures:

1. No active document.
2. Empty manually created document.
3. Document with one simple primitive.
4. Document label rename.
5. Repeated 100 inspections.
6. Bounded concurrent burst.
7. Close immediately before inspection.
8. Close during or near inspection where practically testable.
9. Stop/Start bridge identity reset.
10. Final listener/process cleanup.

Expected identity behavior:

- Same document ID during one bridge identity session.
- New snapshot ID for every successful request.
- Same document ID after label rename.
- New identity session ID after bridge restart.
- New document ID after bridge restart.
- No old-generation result delivery after restart.

Smoke sequence:

1. Rebuild staged add-on.
2. Replace installed staged add-on only after review approval.
3. Start FreeCAD from token-set shell.
4. Start Bridge from the OpenCAD workbench.
5. Run `bridge.handshake` and `dispatcher.probe`.
6. Run `document.get_active` fixtures.
7. Capture non-mutation before/after evidence using the documented observation
   API map.
8. Stop Bridge and verify no listener leak.
9. Run the reproducible evidence scan and record the exact command/result in
   `manual-test-report.md`.

## 21. Evidence Plan

Evidence directory:

```text
tests/evidence/active-document-inspection/
```

Required files:

- `environment.json`
- `no-active-document.json`
- `empty-document.json`
- `simple-document.json`
- `renamed-label.json`
- `repeated-100-summary.json`
- `concurrent-burst-summary.json`
- `close-document-summary.json`
- `restart-identity-summary.json`
- `non-mutation-before.json`
- `non-mutation-after.json`
- `manual-test-report.md`

Each result evidence file should record:

- Operation name: `document.get_active`.
- Request IDs or redacted correlation summary.
- Bridge/protocol versions.
- FreeCAD/Python/OCCT/PySide/Qt versions.
- Fixture name.
- Success or frozen error code.
- Document ID, snapshot ID, and identity session ID when successful.
- Object count and modified state when successful.
- Recompute status.
- Non-mutation comparison where applicable.

Evidence must not record:

- Session token.
- Authorization or bearer text.
- Full file paths.
- Local usernames.
- Tracebacks.
- Raw FreeCAD object reprs.
- Memory addresses.
- Secret-like 64-character strings.

Required reproducible evidence scan:

- Run a case-insensitive scan over
  `tests/evidence/active-document-inspection/`.
- Search for `OPENCAD_BRIDGE_TOKEN`, `token`, `authorization`, `bearer`,
  `traceback`, `C:\Users\`, `/home/`, memory-address patterns such as
  `0x[0-9A-Fa-f]+`, 64-hex secret-like strings, and long base64/base64url
  secret-like strings.
- Record the exact scan command and result in `manual-test-report.md`.

## 22. Packaging And Loader Constraints

The staged add-on must remain self-contained without repository `PYTHONPATH`.

Packaging requirements:

- Add every new add-on module to `scripts/build_freecad_addon.py` `ADDON_FILES`.
- Continue copying `opencad_protocol` into
  `dist/freecad-addon/OpenCADBridge/opencad_protocol`.
- Do not copy `opencad_freecad_adapter` into the FreeCAD add-on.
- Staged imports must work both as `OpenCADBridge.<module>` and in FreeCAD
  entry-file loader mode when modules are importable from the add-on root.
- Do not rely on `__file__` or a correct `__package__` inside `InitGui.py`.
- Do not require installed editable repo packages inside FreeCAD.
- Loader tests must execute staged code with repository package paths absent.
- Fresh-process staged import tests must cover `opencad_protocol.document`,
  `OpenCADBridge.identity_session`, and `OpenCADBridge.readonly_adapter`.
- Fresh-process tests must clear relevant `sys.modules` entries, exclude
  repository paths, load staged output only, and exercise package mode plus real
  FreeCAD entry-file import assumptions.

The installed FreeCAD add-on must not be replaced during planning. Replacement
only happens after implementation, review, verification, and explicit smoke
test instructions.

## 23. Risks And Alternatives

Key risks:

- Error carriage mismatch: domain outcomes must use top-level
  `InspectionResultEnvelope` while bridge/auth/validation/dispatcher failures
  keep using `ResponseEnvelope`. Implementations must not widen generic
  `ResponseEnvelope.error`.
- Identity safety: Python object identity can be reused after close/reopen if
  stale mappings are not purged correctly.
- Weakref availability: FreeCAD document proxies may not support weak
  references.
- Recompute observability: 006C may only be able to report `unknown` honestly.
- Modified-state availability: schema requires a boolean, so unavailable state
  cannot be guessed.
- Mid-capture user activity: active document, label, object count, or modified
  state can change during capture.
- Evidence leakage: labels or errors can contain paths, token-like strings, or
  tracebacks.
- Loader drift: staged add-on import behavior can differ from repo imports.

Rejected alternatives:

- Direct FreeCAD API reads from socket-handler threads.
- Returning a nested `InspectionResultEnvelope` inside
  `ResponseEnvelope.ok=true` for domain errors.
- Widening generic `ResponseEnvelope.error` to include inspection errors.
- Introducing a new generalized operation envelope for 006C.
- Persisting identities to a database or file.
- Deriving document IDs from FreeCAD `Name`, `Label`, file paths, or content.
- Adding public MCP tools in 006C.
- Implementing object IDs or object listing early.
- Calling recompute to learn recompute status.

Fallback alternatives:

- If safe live-document identity cannot be proven in real FreeCAD, return
  `FREECAD_INSPECTION_FAILED` rather than exposing unstable IDs.
- If weak references are unsupported and no close observer/equivalent explicit
  cleanup is proven, return `FREECAD_INSPECTION_FAILED` rather than using
  `id(document)` alone.
- Recompute status is fixed to `unknown` for 006C; exact recompute attribution
  is deferred.

## 24. Files Expected To Change

Protocol request contract:

- `packages/protocol/opencad_protocol/document.py` - new
  `DOCUMENT_GET_ACTIVE_METHOD` and strict `DocumentGetActiveRequest`.
- `packages/protocol/opencad_protocol/__init__.py` - export new method/request.
- `packages/protocol/opencad_protocol/envelope.py` - not expected to change for
  006C; generic `ResponseEnvelope.error` must remain `ErrorDetails`.

Runtime identity session:

- `apps/freecad_addon/OpenCADBridge/identity_session.py` - new minimal runtime
  identity session and ID generation.

FreeCAD read-only adapter:

- `apps/freecad_addon/OpenCADBridge/readonly_adapter.py` - new active-document
  summary adapter only; no object listing.

Bridge method registration:

- `apps/freecad_addon/OpenCADBridge/bridge_server.py` - route
  `document.get_active`, pre-dispatch validation, response conversion.
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py` - static operation
  injection if current constructor/factory is insufficient.

Lifecycle wiring:

- `apps/freecad_addon/OpenCADBridge/commands.py` - create, store, pass, and
  clear identity session with Start/Stop.

Staged add-on packaging:

- `scripts/build_freecad_addon.py` - include new add-on modules.
- `tests/test_addon_packaging.py` - staged import/loader coverage for new
  modules.

Unit tests:

- `tests/test_active_document_identity.py`
- `tests/test_document_get_active_protocol.py`

Fake-FreeCAD tests:

- `tests/test_active_document_adapter_fake.py`

Bridge integration tests:

- `tests/test_document_get_active_bridge.py`

Scope guards:

- `tests/test_scope_guards.py` - extend to prove no public MCP document tool,
  no arbitrary Python, no save/open/export/recompute methods.

ExecPlan/documentation:

- `docs/execplans/issue-006c-active-document-inspection.md`

Evidence directory after implementation:

- `tests/evidence/active-document-inspection/`

Files not expected to change in 006C:

- `apps/mcp_server/opencad_mcp/server.py`
- `apps/mcp_server/opencad_mcp/tools/document.py`
- `packages/freecad_adapter/opencad_freecad_adapter/document_client.py`

Those belong to later public MCP tool exposure unless implementation review
explicitly approves a private client helper for smoke tooling.

## 25. Implementation Issue Breakdown

006C-A - Minimal identity session:

- Add ID generation with frozen grammar.
- Add identity session lifecycle object created fresh per Bridge Start and
  destroyed on Stop.
- Add weakref/observer-backed document mapping, dead-reference purge,
  close/reopen behavior, restart reset, and fail-closed behavior when safe
  identity cannot be proven.
- Ensure live-document comparison and purge methods are GUI-thread-only.
- Unit-test all identity invariants.

006C-B - Active-document adapter:

- Add fake-FreeCAD-compatible adapter.
- Read active document only on GUI thread.
- Run exactly two bounded capture attempts, with no sleep, polling loop,
  unbounded retry, or recompute call.
- Mint no document or snapshot IDs until a complete attempt is stable.
- Populate strict `DocumentSummary`.
- Return strict inspection errors for no active document and classified
  failures.
- Use scalar object count without materializing objects.
- Use fixed 006C recompute status `unknown`.
- Add fake-FreeCAD non-mutation and instability tests.

006C-C - Internal bridge method:

- Add `DocumentGetActiveRequest`.
- Register `document.get_active` in the bridge allowlist.
- Validate params before operation lookup, dispatcher queue insertion, Qt signal
  emission, adapter execution, or identity access.
- Return invalid params as `INVALID_DISPATCH_PARAMS` in `ResponseEnvelope`.
- Submit through dispatcher and serialize domain outcomes as top-level
  `InspectionResultEnvelope`.
- Keep bridge/auth/validation/dispatcher failures as `ResponseEnvelope`.
- Add bridge integration tests.

006C-D - Lifecycle and packaging:

- Wire identity session into Start/Stop.
- Ensure Stop -> Start creates fresh identity/dispatcher/server generation.
- Add staged add-on files and fresh-process loader tests for the new protocol
  and add-on modules.

006C-E - Automated verification:

- Run `uv run ruff check .`.
- Run `uv run ruff format --check .`.
- Run `uv run pyright`.
- Run `uv run pytest`.
- Run `.\scripts\build-freecad-addon.ps1`.
- Run focused staged loader-mode tests.

006C-F - Real FreeCAD smoke and freeze:

- Replace installed staged add-on only after implementation review.
- Run real GUI smoke fixtures.
- Capture and scan evidence.
- Write milestone closeout.
- Commit, tag, and clean branch only after review and smoke pass.

## 26. Acceptance Criteria

006C is acceptable when:

- `document.get_active` is the only new internal document bridge method.
- Request params must be exactly `{}`.
- Invalid params return `INVALID_DISPATCH_PARAMS` and cannot reach operation
  lookup, dispatcher queue, Qt signal, adapter, or identity state.
- Every FreeCAD API read occurs on the GUI thread.
- Generic `ResponseEnvelope.error` remains `ErrorDetails`; it is not widened.
- Domain success and domain errors use top-level `InspectionResultEnvelope`.
- A successful domain response contains a strict frozen `DocumentSummary`.
- `NO_ACTIVE_DOCUMENT`, `DOCUMENT_CLOSED`, and
  `FREECAD_INSPECTION_FAILED` use frozen `InspectionErrorDetails` inside
  `InspectionResultEnvelope`.
- Existing dispatcher and bridge errors are reused for dispatcher/system
  failures.
- No live FreeCAD object crosses adapter/dispatcher/bridge boundaries.
- Identity never falls back to `id(document)` alone.
- Live FreeCAD document identity operations are GUI-thread-only.
- Same live document gets same `document_id` within one identity session.
- Every success gets a fresh `snapshot_id`.
- Discarded or failed attempts mint no IDs.
- Recompute status remains fixed to `unknown` in 006C.
- Stop -> Start creates a new identity session and new document IDs.
- Late old-generation results cannot satisfy new-generation requests.
- Real smoke proves no mutation of active document, selection, object count,
  modified state, or observable recompute state.
- Real smoke includes a safe observation API map and reproducible evidence scan.
- No public MCP document tool is added.
- Automated verification and staged add-on build pass.
- Independent review recommends readiness for real GUI smoke before smoke runs.

## 27. Definition Of Done

006C is done only after:

- Implementation matches this plan or a reviewed amended plan.
- Focused code review finds no blockers.
- All automated checks pass.
- Staged add-on builds cleanly and loader tests pass without repo paths.
- Real FreeCAD smoke passes in the supported environment.
- Evidence is stored under `tests/evidence/active-document-inspection/`.
- A recorded reproducible evidence scan finds no token, auth, bearer,
  traceback, path, repr, memory-address, 64-hex, or long base64/base64url
  secret-like leakage.
- Manual evidence includes the observation API map, before values, after
  values, diff result, unsupported observations, and why each observation method
  is read-only.
- A milestone document records behavior, limits, evidence, and known
  limitations.
- The milestone is committed and tagged only after the above gates.

Completion result:

- Implementation and focused review: `COMPLETE`
- Final focused recommendation:
  `docs/reviews/006c-active-document-inspection-code-focused-review-07.md` -
  `READY FOR REAL GUI SMOKE`
- Automated verification: `COMPLETE`
- Staged build and loader verification: `COMPLETE`
- Real FreeCAD 1.1.1 smoke: `PASS`
- Non-mutation comparison: `PASS`
- Evidence validation and sensitive-output scan: `PASS`
- Evidence:
  `tests/evidence/active-document-inspection/`
- Milestone closeout:
  `docs/milestones/active-document-inspection-v0.4.0.md`
- Commit/tag freeze: `IN PROGRESS`

## 28. Rollback/Non-applicability Explanation

Rollback is straightforward because 006C is read-only and stores no persistent
identity data:

- Stop the bridge to clear runtime identity state.
- Remove `document.get_active` from the bridge allowlist and dispatcher
  operations map.
- Remove the new staged add-on modules from `ADDON_FILES`.
- Rebuild and reinstall the previous staged add-on if needed.
- No FreeCAD document migration, file cleanup, or database rollback is needed.

Non-applicability:

- If FreeCAD is not running, use existing connection-status errors.
- If no active document exists, return `NO_ACTIVE_DOCUMENT`.
- If the active document cannot be inspected safely, return a structured
  inspection error rather than guessing or mutating.

## 29. Deferred Work

Deferred to later milestones:

- Object listing and runtime `ObjectSummary` generation.
- Object identity map.
- Dependency graph traversal.
- Detailed property categories and property inspection.
- Exact recompute/touched object attribution.
- Public MCP document tools.
- Bridge client document helpers unless approved for internal smoke only.
- ForgeBench runner and benchmark evidence schema.
- Transactions, mutation permission model, rollback, and CAD-IR.
- File open/save/export and screenshots.

## 30. Independent-review Checklist

The focused plan/code reviewer should answer:

- Does `document.get_active` remain the only new capability?
- Can invalid params reach the dispatcher queue or GUI thread?
- Do invalid params return `INVALID_DISPATCH_PARAMS` before touching queue,
  runtime, adapter, or identity state?
- Can any bridge handler call FreeCAD APIs directly?
- Does generic `ResponseEnvelope.error` remain unchanged?
- Do inspection-domain outcomes use top-level `InspectionResultEnvelope`?
- Is `InspectionResultEnvelope` never nested inside `ResponseEnvelope.result`?
- Are frozen 006B field names, ID grammar, schema versions, and retryability
  preserved?
- Is live document identity backed by weakref or explicit close cleanup, never
  `id(document)` alone?
- Are FreeCAD-proxy identity operations GUI-thread-only?
- Are IDs minted only after a stable capture attempt?
- Can a label-only change alter `document_id`?
- Can close/reopen accidentally reuse a stale `document_id`?
- Does Stop -> Start create a fresh identity session and document IDs?
- Can old-generation late results overwrite or satisfy new requests?
- Is recompute status honest when exact state is unavailable?
- Does 006C keep recompute status fixed to `unknown` without recompute calls?
- Are modified-state failures fail-closed rather than guessed?
- Are raw exceptions, paths, reprs, memory addresses, or tokens prevented from
  crossing responses and evidence?
- Does real smoke require a safe observation API map and executable evidence
  scan?
- Does staged FreeCAD loader mode work without repo package paths?
- Do fresh-process staged import tests cover `opencad_protocol.document`,
  `OpenCADBridge.identity_session`, and `OpenCADBridge.readonly_adapter`?
- Is there still no public MCP document tool?
- Are real smoke fixtures sufficient to recommend `READY FOR REAL GUI SMOKE`?
