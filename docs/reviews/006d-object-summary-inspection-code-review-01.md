## Executive verdict

`FIX BEFORE REAL GUI SMOKE`.

The current 006D tree has no Critical finding, but it has three High defects:
an inspected byte-omitted object can revive a stale ID after an internal-Name
round trip, the create callback reads a FreeCAD proxy before checking callback
thread ownership, and the freeze-evidence validator accepts failed or
misassigned evidence. These are code defects, not real-FreeCAD-only unknowns.

The strict collection schema, prepared-completion state machine, canonical
response writer, 006C prepared-path migration, packaging layout, and narrow
read-only scope are otherwise substantially aligned with the approved design.

## Critical findings

None.

## High findings

**H1. A byte-omitted renamed object can retain and later revive its stale
object ID.**

`PreparedObjectBatch.select_prefix()` limits replacement/removal to
`selected_proxies`; it retains every live base entry whose proxy is not in the
selected response prefix (`apps/freecad_addon/OpenCADBridge/identity_session.py:156-182`).
Preparation correctly detects the omitted object's changed internal Name and
creates a different provisional candidate
(`apps/freecad_addon/OpenCADBridge/identity_session.py:426-452`), but selecting
a shorter byte-fitting prefix neither commits that candidate nor retires the
old mismatched entry. If the Name later returns to its prior value,
`_matching_object_entry()` accepts the retained old entry and old ID
(`apps/freecad_addon/OpenCADBridge/identity_session.py:559-575`).

I reproduced this with the current classes: map two objects, change the second
Name without a callback, prepare both, commit only the first, restore the
second Name, and inspect it again. The new omitted candidate differed, but the
original ID was reused. This violates Name-change rotation and the guarantee
that only a still-valid previously mapped omitted object retains its mapping.
The existing omitted-ID test covers only never-before-mapped new IDs
(`tests/test_object_identity.py:107-118`).

**H2. `slotCreatedObject` dereferences a FreeCAD proxy before the callback
thread guard.**

The observer reads `object_proxy.Document` before calling the tracker
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:606-613`), while the
owner-thread assertion occurs only inside `register_object_live()`
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:328-330`). Therefore a
wrong-thread create callback performs exactly the unreviewed FreeCAD proxy read
that the fail-closed design forbids before object capability is disabled.

This is a defect even though actual callback threading remains a pinned-runtime
question: the fallback path must be safe if the callback is off-thread. The
current test proves only that capability becomes unavailable and uses a plain
attribute, so it does not detect the forbidden read
(`tests/test_object_lifecycle.py:77-91`).

**H3. The evidence validator can pass mandatory evidence whose status is
`FAIL`, arbitrary, or assigned to the wrong fixture file.**

For non-pending JSON, the validator checks required key presence, rejects only
the literal `unsupported`, and conditionally checks `not_reproduced`; it never
requires `status == "pass"` and never binds each filename to its expected
fixture (`scripts/validate_object_summary_evidence.py:64-77`). A file with
`"status": "FAIL"` therefore contributes no validation error. A mandatory
file can also use one of the three approved race fixture names and
`not_reproduced`, bypassing its own fixture because only the payload fixture
name is checked.

This contradicts the runbook's mandatory all-pass rule
(`docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:297-306`)
and could allow failed real evidence to satisfy the automated freeze gate. The
validator tests cover pending markers and one disallowed `not_reproduced`
value, but no failed/arbitrary status or filename-to-fixture mismatch
(`tests/test_object_summary_evidence.py:17-60`).

## Medium findings

**M1. The approved post-preparation membership/Name revalidation is absent.**

The second capture and lifecycle checks finish before live-document lookup,
identity preparation, collection construction, and repeated size-search
encoding (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:243-292`).
The prepared result is then returned without another active-document,
membership, proxy, or Name check
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:310-311`).

Normal same-thread Qt execution greatly reduces the interleaving window, but
the approved design explicitly required this final revalidation as defense
against callback/thread ambiguity. Add a deterministic hook/barrier regression
that mutates the captured state between sizing and prepared completion.

**M2. Prepared provisional promotion can exceed the lifecycle-record cap.**

