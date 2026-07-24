# 006C Active Document Inspection Focused Plan Review 02

Review scope: focused independent re-review of the revised
`docs/execplans/issue-006c-active-document-inspection.md` against every
confirmed finding from
`docs/reviews/006c-active-document-inspection-plan-review-01.md`.

This review did not edit the ExecPlan or production files, did not launch or
install FreeCAD, and did not commit.

## Remaining blockers

None found.

## Resolved findings

| Finding | Status | Supporting ExecPlan section | Short justification |
| --- | --- | --- | --- |
| C1 | Resolved | Sections 6, 7, 8, 24, 26, 30 | The plan now keeps generic `ResponseEnvelope.error` as `ErrorDetails`, uses top-level `InspectionResultEnvelope` for inspection-domain success and domain errors, forbids nesting in `ResponseEnvelope.result`, and keeps bridge/auth/dispatcher failures on `ResponseEnvelope`. |
| H1 | Resolved | Sections 8, 12, 17, 19, 25, 26, 30 | `document.get_active` params must be exactly `{}`. Null, arrays, strings, numbers, booleans, and objects with any fields are mapped to `INVALID_DISPATCH_PARAMS` before operation lookup, dispatcher queue insertion, Qt signal emission, adapter execution, or identity access. |
| H2 | Resolved | Sections 9, 18, 23, 26, 30 | Identity no longer permits `id(document)` alone or visible names, labels, paths, hashes, reprs, or exposed memory-address-like values. Weakref plus GUI-thread `ref() is document` is preferred; explicit close cleanup is allowed only if reviewed; otherwise the plan fails closed. |
| H3 | Resolved | Sections 9, 13, 14, 18, 26, 30 | The plan separates lock-protected ID/map mutation from FreeCAD proxy ownership. Any method accepting, comparing, dereferencing, purging, or resolving live FreeCAD proxies is GUI-thread-only; handler threads may hold/pass the session object but not inspect mappings. |
| H4 | Resolved | Sections 10, 18, 25, 26, 30 | Atomic capture is defined as exactly two bounded attempts. A discarded first attempt mints no IDs, the retry starts from a fresh active-document read, and success returns the document observed at both the start and end of the successful attempt. |
| M1 | Resolved | Sections 10, 11, 18, 30 | Object count is scalar-only through `len(doc.Objects)` or equivalent. Materializing `tuple(doc.Objects)` merely to count is disallowed, and the fake test plan includes a collection that supports `__len__` but rejects iteration. |
| M2 | Resolved | Sections 8, 12, 17, 19 | Malformed adapter or domain-schema output maps to `FREECAD_INSPECTION_FAILED` with `message_code="schema_validation_failed"` and discards partial data. `FREECAD_BRIDGE_MALFORMED_RESPONSE` is reserved for actual bridge transport/envelope malformed output. |
| M3 | Resolved | Sections 16, 20, 21, 27 | Real smoke must define a read-only observation API map, record unsupported observables as `not_observable`, capture before/after values, and include a diff result. |
| M4 | Resolved | Sections 10, 11, 12, 17, 18, 23, 26 | 006C recompute status is fixed to `unknown` with empty object ID lists and `RECOMPUTE_STATUS_UNAVAILABLE`. Recompute calls, object traversal, and false clean/pending/failed claims are prohibited. |
| L1 | Resolved | Sections 15, 21, 27 | The evidence scan is scripted, case-insensitive, covers the full evidence directory, and includes token/auth terms, paths, tracebacks, memory-address patterns, 64-hex strings, and long base64/base64url-like strings. |
| L2 | Resolved | Sections 22, 24, 25, 30 | Fresh-process staged loader tests must cover `opencad_protocol.document`, `OpenCADBridge.identity_session`, and `OpenCADBridge.readonly_adapter` with repo paths absent, relevant `sys.modules` cleared, staged output only, and FreeCAD entry-file assumptions covered. |

## Envelope verdict

PASS.

The revised plan implements Review 01 Option D. The frozen repository contract
has `ResponseEnvelope.error: ErrorDetails | None`, and the plan no longer asks
to widen that generic bridge envelope. `document.get_active` inspection-domain
success, `NO_ACTIVE_DOCUMENT`, `DOCUMENT_CLOSED`, and
`FREECAD_INSPECTION_FAILED` are top-level `InspectionResultEnvelope` responses.

Bridge, authentication, malformed request, invalid params, dispatcher timeout,
dispatcher unavailable, cancellation, and shutdown errors remain
`ResponseEnvelope` outcomes. Dispatcher errors are not duplicated as inspection
errors. The plan also states that `InspectionResultEnvelope` must never be
nested inside `ResponseEnvelope.result`.

The JSON examples match the frozen shape: `DocumentSummary` success uses
`schema_version="document-summary/0.1"` and frozen IDs; inspection errors use
`schema_version="inspection-error/0.1"` plus frozen retryability; infrastructure
errors use `ErrorDetails` with `code`, `retryable`, and `message`.

## Identity verdict

PASS.

