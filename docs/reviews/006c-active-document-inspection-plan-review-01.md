# 006C Active Document Inspection Plan Review 01

Review scope: independent senior architecture and implementation-plan review of
`docs/execplans/issue-006c-active-document-inspection.md`.

No production files were modified. FreeCAD was not launched. No commit was made.

## Critical findings

### C1 - Response-envelope recommendation changes the generic bridge envelope instead of using the frozen inspection envelope

- Severity: Critical
- ExecPlan section/line: section 7, lines 191-208; section 24, lines 827-833
- Supporting repository contract:
  `packages/protocol/opencad_protocol/envelope.py:71-76` defines
  `ResponseEnvelope.error` as `ErrorDetails | None`; `inspection_errors.py:124-128`
  defines the already-frozen `InspectionResultEnvelope.error` as
  `InspectionErrorDetails | None`.
- Concrete failure scenario: implementation follows the plan and changes
  `ResponseEnvelope.error` to `ErrorDetails | InspectionErrorDetails`. Existing
  bridge clients/tests that treat `ResponseEnvelope` as the transport envelope
  now have to branch on error shape for all methods, even though only
  inspection operations need inspection-domain errors.
- Why it matters: 006B already introduced the inspection-domain envelope. A
  generic response-envelope union is broader than 006C needs and creates
  contract drift across handshake, dispatcher probe, and future bridge errors.
  It also makes generic client parsing more complex than necessary.
- Minimal plan correction: select Option D: keep generic `ResponseEnvelope`
  unchanged for bridge/infrastructure outcomes, and use the frozen
  `InspectionResultEnvelope` as the top-level response envelope for
  `document.get_active` domain outcomes. Do not nest it inside
  `ResponseEnvelope.result`; do not extend `ResponseEnvelope.error`.
- Implementation test required: add tests proving:
  `document.get_active` success validates as `InspectionResultEnvelope` with a
  `DocumentSummary`; `NO_ACTIVE_DOCUMENT` validates as `InspectionResultEnvelope`
  with `InspectionErrorDetails`; `DISPATCHER_TIMEOUT` and malformed requests
  remain generic `ResponseEnvelope` plus `ErrorDetails`; existing handshake and
  dispatcher probe response parsing is unchanged.

## High findings

### H1 - Invalid `document.get_active` params are left ambiguous between `INVALID_REQUEST` and `INVALID_DISPATCH_PARAMS`

- Severity: High
- ExecPlan section/line: section 12, line 444; section 19, lines 657-658
- Concrete failure scenario: implementation chooses `INVALID_REQUEST` for
  `{"unexpected": true}` params. That still rejects the request, but it no
  longer follows the dispatcher pre-validation pattern validated in 006A, where
  invalid operation params return `INVALID_DISPATCH_PARAMS` before queue/GUI
  dispatch.
- Why it matters: the real 006A gate established a precise non-retryable
  `INVALID_DISPATCH_PARAMS` contract for dispatcher operation params. 006C is
  another dispatcher-routed method and should preserve the same diagnostic and
  queue-safety contract.
- Minimal plan correction: state that `document.get_active` params must be
  exactly `{}` and any other params object or non-object params must produce
  `INVALID_DISPATCH_PARAMS`, retryable `false`, before dispatcher lookup,
  queue insertion, Qt signal emission, or adapter execution.
- Implementation test required: bridge integration test with invalid params
  asserts `INVALID_DISPATCH_PARAMS`, dispatcher queued/pending counts unchanged,
  and fake runtime emit count unchanged.

### H2 - Internal live-document identity fallback is not precise enough to prevent stale ID reuse

- Severity: High
- ExecPlan section/line: section 9, lines 319-333; section 23, lines 790-795
- Concrete failure scenario: FreeCAD document proxies do not support weak refs,
  so implementation falls back to `id(document)` plus live document-set
  validation. The user closes a document and reopens the same file/name quickly.
  Python or the FreeCAD wrapper reuses the same object identity; the stale map
  entry survives and the reopened document receives the old `document_id`.
- Why it matters: 006B identity lifecycle requires close/reopen to produce a
  new live document identity. A fallback based on `id(document)`, raw `Name`,
  path, label, hash, or repr is explicitly unsafe unless stale entries are
  impossible to reuse.
