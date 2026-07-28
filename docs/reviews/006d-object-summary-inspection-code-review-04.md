# 006D Object Summary Inspection Code Review 04

## Findings

### Critical

None.

### High

None.

### Medium

None.

### Low

None.

## Review 03 H1 closure

H1 is fully closed.

- Every mandatory manual result is parsed with an anchored, line-oriented
  match, and validation accepts only the exact singleton list containing its
  required value (`scripts/validate_object_summary_evidence.py:466-480`).
  Missing values, duplicate PASS values, appended FAIL values, contradictory
  values, and any other non-PASS value therefore fail. This is applied to the
  final result, evidence scan result, listener cleanup, observer detach, and
  the required `NONE` traceback result
  (`scripts/validate_object_summary_evidence.py:556-569`).
- The evidence scan command is independently parsed as an anchored line and
  must occur exactly once with a nonempty value
  (`scripts/validate_object_summary_evidence.py:483-490`).
- Both non-mutation artifacts must contain a nonempty comparison ID and an
  observation mapping with exactly the supported keys and no null top-level
  values (`scripts/validate_object_summary_evidence.py:55-69`,
  `scripts/validate_object_summary_evidence.py:387-407`). Cross-file
  validation requires matching comparison IDs and exact Python mapping
  equality (`scripts/validate_object_summary_evidence.py:444-463`).
  Consequently, the after-artifact assertion flags cannot conceal any actual
  observation difference.
- Negative regressions change a real observation value and require an
  `observation_mismatch` error
  (`tests/test_object_summary_evidence.py:355-362`). They also append a
  contradictory FAIL, append a duplicate PASS, and append a cleanup FAIL, each
  of which must be rejected
  (`tests/test_object_summary_evidence.py:385-408`). The existing replacement
  regressions also reject direct non-PASS final and scan results
  (`tests/test_object_summary_evidence.py:365-382`).

## Area verdicts

### Schema and wire compatibility

Pass. `DocumentListObjectsRequest` requires an exact empty mapping
(`packages/protocol/opencad_protocol/object_listing.py:39-49`), and the bridge
requires and validates raw params before dispatch
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:340-357`). The collection
enforces its fixed schema and cross-field invariants
(`packages/protocol/opencad_protocol/object_listing.py:65-172`), while the
known-result registry only adds the new collection discriminator
(`packages/protocol/opencad_protocol/inspection_errors.py:259-268`). No frozen
006B/006C envelope or schema was narrowed.

### GUI-thread capture, identity, and lifecycle

Pass statically. Adapter entry asserts GUI-thread ownership before FreeCAD
access (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:139-149`).
One generation coordinator owns the state revision
(`apps/freecad_addon/OpenCADBridge/generation_state.py:67-92`). Reuse requires
the exact proxy, document identity, lifecycle epochs, internal Name, and
generation (`apps/freecad_addon/OpenCADBridge/identity_session.py:577-610`).
Retirement is applied to all prepared candidates, including byte-omitted
objects (`apps/freecad_addon/OpenCADBridge/identity_session.py:159-193`), and
the lifecycle-record cap is checked before promotion
(`apps/freecad_addon/OpenCADBridge/identity_session.py:160-185`). The create
callback checks its owner thread before dereferencing the proxy
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:609-617`).

### Prepared completion atomicity

Pass. The completion lock covers generation/deadline eligibility, prepared
state commit, result selection, terminal state, and signaling
(`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:183-227`). Timeout and
Stop use the same terminal transition protocol
(`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:276-305`,
`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:388-422`), while the
coordinator requires the exact base state and next revision
(`apps/freecad_addon/OpenCADBridge/generation_state.py:228-243`). A timeout,
Stop, generation change, or revision conflict cannot publish prepared IDs.

### Membership, count, and byte-bound truncation

Pass. A stable attempt acquires `document.Objects` exactly twice, at
`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:181` and
`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:234`. Final
validation rechecks the second collection's count, membership, document
association, and lifecycles without a third acquisition
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:425-496`).
Binary search chooses the maximal native-order nonempty prefix that fits the
canonical response ceiling; an empty document alone returns an empty success,
and first-object overflow returns the typed limit error
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:348-422`).

Preparation and transport use the same compact, ASCII-safe, NaN-rejecting
UTF-8 encoder including one newline
(`apps/freecad_addon/OpenCADBridge/response_encoding.py:13-24`). The writer
requires prepared-byte parity, enforces 65,536 bytes before transport, and
sends one complete line
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:696-725`).

### Shared 006C/006D regression and packaging

Pass. The mixed-method regression binds the actual 006C and 006D factories to
one real identity session/coordinator and verifies shared document/session
identity, fresh snapshots, and stable object identity
(`tests/test_dispatcher.py:747-813`). Packaging includes the new add-on
modules and full protocol package (`scripts/build_freecad_addon.py:14-40`).
The parity test covers nine critical add-on modules plus the protocol listing
module (`tests/test_addon_packaging.py:250-276`). A fresh read-only hash audit
of the current repository `dist` returned exact parity for all 10 files.

### Evidence gate

Pass for pending-evidence preparation. The repaired freeze validator now
enforces the approved manual-result and non-mutation contracts. The recorded
third-remediation verification reports Ruff and format passing, Pyright with
zero errors, full pytest at 401 passed, the focused 006D/shared slice at 84
passed, pending preparation passing, and freeze mode rejecting all 17 pending
artifacts
(`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:263-271`,
`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:288-306`).
The same record states that the staged add-on was built twice and critical
source/staged parity was 10/10. These execution claims were audited against
the current tests, validator, staged file set, and current hash parity; they
were not treated as proof of real FreeCAD behavior.

### Scope and non-mutation

Pass statically. Scope guards confirm that `document.list_objects` is not a
public MCP tool, the adapter does not traverse the deferred geometry,
property, or relationship surfaces, and no listed mutation or arbitrary
Python capability was introduced (`tests/test_scope_guards.py:24-65`). No
production dependency or unrelated public capability was added. Actual GUI
non-mutation remains a mandatory real-runtime observation, not a static
claim.

## Real-FreeCAD-only risks

The following remain mandatory pinned-runtime gates rather than unresolved
static defects:

- callback availability, ordering, proxy/document association, GUI-thread
  identity, duplicate handling, detach behavior, and delete/close/recreate
  retirement;
- weak/nonweak proxy behavior and release of retained strong references;
- native `document.Objects` ordering/materialization, auto-origin membership,
  exact two-acquisition behavior, and 500/501-object responsiveness;
- real `Name`, `Label`, `TypeId`, `ViewObject.Visibility`, modified state,
  selection, workbench, recompute, and undo/transaction observations;
- installed/staged parity, exact wire-boundary behavior, heartbeat latency,
  sanitation, listener cleanup, observer detach, process cleanup, and complete
  before/after non-mutation evidence.

READY FOR REAL GUI SMOKE
