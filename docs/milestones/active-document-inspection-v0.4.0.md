# Active Document Inspection v0.4.0

## Scope

006C adds one internal, authenticated, read-only bridge method:

```text
document.get_active
```

It returns the current active FreeCAD document as a frozen `DocumentSummary`,
or a frozen inspection-domain error. It does not expose a public MCP document
tool.

## Request Contract

`params` must be present and exactly `{}`. Invalid parameters return the
non-retryable bridge error `INVALID_DISPATCH_PARAMS` before operation lookup,
dispatcher queue insertion, Qt signal emission, FreeCAD access, or identity
allocation.

## Response Envelopes

- Document success and document-domain errors use a top-level
  `InspectionResultEnvelope`.
- Authentication, protocol, request-validation, dispatcher, timeout, and
  shutdown errors use the existing `ResponseEnvelope` with `ErrorDetails`.
- `ResponseEnvelope.error` was not widened.
- `InspectionResultEnvelope` is never nested in `ResponseEnvelope.result`.

## Architecture

The socket handler validates the request and submits one statically registered
operation to `MainThreadDispatcher`. The Qt queued slot runs the active-document
adapter on FreeCAD's GUI thread. No live FreeCAD object crosses the dispatcher
or serialization boundary.

The adapter performs at most two bounded capture attempts. It compares the
active document and all required scalar fields before and after capture. It
mints document and snapshot IDs only after a stable attempt passes every check.
Recompute state remains honestly `unknown`; inspection never calls recompute.

## Identity And Lifecycle

Each Bridge Start creates a fresh `IdentitySession` and `identity_session_id`.
The same live document receives one stable `document_id` within that session,
and every successful inspection receives a fresh `snapshot_id`.

FreeCAD 1.1.1 document proxies did not support `weakref.ref`. The reviewed real
runtime remediation permits a clearable strong reference only while a real
FreeCAD document observer is attached. The close callback used the exact
tracked proxy, ran on the GUI thread, and invalidated the lifecycle. Close and
reopen produced a new document ID.

Stop clears runtime globals before independently attempting dispatcher Stop,
server Stop, observer detach, and identity clear. Stop -> Start creates a fresh
server, dispatcher generation, observer binding, identity session, document ID,
and snapshot ID. Old-generation completions cannot satisfy new requests.

## Modified State

The App and Gui Python document proxies did not expose callable
`isModified()` methods in the supported runtime. `App::Document.isTouched()`
did not track label or object changes and was rejected.

006C reads `QMdiSubWindow.isWindowModified()` only after proving:

1. `FreeCADGui.activeDocument().Document` is the exact App document being
   inspected.
2. That GUI document's active graphics view belongs to the active MDI window.

Unavailable, ambiguous, mismatched, raising, or non-boolean GUI state fails
closed as a structured inspection failure. View types without
`activeView().graphicsView()` are intentionally unsupported in 006C.

## Error Semantics

- `NO_ACTIVE_DOCUMENT`: retryable domain error.
- `DOCUMENT_CLOSED`: non-retryable domain error after a document disappears
  during bounded capture.
- `FREECAD_INSPECTION_FAILED`: sanitized non-retryable domain failure.
- Dispatcher, timeout, shutdown, malformed request, and authentication failures
  remain bridge errors.

No raw FreeCAD exception, path, object representation, memory address, or
session credential is returned.

## Real FreeCAD Result

Final result: `PASS`

Environment:

- Windows 11 x86_64
- FreeCAD 1.1.1
- Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3
- Qt 6.8.3
- Bridge 0.1.0 / protocol 0.1

Results:

- 18/18 controller checks passed.
- Loader, commands, server, dispatcher, identity session, and observer passed.
- `dispatcher.probe` confirmed GUI-thread execution.
- Empty, simple-object, label-rename, and no-active fixtures passed.
- 100/100 sequential inspections passed with one document ID and 100 unique
  snapshot IDs.
- 8/8 concurrent inspections passed with correct correlation and unique
  snapshot IDs.
- Close/reopen lifecycle and Stop/Start identity reset passed.
- All supported non-mutation observations were unchanged.
- Observer detach, listener closure, temporary-document cleanup, and process
  exit passed.

Exact close-during-capture and mid-capture switch timing were
`not_reproduced`: the bounded adapter capture is one serialized GUI-thread
operation. Stable before/after active-document switch captures passed without
mixed fields.

## Evidence

Evidence is stored under:

```text
tests/evidence/active-document-inspection/
```

Thirteen JSON files parsed successfully. The context-aware scan recorded in
`manual-test-report.md` scanned all 14 evidence files and found zero unexpected
matches. Frozen `doc_`, `snap_`, and `ids_` values were excluded only by their
exact 22-character grammar.

## Verification

Pre-freeze verification:

```text
git diff --check: passed with line-ending normalization warnings only
ruff check: passed
ruff format --check: passed
pyright: 0 errors, 0 warnings, 0 informations
pytest: 341 passed
focused pytest: 173 passed
staged loader pytest: 3 passed
staged add-on build: passed
source/staged critical-file parity: passed
installed/staged parity: 25 files, zero mismatches
```

Final independent review:

```text
docs/reviews/006c-active-document-inspection-code-focused-review-07.md
READY FOR REAL GUI SMOKE
```

## Runtime Remediations

1. Non-weakrefable real FreeCAD proxies now use observer-backed, clearable
   strong references. Regression coverage proves close/reopen identity reset.
2. Exceptional dispatcher/server Stop failures no longer skip observer or
   identity cleanup. Combined-failure and repeated-Stop regressions persist.
3. Modified state uses a document-bound active-MDI read. Direct production
   reader tests cover document/view mismatch and every fail-closed branch.

## Non-goals

- No public MCP document tool.
- No object listing or `ObjectSummary` runtime generation.
- No object identity map.
- No dependency traversal.
- No property inspection.
- No save, open, export, recompute, selection change, or CAD mutation.
- No arbitrary Python, shell, filesystem RPC, database, graph memory, CAD-IR,
  RAG, or screenshot capability.

## Deferred Work

006D may plan object listing, runtime `ObjectSummary` generation, object
identity, and later dependency inspection. None of that work is implemented by
this milestone.