- Minimal plan correction: require this order:
  use `weakref.ref(document)` plus GUI-thread `ref() is document` comparison and
  live-set purge when weak refs work; add an explicit FreeCAD document observer
  for close/removal cleanup if the API is stable enough; if neither weak refs
  nor explicit close cleanup can be proven in fake and real smoke, fail closed
  with `FREECAD_INSPECTION_FAILED` instead of falling back to ID-only reuse.
- Implementation test required: fake close/reopen test where a new fake document
  deliberately reuses the previous private identity token; implementation must
  mint a new `document_id` or fail closed, never reuse the old ID.

### H3 - IdentitySession thread ownership is underspecified

- Severity: High
- ExecPlan section/line: section 9, lines 347-353; section 13, lines 469-473
- Concrete failure scenario: the bridge server stores an `IdentitySession`
  reachable from handler threads. A future helper asks it for current document
  state or touches a mapping that contains a FreeCAD proxy from a handler
  thread, violating the GUI-thread-only rule.
- Why it matters: a lock makes the map thread-safe as Python data, but it does
  not make FreeCAD proxy identity checks safe off the GUI thread. The plan must
  separate "thread-safe ID minting" from "FreeCAD object comparison".
- Minimal plan correction: state that any `IdentitySession` method accepting or
  comparing a live FreeCAD document may be called only inside the GUI-thread
  adapter operation. Handler threads may hold/pass the identity-session object
  but must never call document-key or purge methods directly.
- Implementation test required: fake runtime records thread role; tests assert
  document-key lookup, stale purge, and document ID assignment occur only during
  the dispatched GUI operation.

### H4 - Atomic capture should not switch silently to a different active document after a race without recording the race semantics

- Severity: High
- ExecPlan section/line: section 10, lines 377-386
- Concrete failure scenario: request starts while document A is active. During
  capture the user switches to document B. The plan says retry and capture the
  currently active document if stable. The caller receives B without any signal
  that the originally observed document changed.
- Why it matters: `document.get_active` may reasonably return the active
  document at a stable point in time, but the plan must define this explicitly
  so tests can distinguish acceptable "latest stable active document" behavior
  from a hidden inconsistent snapshot.
- Minimal plan correction: define the operation semantics as "return the active
  document observed at the start and end of the successful attempt." A failed
  first attempt because active document changed is discarded entirely; the one
  retry starts a new attempt with a new first active-document read. No document
  ID or snapshot ID is minted until an attempt is stable.
- Implementation test required: fake active-document-change test asserting no
  ID is minted for the discarded first document and the result, if successful,
  corresponds only to the second attempt's stable active document.

## Medium findings

### M1 - Object count source risks unnecessary object materialization

- Severity: Medium
- ExecPlan section/line: section 11, line 420
- Concrete failure scenario: implementation uses `len(tuple(doc.Objects))`,
  materializing every object proxy just to count objects. On a large or unusual
  document, this is slower, creates more proxy references, and weakens the
  "no object listing" boundary.
- Why it matters: 006C needs only a scalar `object_count`; it should not behave
  like an object-listing milestone.
- Minimal plan correction: prefer `len(doc.Objects)` or another constant-scope
  collection-size read. Only fall back to bounded iteration if the object
  collection cannot report length, and fail closed when counting cannot be
  bounded.
- Implementation test required: fake collection that raises on iteration but
  supports `__len__`; adapter must succeed without iterating.

### M2 - Malformed adapter output mapping conflates domain schema failure with bridge malformed response

- Severity: Medium
- ExecPlan section/line: section 12, lines 445-446
- Concrete failure scenario: the GUI operation returns malformed domain data.
  One implementation maps this to `FREECAD_BRIDGE_MALFORMED_RESPONSE`; another
  maps it to `FREECAD_INSPECTION_FAILED`. The public behavior differs despite
  the same bug.
- Why it matters: bridge malformed response should describe invalid bytes or an
  invalid bridge transport response from the server. A bad adapter result inside
  the FreeCAD add-on is an inspection implementation failure unless the
  dispatcher itself violates its dict-return contract.