The callback-created path fails closed at
`MAX_DOCUMENT_OBJECT_COUNT`
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:362-366`), but
`select_prefix()` appends selected provisional records without checking the
combined record count
(`apps/freecad_addon/OpenCADBridge/identity_session.py:157-175`). A state at
the cap can therefore gain more records through inspection promotion, contrary
to the explicit generation memory bound. No cap-churn test exercises this
path.

**M3. Focused tests do not cover several required race and lifecycle
regressions.**

The prepared dispatcher additions cover success, executing timeout, revision
conflict, and false-return observation
(`tests/test_dispatcher.py:432-602`), but not Stop-versus-prepared-commit,
lifecycle invalidation versus prepared commit, or mixed real 006C/006D
prepared operations. Object lifecycle coverage ends after basic callbacks,
wrong-thread capability failure, and detach
(`tests/test_object_lifecycle.py:32-108`). Adapter coverage lacks deterministic
delete-during-capture, post-sizing mutation, 500-index bounds, document-count
overflow, one-object-cannot-fit, repeated/concurrent identity behavior, and
nonweak omitted-reference cleanup
(`tests/test_object_listing_adapter_fake.py:140-244`).

The full and focused suite passes are useful regression evidence, but the
focused suite is materially smaller than the approved test matrix and misses
the paths containing H1, H2, M1, and M2.

## Low findings

**L1. Critical source/staged hash parity omits the new protocol contract.**

The parity test hashes the nine add-on Python modules but not
`opencad_protocol/object_listing.py`
(`tests/test_addon_packaging.py:250-269`). The build copies the full protocol
tree, so this is not a loader defect, but the claimed critical-file parity does
not independently cover the new wire schema.

**L2. The living test matrix overstates completed coverage.**

The implementation record marks lifecycle, dispatch, adapter, bridge, and
evidence coverage complete
(`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:157-169`)
despite the missing regressions above and the freeze-validator defect. It
should be corrected during remediation rather than used as readiness evidence.

## Confirmed implementation properties

- The only new bridge method is the internal
  `document.list_objects`; no MCP server file changed.
- Params are present-empty and are rejected before dispatcher submission
  (`apps/freecad_addon/OpenCADBridge/bridge_server.py:340-357`).
- `ObjectSummaryCollection` strictly enforces ownership, unique IDs, fixed
  honesty fields, relationship emptiness, page arithmetic, and truncation
  arithmetic (`packages/protocol/opencad_protocol/object_listing.py:67-172`).
- Frozen standalone `ObjectSummary` code is unchanged, and its broader
  alternatives remain explicitly tested
  (`tests/test_document_list_objects_protocol.py:154-159`).
- One immutable generation-state reference contains document/object lifecycle
  and identity state (`apps/freecad_addon/OpenCADBridge/generation_state.py:66-80`).
- Prepared completion holds the completion lock through coordinator commit,
  result selection, terminal state, and signaling
  (`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:183-227`).
- A waiter whose `Event.wait()` returns false uses the lock-backed
  expire-or-observe result (`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:514-526`).
- Capture indexes no more than 500 objects from each acquired collection and
  performs two `document.Objects` acquisitions per stable attempt
  (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:181-199`,
  `apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:229-237`).