The plan now gives an implementable, session-scoped in-memory identity design.
It requires fresh `identity_session_id` creation on bridge Start, stable
`document_id` for the same currently live document inside one identity session,
fresh `snapshot_id` per successful inspection, and new identity state after
Stop -> Start.

Identity safety is sufficiently constrained for implementation: weak references
are preferred, weak-reference dereference and `is` comparison are GUI-thread
only, dead and non-live entries are purged, close observer cleanup is optional
but must be reviewed and tested, and unsafe fallback to `id(document)` alone is
forbidden. If safe continuity cannot be proven, the plan requires
`FREECAD_INSPECTION_FAILED` rather than unstable identity reuse.

The lock adds value for future concurrency around ID generation and map
mutation without implying that FreeCAD proxies are safe off the GUI thread.

## Atomic-capture verdict

PASS.

The plan defines exactly two bounded capture attempts with no sleep, polling,
unbounded retry, or recompute call. Temporary values are discarded on attempt
instability. No `document_id` is resolved or minted and no `snapshot_id` is
minted until an entire attempt passes active-document, scalar consistency,
sanitization, and generation-state checks.

The race semantics are explicit: the operation returns the active document
observed at both the start and end of the successful attempt. A discarded first
attempt may observe document A and a successful second attempt may return stable
document B, but no ID may be minted for A. Two unstable attempts fail closed,
document disappearance can become `DOCUMENT_CLOSED`, scalar instability becomes
`FREECAD_INSPECTION_FAILED`, and shutdown remains an infrastructure/dispatcher
outcome.

## Threading and lifecycle verdict

PASS.

The plan preserves the existing architecture: socket-handler threads validate
and submit, while FreeCAD document reads happen only through the GUI-thread
dispatcher. Bridge handlers must not call `FreeCAD.ActiveDocument`,
`FreeCAD.activeDocument()`, or other document APIs directly.

The lock order is concrete enough to avoid server/dispatcher/identity cycles:
server request accounting locks are not held while waiting for GUI completion,
dispatcher locks are released before Qt emission and before waiting, FreeCAD
reads occur without holding the identity lock, and identity lock use is limited
to purge/lookup/mint steps over already-captured safe material.

Lifecycle requirements are aligned with the current dispatcher model:
Stop -> Start creates a fresh server, dispatcher, dispatcher generation, and
identity session. Stopped dispatcher instances are not reused, and
old-generation late results cannot satisfy new-generation requests.

## Error-contract verdict

PASS.

The plan now separates three classes cleanly:

- Inspection-domain outcomes: top-level `InspectionResultEnvelope`.
- Bridge/auth/validation/dispatcher failures: `ResponseEnvelope`.
- Malformed adapter/domain schema output: inspection
  `FREECAD_INSPECTION_FAILED` with `message_code="schema_validation_failed"`.

Invalid `document.get_active` params are bridge-level
`INVALID_DISPATCH_PARAMS`, retryable `false`, and must not be reported as
`FREECAD_INSPECTION_FAILED`. Raw FreeCAD, PySide, Pydantic, and Python exception
strings are prohibited from responses and evidence.

The plan also preserves frozen retryability: `NO_ACTIVE_DOCUMENT=true`,
`DOCUMENT_CLOSED=false`, and `FREECAD_INSPECTION_FAILED=false`.

## Test and packaging verdict

PASS.

The required tests are specific and tied to the resolved risks. They cover exact
empty-params validation, invalid-param non-touching of queue/runtime/adapter and
identity, no ID minting on discarded attempts, weakref/observer close and reopen
behavior, GUI-thread-only identity operations, scalar object counting without
iteration, fixed recompute unknown, malformed adapter fail-closed behavior,
concurrency, Stop -> Start identity reset, and old-generation isolation.

Packaging coverage is also explicit. The staged add-on must include every new
add-on module in `ADDON_FILES`, continue copying `opencad_protocol`, avoid
copying `opencad_freecad_adapter`, and pass fresh-process staged imports for
`opencad_protocol.document`, `OpenCADBridge.identity_session`, and
`OpenCADBridge.readonly_adapter` with repository package paths absent.

## Scope verdict

PASS.

The plan remains narrow: one internal `document.get_active` bridge method, no
public MCP document tool, no object listing, no runtime `ObjectSummary`
generation, no object identity map, no dependency traversal, no detailed
properties, no mutation, no recompute, no file open/save/export, no arbitrary
Python, no database, no graph memory, no CAD-IR, no RAG, and no screenshots.

The only object-related field is scalar `object_count`, and the plan
specifically prevents that from becoming object enumeration.

## Implementation-readiness verdict

READY.

The revised ExecPlan gives enough precision to implement:

- 006C-A: minimal `IdentitySession`;
- 006C-B: active-document read-only adapter;
- 006C-C: internal `document.get_active` bridge method;
- 006C-D: lifecycle and staged packaging;
- 006C-E: automated verification;
- 006C-F: real FreeCAD smoke and freeze.

Implementation should follow the plan as written, with no public MCP tool and
no installed add-on replacement until after implementation, verification, and
independent code review.

## Plan recommendation

READY FOR IMPLEMENTATION