- Minimal plan correction: map adapter domain validation failure to
  `FREECAD_INSPECTION_FAILED` with `message_code="schema_validation_failed"`.
  Reserve `FREECAD_BRIDGE_MALFORMED_RESPONSE` for client-side parsing of a
  malformed bridge response and for dispatcher-probe compatibility cases that
  already use it.
- Implementation test required: fake dispatcher operation returns a dict with
  unknown `DocumentSummary` fields; bridge returns inspection
  `FREECAD_INSPECTION_FAILED`, not success and not raw adapter data.

### M3 - Non-mutation proof names observables but not the safe observation API

- Severity: Medium
- ExecPlan section/line: section 16, lines 570-596
- Concrete failure scenario: smoke harness uses an observation helper that
  itself changes selection, active workbench, or transaction state while trying
  to prove non-mutation.
- Why it matters: non-mutation evidence can become self-invalidating if the
  measurement method is not constrained.
- Minimal plan correction: require the smoke harness to list the exact
  read-only FreeCAD APIs used for each before/after observation before running
  real smoke. Mark unsupported fields `not_observable` rather than probing with
  mutating commands.
- Implementation test required: manual smoke report must include an
  "observation API map" and a before/after diff summary.

### M4 - Recompute status should be fixed to `unknown` for 006C unless a real API is reviewed before implementation

- Severity: Medium
- ExecPlan section/line: section 11, line 422
- Concrete failure scenario: implementation tries to infer `clean`, `pending`,
  or `failed` from object state without object IDs, object traversal, or a
  reviewed FreeCAD API. It may report false precision or accidentally walk into
  006D/006E scope.
- Why it matters: `DocumentSummary` requires `RecomputeSummary`, but 006C has no
  object identity map and must not call recompute.
- Minimal plan correction: make the 006C default contract explicit:
  `recompute_status.status="unknown"`, empty object ID lists, and
  `message_code="RECOMPUTE_STATUS_UNAVAILABLE"` until a reviewed document-level
  read-only API proves a more precise state without traversal or mutation.
- Implementation test required: fake recompute unavailable case succeeds with
  `unknown`; any attempted recompute call fails the test.

## Low findings

### L1 - Evidence secret scan terms need executable shape

- Severity: Low
- ExecPlan section/line: section 15, lines 557-566; section 21, lines 755-764
- Concrete failure scenario: evidence is manually inspected and misses
  lower/upper-case variants or memory-address-like strings.
- Why it matters: 006B invested in sanitizer contracts; real smoke evidence
  should be checked reproducibly.
- Minimal plan correction: require a scripted case-insensitive scan over
  `tests/evidence/active-document-inspection/` for the listed terms plus
  memory-address and 64-hex/base64-like patterns.
- Implementation test required: evidence scan command recorded in
  `manual-test-report.md`.

### L2 - Plan should require fresh-process import tests for new protocol module

- Severity: Low
- ExecPlan section/line: section 22, lines 770-780; section 24, lines 827-833
- Concrete failure scenario: `opencad_protocol.document` works in the repo
  virtualenv but is missing or import-broken in the staged add-on's copied
  protocol package.
- Why it matters: prior real FreeCAD failures were loader-mode/import bugs.
- Minimal plan correction: staged add-on loader tests must import
  `opencad_protocol.document` and `OpenCADBridge.readonly_adapter` from a fresh
  process with repo paths absent.
- Implementation test required: extend `tests/test_addon_packaging.py` staged
  subprocess tests.

## Response-envelope decision

Selected option: Option D - use the existing `InspectionResultEnvelope` as the
top-level response envelope for inspection-domain outcomes, while keeping the
existing `ResponseEnvelope` unchanged for bridge/infrastructure failures.

Rationale:

- Backward compatibility: `bridge.handshake`, `dispatcher.probe`, authentication
  errors, malformed requests, timeouts, and dispatcher errors keep the current
  `ResponseEnvelope` + `ErrorDetails` contract.
- Frozen 006B compatibility: `InspectionResultEnvelope` already exists and
  canonicalizes only known inspection result schemas, including
  `DocumentSummary`; it also owns frozen retryability through
  `InspectionErrorDetails`.
- Wire-shape clarity: there is still one top-level envelope per response. Domain
  failures are not hidden inside an outer `ok=true` response.
- Client parsing: document clients parse `InspectionResultEnvelope` for normal
  inspection outcomes and fall back to `ResponseEnvelope` when the error shape
  is a bridge `ErrorDetails`.
