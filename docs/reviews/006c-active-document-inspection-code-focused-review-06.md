# 006C Active Document Inspection Code Focused Review 06

## Critical Findings

None.

## High Findings

### 1. Modified state is not bound to the inspected document

`_create_gui_modified_state_reader()` accepts the document being inspected but
deliberately ignores it, then returns the modified flag from whichever
`QMdiSubWindow` is active
(`apps/freecad_addon/OpenCADBridge/commands.py:80-99`). The adapter proves that
the App active document is stable before and after its scalar reads
(`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:90-145`), but it never
proves that the active MDI subwindow belongs to that same document.

This permits a successful but incorrect `DocumentSummary`: if App document A is
stable while the active MDI window represents document B, both modified-state
reads can return the same valid boolean for B and the adapter will publish that
boolean as A's `is_modified`. The current failure handling does not close this
case because no exception or non-boolean value is produced.

Before real GUI smoke, the reader must establish a reviewed, non-mutating link
between the active MDI subwindow and the supplied App document. Multiple views
of the same document may be valid, but title/label matching is not a stable
identity proof. If the association cannot be established, the operation must
fail closed with a structured inspection failure.

Required regression coverage:

- App active document and active MDI window refer to the same document:
  return the MDI modified flag.
- They refer to different documents: fail closed and mint no document or
  snapshot ID.
- A document is active but has no active MDI subwindow: fail closed.
- Zero or multiple discoverable MDI areas, a missing Qt API, a raising getter,
  and a non-boolean result: fail closed without leaking exception text.
- The association and modified flag change between the two scalar captures:
  consume only the one bounded retry, then fail closed if still unstable.

## Medium Findings

### 1. The Qt remediation lacks a production-reader unit test

The only new focused test injects an arbitrary callable into the adapter and
checks that it is called twice and must return a boolean
(`tests/test_active_document_adapter_fake.py:232-256`). No test invokes
`_create_gui_modified_state_reader()` itself. Consequently, the suite does not
exercise `getMainWindow()`, `findChildren(QMdiArea)`, `activeSubWindow()`,
`isWindowModified()`, PySide import behavior, document/window alignment, or the
reader's fail-closed branches.

The temporary runtime probe demonstrates that this Qt signal tracks the
observed unsaved-change state in the tested FreeCAD runtime, but it does not
establish the document ownership property required for a correct
`DocumentSummary`. The missing production-reader tests should be added with the
High finding's fix.

### 2. Exceptional Stop coverage does not persist the full failure combination

`stop_bridge()` clears all global handles first and independently attempts
dispatcher Stop, server Stop, observer detach, and identity clear
(`apps/freecad_addon/OpenCADBridge/commands.py:247-277`). The implementation
therefore satisfies the required cleanup ordering when dispatcher or server
shutdown raises.

The committed regression covers a failing server with a successful dispatcher
and confirms observer detach, identity clear, sanitized reporting, and global
cleanup (`tests/test_addon_commands.py:442-480`). It does not make both
dispatcher and server Stop raise in the same call. A persisted regression
should cover that combination and repeated Stop so a future early return cannot
silently reintroduce the lifecycle leak.

### 3. Strong-reference safety still depends on real callback proxy identity

The non-weakref fallback is correctly restricted to an attached observer-backed
tracker (`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:81-94`).
Close notification clears the strong callable, creates a new lifecycle epoch,
and prevents reuse of the old document ID
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:153-167`). Detach and
fail-closed paths clear all retained strong references
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:180-202`,
`241-254`).

The close/reopen tests, however, pass the exact tracked Python proxy back to the
observer (`tests/test_active_document_identity.py:153-177`,
`tests/test_active_document_adapter_fake.py:214-229`). If real FreeCAD supplies
a distinct Python wrapper in `slotDeletedDocument`, `mark_document_closed()`
returns false and the callback currently takes no fail-closed action
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:257-265`). Purging
against `listDocuments()` protects the normal new-wrapper reopen case, but
static tests do not prove the same-proxy reuse boundary under a mismatched close
callback. Real smoke must record safe boolean identity observations for the
active proxy, live-document-set proxy, and close callback, then verify
close/reopen always receives a fresh `document_id`. Any unprovable combination
must fail closed rather than reuse identity.

## Low Findings

None.

## Confirmed Correct

- `ResponseEnvelope.error` remains the frozen bridge `ErrorDetails` type, while
  document-domain success and errors use top-level
  `InspectionResultEnvelope`; no nested inspection envelope was introduced.
- `document.get_active` params are normalized only for generic envelope
  validation and then validated from the original payload before dispatcher
  lookup or submission
  (`apps/freecad_addon/OpenCADBridge/bridge_server.py:267-347`).
  The integration test covers null, arrays, scalars, booleans, and unknown
  fields with unchanged queue, pending, emit, FreeCAD-read, and identity counts
  (`tests/test_document_get_active_bridge.py:273-327`).
- The adapter enforces its identity-session owner thread before any FreeCAD
  read, captures at most two attempts, compares before/after scalar values, and
  resolves document and snapshot IDs only after a stable attempt
  (`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:65-201`).
- The Qt operations used by the remediation are observational. No event loop,
  recompute, selection change, document write, or other mutation was added.
- Strong fallback references are not derived from names, paths, hashes,
  `repr()`, or `id(document)`, and are cleared on close, detach, fail-closed,
  and session shutdown.
- Dispatcher terminal lifecycle, timeout abandonment, and old-generation result
  isolation remain covered by the dispatcher tests.
- Staged modules retain package and add-on-root import branches. The PySide
  import is lazy inside the GUI reader, so importing the staged add-on does not
  require PySide outside FreeCAD.
- No public MCP document tool, object listing, mutation method, recompute call,
  arbitrary Python surface, or unrelated CAD capability was introduced.

## Test And Runtime Assessment

The supplied automated baseline is internally consistent with the reviewed
tree: Ruff passed, formatting covered 56 files, Pyright reported zero errors,
the full suite reported 328 passed, the focused suite reported 160 passed, the
staged loader suite reported 3 passed, and the add-on build passed. Per the
review instruction, these commands were not rerun.

The real evidence justifies rejecting App/Gui Python `isModified()` and
`App::Document.isTouched` as 006C's modified-state source. It supports
`QMdiSubWindow.isWindowModified()` as a promising read-only signal, but not yet
as a document-bound signal. After the High finding is fixed, real smoke must
still validate GUI-thread execution, document/window alignment across document
switches, false-to-true modified transitions, non-mutation, observer callback
identity, close/reopen IDs, Stop/Start identity reset, and listener cleanup.

## Scope Assessment

The implementation remains within 006C's narrow internal active-document
inspection scope. The required change is a focused correctness constraint on
the new modified-state reader, not an architectural expansion.

## Recommendation

FIXES STILL REQUIRED