- The object mapper reads only Name, Label, TypeId, and scalar
  ViewObject.Visibility; shape, state, property, and relationship getters are
  absent (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:488-511`).
- Canonical preparation and writer encoding share one encoder, include the
  newline in the 65,536-byte limit, and use one `sendall` buffer
  (`apps/freecad_addon/OpenCADBridge/response_encoding.py:13-24`,
  `apps/freecad_addon/OpenCADBridge/bridge_server.py:696-725`).

## Schema verdict

The proposed `object-summary-collection/0.1` contract is minimal, strict, and
matches the approved field order and cross-field invariants. Registering it in
`InspectionResultEnvelope` adds one known success type without changing
generic `ResponseEnvelope.error`
(`packages/protocol/opencad_protocol/inspection_errors.py:259-269`).

No narrowing of frozen `ObjectSummary`, `PageMetadata`, or
`TruncationMetadata` was found. Schema verdict: acceptable for real-smoke
preparation after the High findings are fixed; it is not yet frozen.

## Lifecycle and identity verdict

Selected live objects preserve IDs across Label changes, rotate on a selected
internal-Name mismatch, use fresh snapshots, and remove entries on observed
delete/document close. Object-capability failure is represented independently
from document capability
(`apps/freecad_addon/OpenCADBridge/generation_state.py:177-226`).

The verdict is not smoke-ready because H1 permits stale ID revival for an
inspected omitted object, H2 violates callback-thread fail-closed behavior, and
M2 breaks the declared lifecycle-record bound.

## Prepared completion verdict

The lock protocol itself is sound: timeout/Stop and prepared completion
serialize on one completion lock; commit validates exact base state under the
coordinator lock; the state swap precedes stored terminal success; and a false
wait result observes committed success. No reverse coordinator-to-completion
lock acquisition was found.

Prepared completion verdict: implementation acceptable, but the missing
Stop/lifecycle/mixed-operation barriers in M3 must be added before relying on
the proof for real smoke.

## Capture and truncation verdict

The implementation uses at most two attempts, derives count and prefix from
one acquisition per phase, compares native prefixes by exact proxy identity,
compares scalar fingerprints, and chooses the largest byte-fitting non-empty
prefix. Forbidden shape/property/status/relation reads were not found.

Capture verdict: conditionally acceptable after adding the approved
post-preparation revalidation and its regression test. Count and byte
truncation arithmetic is otherwise honest.

## Byte-limit verdict

The canonical encoder exactly matches the approved separators, ASCII escaping,
NaN rejection, UTF-8 encoding, and trailing newline. The writer re-encodes,
checks prepared-byte parity, rejects known oversize lines before any send, and
uses one `sendall` call. The exact-limit and one-byte-over writer tests are
appropriate (`tests/test_document_list_objects_bridge.py:403-429`).

Byte-limit verdict: pass, with L1 limited to staged protocol hash evidence.

## Threading and shutdown verdict

The coordinator/completion lock order is acyclic, Stop clears globals before
cleanup, old observers are disabled, and old coordinators are cleared.
Prepared waiter timeout behavior is correctly lock-backed.

Threading verdict: fail before smoke because H2 performs an off-thread-capable
FreeCAD proxy read before the thread guard and M3 omits required
Stop/prepared/lifecycle barrier coverage.

## 006C regression verdict

`document.get_active` now prepares document/snapshot identity and uses the same
dispatcher completion protocol without changing its result/error models
(`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:194-256`). Static review
found no frozen wire-shape or error-envelope regression.

The implementation agent reports 128 focused frozen-006C tests passing and
386 total tests passing; I did not rerun those suites. The remaining concern is
missing mixed 006C/006D prepared-race coverage, not an observed 006C contract
failure.

## Packaging verdict

All new add-on modules are in `ADDON_FILES`
(`scripts/build_freecad_addon.py:14-29`). Tests cover package imports,
FreeCAD entry-file loader mode without `__file__`, clean rebuilds, command
registration, and source/staged parity. No production dependency was added.

Packaging verdict: pass for loader compatibility, subject to adding protocol
schema hash parity per L1.

## Real-FreeCAD-only risks

The following remain real-FreeCAD-only risks, not current code defects:

- exact create/delete/change callback availability, proxy association,
  ordering, detach behavior, and same-proxy delete/recreate behavior;
- weak-reference support and real nonweak proxy release behavior;
- native `document.Objects` materialization/order, auto-origin inclusion, and
  500/501-object acquisition latency;
- real TypeId/ViewObject.Visibility behavior and read-only observability;
- Qt heartbeat responsiveness, exact installed payload boundary, and GUI
  non-mutation observations.

The runbook correctly makes these mandatory failure gates rather than claiming
them from fake tests. H3 must be fixed before the validator can enforce that
gate reliably.

## Scope verdict

The diff adds no public MCP object/document tool, CAD mutation, arbitrary
Python, filesystem/process/network capability, relationship traversal,
geometry access, persistent identity store, or production dependency. The
cross-cutting coordinator, dispatcher, lifecycle, encoder, packaging, and ADR
changes are within the approved 006D architecture.

Scope verdict: pass.

## Recommendation

FIX BEFORE REAL GUI SMOKE
