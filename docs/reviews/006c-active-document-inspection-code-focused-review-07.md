# 006C Active Document Inspection Code Focused Review 07

## Critical Findings

None.

## High Findings

None.

## Medium Findings

None.

## Low Findings

None.

## Review 06 Remediation

The review 06 blocker is fixed.

`_create_gui_modified_state_reader()` now proves both required associations
before reading the Qt modified flag:

1. `FreeCADGui.activeDocument().Document` must be the exact App document passed
   by the adapter.
2. That GUI document's `activeView().graphicsView()` must be either the active
   MDI widget itself or a descendant of it.

The implementation fails closed when either association is absent
(`apps/freecad_addon/OpenCADBridge/commands.py:80-110`). It does not use a
window title, label, internal name, file path, hash, `repr()`, or memory address
as a document link.

The production reader is directly exercised for the matching-document success
path and exact App-document mismatch
(`tests/test_addon_commands.py:207-222`). Its fail-closed matrix covers zero and
multiple MDI areas, no active subwindow, no active widget, a mismatched view,
missing `graphicsView()` and `isWindowModified()` APIs, a raising modified
getter, and a non-boolean result
(`tests/test_addon_commands.py:225-278`).

The user-supplied real FreeCAD 1.1.1 probe additionally confirms the two runtime
identity/containment predicates and an observed false-to-true
`isWindowModified()` transition. That runtime observation resolves the API
feasibility question that static fakes cannot answer.

## GUI Thread And Capture Races

The operation first calls `IdentitySession.assert_owner_thread()` and returns a
structured inspection failure before any FreeCAD read on a wrong thread
(`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:65-81`). The identity
session owner is the bridge-start thread, and the operation is registered only
in the Qt-backed dispatcher operation table
(`apps/freecad_addon/OpenCADBridge/commands.py:197-219`). In the supported
runtime, command Start and dispatched execution therefore share the FreeCAD GUI
thread. A wiring error fails closed as `identity_thread_violation`.

Each of the adapter's at most two attempts performs the document-bound modified
read twice, around a second App active-document identity check
(`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:86-147`). A document/view
mismatch or missing view API raises inside the reader and is normalized to
`modified_state_read_failed`; arbitrary exception text does not cross the
adapter boundary (`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:204-229`).
A changed boolean makes the scalar captures unequal and consumes only the one
bounded retry. Persistent instability fails closed as
`FREECAD_INSPECTION_FAILED`, while a stable second attempt may succeed.

The modified-state instability regression proves four reader calls across
exactly two attempts and no document/snapshot ID allocation
(`tests/test_active_document_adapter_fake.py:259-276`). The production-reader
tests and adapter-instability test exercise the two halves of this composition
without introducing a Qt event loop, polling, sleep, recompute, selection
change, or document mutation.

View types without `graphicsView()` are intentionally unsupported in 006C:
they fail closed rather than guessing a modified state. Zero or multiple
discoverable MDI areas receive the same treatment.

## Lifecycle And Identity

Simultaneous dispatcher and server Stop failures do not short-circuit cleanup.
`stop_bridge()` removes all generation globals first, then attempts dispatcher
Stop, server Stop, observer detach, and identity clear independently, returning
only a sanitized cleanup failure
(`apps/freecad_addon/OpenCADBridge/commands.py:258-288`). The combined-failure
regression also verifies repeated Stop, observer removal, inactive identity,
and cleared builtins state
(`tests/test_addon_commands.py:648-686`).

The non-weakref fallback remains restricted to an attached FreeCAD document
observer and stores only a clearable exact-proxy reference
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:81-114`). Close,
detach, fail-closed, and clear paths release that strong reference
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:153-202`,
`241-265`). Observer-backed non-weakref close/reopen tests require a new
document ID and retain only one current mapping
(`tests/test_active_document_identity.py:153-177`,
`tests/test_active_document_adapter_fake.py:214-229`).

The remaining question of whether every real FreeCAD close callback supplies
the same Python proxy is a real-runtime-only risk, not a newly introduced
static defect. The real smoke must still record callback identity behavior and
prove close/reopen receives a fresh document ID; an unprovable callback path
must fail closed.

## Frozen Contracts And Dispatch

The generic `ResponseEnvelope.error` remains `ErrorDetails`
(`packages/protocol/opencad_protocol/envelope.py:70-120`). Document-domain
success and errors remain top-level `InspectionResultEnvelope` values
(`packages/protocol/opencad_protocol/inspection_errors.py:123-195`);
`InspectionResultEnvelope` is not nested inside `ResponseEnvelope.result`.
Bridge serialization preserves that distinction
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:451-485`,
`571-587`).

`document.get_active` params are validated as exactly `{}` before dispatcher
lookup or submission (`apps/freecad_addon/OpenCADBridge/bridge_server.py:323-347`).
The integration regression covers null, arrays, strings, numbers, booleans,
unknown fields, and omitted params while asserting unchanged queue/pending
counts, no Qt emission, no FreeCAD read, and no identity allocation
(`tests/test_document_get_active_bridge.py:273-327`).

The adapter performs at most two capture attempts and resolves the stable
document ID plus fresh snapshot ID only after before/after document and scalar
checks, a live-document-set check, and active identity-session checks
(`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:83-193`). Dispatcher
timeouts remain bridge errors and late executing results are abandoned
(`tests/test_document_get_active_bridge.py:447-474`). Terminal dispatcher
lifecycle and old-generation result isolation remain enforced by generation
markers and dedicated dispatcher regressions.

## Loader, Sanitation, And Scope

The new runtime modules retain package and staged add-on-root import branches.
They are included in the staged build, and fresh-process loader coverage
imports `document_lifecycle`, `identity_session`, `readonly_adapter`, and the
document protocol without repository package paths
(`scripts/build_freecad_addon.py:14-37`,
`tests/test_addon_packaging.py:19-44`, `135-220`). The PySide import remains
lazy inside the GUI reader, so package and entry-file loading do not require
PySide before the operation executes.

Reader and FreeCAD exceptions are reduced to stable message codes; no raw
exception, path, token, object `repr()`, or memory address is serialized.
The Qt calls are observational only. No public MCP document tool, object
listing, mutation command, recompute, arbitrary Python, save/open/export
surface, or unrelated CAD abstraction was added
(`tests/test_scope_guards.py:24-50`).

## Verification Assessment

The supplied current baseline reports Ruff and format checks passing, Pyright
with zero errors, 54 targeted tests passing, the staged add-on build passing,
and all three staged-loader tests passing. Per this review's constraints, those
commands were not rerun and FreeCAD was not launched.

Static review finds the candidate ready for the real GUI gate. Real smoke must
still validate the modified transition in ordinary FreeCAD views, document and
view alignment during active-document switching, non-mutation, close-callback
proxy identity, close/reopen IDs, Stop/Start identity reset, old-generation
isolation, and listener/process cleanup.

## Recommendation

READY FOR REAL GUI SMOKE