- Duplication: dispatcher errors remain bridge errors and are not duplicated in
  inspection errors.
- Future operations: object and dependency inspection can reuse the same
  inspection envelope without changing generic bridge errors.
- Schema-version impact: no generic `ResponseEnvelope` schema change is needed.

Rejected alternatives:

- Option A, `ResponseEnvelope.error = ErrorDetails | InspectionErrorDetails`:
  broader than necessary and makes every generic bridge client branch on error
  shape.
- Option B, nested `InspectionResultEnvelope` inside `ResponseEnvelope.result`:
  creates misleading `ok=true` outer responses for domain errors and duplicates
  success/error XOR behavior.
- Option C, new shared operation-result envelope: unnecessary framework for
  006C because frozen `InspectionResultEnvelope` already covers the domain.

Successful `document.get_active`:

```json
{
  "protocol_version": "0.1",
  "request_id": "req-1",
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

`NO_ACTIVE_DOCUMENT`:

```json
{
  "protocol_version": "0.1",
  "request_id": "req-2",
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

`DISPATCHER_TIMEOUT`:

```json
{
  "protocol_version": "0.1",
  "request_id": "req-3",
  "ok": false,
  "result": null,
  "error": {
    "code": "DISPATCHER_TIMEOUT",
    "retryable": true,
    "message": "The FreeCAD GUI dispatcher request timed out before completion."
  }
}
```

Malformed request:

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

Compatibility consequences:

- `ResponseEnvelope.model_validate` should not be widened for 006C.
- The bridge write path may need a small helper that can serialize either
  `ResponseEnvelope` or `InspectionResultEnvelope`.
- Document clients must parse the operation response as
  `InspectionResultEnvelope` first for successful/domain outcomes, then parse
  bridge infrastructure errors as `ResponseEnvelope`.

## Recommended atomic-capture algorithm

```text
function get_active_document_summary(request_id, identity_session):
    assert running_on_gui_thread()

    for attempt in [1, 2]:
        first_doc = FreeCAD.activeDocument()
        if first_doc is None:
            if attempt == 1:
                return inspection_error(NO_ACTIVE_DOCUMENT, "no_active_document")
            return inspection_error(DOCUMENT_CLOSED, "document_closed")

        first_key = live_document_key(first_doc)
        first_scalars = read_required_scalars(first_doc)
        if first_scalars.error:
            return inspection_error(FREECAD_INSPECTION_FAILED, first_scalars.message_code)

        recompute = build_unknown_recompute_summary()

        second_doc = FreeCAD.activeDocument()
        if second_doc is None:
            continue
        second_key = live_document_key(second_doc)
        if second_key != first_key:
            continue

        second_scalars = read_required_scalars(second_doc)
        if second_scalars.error:
            return inspection_error(FREECAD_INSPECTION_FAILED, second_scalars.message_code)
        if second_scalars != first_scalars:
            continue

        document_id = identity_session.document_id_for(first_doc, first_key)
        snapshot_id = identity_session.new_snapshot_id()
        summary = DocumentSummary(...)
        validate summary
        return summary

    return inspection_error(FREECAD_INSPECTION_FAILED, "unstable_document_snapshot")
```

Exact mapping:

- No active document on first read: `NO_ACTIVE_DOCUMENT`.
- Document disappears during capture: retry once; if still unstable,
  `DOCUMENT_CLOSED` when disappearance is observed, otherwise
  `FREECAD_INSPECTION_FAILED`.
- Active document changes: discard attempt, retry once; no IDs minted for the
  discarded attempt.
- Object count changes: discard attempt, retry once; second unstable attempt
  returns `FREECAD_INSPECTION_FAILED`.
- Label/internal name changes: discard attempt, retry once; second unstable
  attempt returns `FREECAD_INSPECTION_FAILED`.
- Field getter throws: `FREECAD_INSPECTION_FAILED` with stable message code.
- Shutdown starts before submission: `FREECAD_SHUTTING_DOWN`.
- Shutdown/timeout while executing: existing dispatcher timeout/abandonment
  semantics; late domain result is discarded.

## Recommended identity-session algorithm

```text
IdentitySession:
    identity_session_id = new ids_ token
    lock = threading.Lock()
    entries = list[DocumentEntry]

DocumentEntry:
    document_id
    weak_doc_ref
    private_generation_marker

document_id_for(document, live_key):
    assert running_on_gui_thread()
    with lock:
        purge dead weak refs
        purge refs not present in current FreeCAD live document set
        for entry in entries:
            if entry.weak_doc_ref() is document:
                return entry.document_id
        document_id = new doc_ token
        entries.append(DocumentEntry(document_id, weakref.ref(document), marker))
        return document_id

new_snapshot_id():
    with lock:
        return new snap_ token
```

If weak refs are unsupported:

- Prefer a FreeCAD document observer that removes entries on close/removal.
- If neither weak refs nor close observer cleanup can be proven, fail closed
  rather than using `id(document)` alone.
- Never expose private identity material in responses, logs, or evidence.
- Never let handler threads call methods that compare or dereference FreeCAD
  document proxies.

## Required plan changes

1. Replace the response-envelope recommendation with Option D:
   top-level `InspectionResultEnvelope` for inspection-domain outcomes and
   unchanged `ResponseEnvelope` for bridge infrastructure errors.
2. Require `INVALID_DISPATCH_PARAMS` for invalid `document.get_active` params
   before dispatcher lookup or queue insertion.
3. Tighten IdentitySession design so live document comparison and stale purge
   are GUI-thread-only, weakref/observer-backed, and never `id(document)` alone.
4. Clarify atomic capture as two bounded attempts where no document or snapshot
   ID is minted until one attempt is stable.
5. Prefer scalar object-count reads over materializing `tuple(doc.Objects)`.
6. Map malformed adapter/domain schema output to inspection
   `FREECAD_INSPECTION_FAILED` unless the bridge transport itself is malformed.
7. Make recompute status `unknown` for 006C unless a reviewed document-level
   read-only API proves a more precise state without traversal.
8. Add an executable evidence scan requirement and observation API map.

## Tests required before implementation

Plan-level tests that must be specified before implementation starts:

- Response contract tests for success, inspection error, dispatcher error, and
  malformed request.
- Invalid params pre-dispatch queue/emit counter test.
- Weakref/observer identity test including close/reopen and simulated identity
  reuse.
- GUI-thread-only identity operation assertion.
- Atomic capture active-document-change test with no IDs minted for discarded
  attempts.
- Object-count no-iteration test.
- Malformed adapter result fail-closed test.
- Recompute unknown/no-recompute-call test.
- Fresh-process staged loader imports for new add-on and protocol modules.

Tests that can wait for implementation but must pass before real GUI smoke:

- Full unit/fake/bridge integration suite.
- Existing handshake, dispatcher, packaging, and scope-guard regressions.
- `ruff`, format check, `pyright`, `pytest`, and staged add-on build.

## Real-FreeCAD-only risks

- Whether FreeCAD document proxies support weak references.
- Whether a stable document-close observer is available and safe.
- Exact read-only API for `is_modified`.
- Whether any reviewed recompute/touched-state read can be trusted without
  object traversal.
- Whether before/after workbench and undo/transaction state are safely
  observable without mutation.
- Stale installed add-on modules after copying staged files.
- Real GUI timing for close-during-capture cases.

## Scope assessment

The plan stays mostly inside 006C scope. It does not plan object listing,
runtime `ObjectSummary`, dependency traversal, public MCP tools, mutation, file
operations, database, graph memory, CAD-IR, knowledge retrieval, or screenshots.

The only scope-sensitive items are:

- `object_count` must remain scalar-only and must not become object listing.
- response-envelope changes must not broaden generic bridge transport behavior.
- bridge client document helpers remain deferred unless they are strictly
  private smoke tooling and reviewed separately.

No statement appears to import the external Work Pack over frozen repository
contracts. The ExecPlan correctly marks superseded advisory ID/recompute/error
proposals at lines 70-77.

## Plan recommendation

FIX PLAN BEFORE IMPLEMENTATION

The plan is close and correctly scoped, but the response-envelope decision and
identity fallback are significant enough that implementation should not start
until the ExecPlan is amended and re-reviewed. After those changes, the likely
next recommendation can be `READY FOR IMPLEMENTATION`.
