## Executive verdict

`FIX BEFORE REAL GUI SMOKE`.

The post-remediation tree has no Critical finding, but it has one High finding:
the freeze evidence validator still accepts materially incomplete fixture
evidence and a manual report whose final result is absent or `FAIL`. The exact
JSON status and filename-to-fixture checks added for review 01 H3 are correct,
but they do not make the validator an effective mandatory freeze gate.

Review 01 H1, H2, M2, and L1 are directly remediated. M1 and M3 are only
partially remediated: final revalidation still does not prove current native
collection membership, and the mixed 006C/006D test uses one synthetic prepared
operation for both method names instead of the real adapters. The strict schema,
identity retirement, prepared completion, canonical byte writer, packaging,
and narrow read-only scope otherwise remain aligned with the approved plan.

The implementation agent reports all static checks, 396 tests, the 79-test
focused suite, the 131-test frozen-006C suite, two staged builds, and 10/10
source/staged hashes passing
(`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:209-218`).
Those suites were not rerun during this review.

## Critical findings

None.

## High findings

**H1. The freeze validator still accepts unsubstantiated or failed mandatory
real-FreeCAD evidence.**

The validator requires only five generic keys for every JSON fixture
(`scripts/validate_object_summary_evidence.py:37-43`). Once a filename has the
expected fixture string and `status == "pass"`, it performs no fixture-specific
validation at all (`scripts/validate_object_summary_evidence.py:70-80`).
Consequently:

- `high-count-latency.json` can pass without request elapsed time, heartbeat
  samples, or maximum gap;
- `observer-callback-summary.json` can pass without callback proxy, thread,
  order, detach, or delete/recreate proof;
- response-boundary, identity, and non-mutation files can pass without their
  mandatory observations;
- `operation`, `protocol_version`, and `freecad_version` need only be present;
  null, arbitrary, or unsupported values are accepted.

The manual report path is weaker still. It checks only for five heading strings
and never requires the final result to be exactly `PASS`, never rejects
`## Final result` followed by `FAIL`, and never validates that the evidence scan
passed (`scripts/validate_object_summary_evidence.py:82-100`). The regression
test explicitly constructs five-field JSON objects plus a heading-only report
and expects freeze validation to return no errors
(`tests/test_object_summary_evidence.py:27-55`).

This contradicts the approved requirement that the parser reject absent,
unsupported, failed, or disallowed `not_reproduced` runtime proof
(`docs/execplans/issue-006d-object-summary-inspection.md:1521-1524`) and the
runbook's mandatory all-pass rule
(`docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:297-306`).
It can turn a failed or evidence-free smoke into an automated freeze pass. This
is a static gate defect, not a real-FreeCAD-only uncertainty.

Required remediation: define and enforce fixture-specific required fields and
value constraints, require the manual report's final result to be exactly
`PASS`, require the recorded evidence scan to pass, and add negative tests for
missing measurements/proofs, null or wrong runtime values, and an explicit
manual `FAIL`.

## Medium findings

**M1. Post-preparation revalidation still does not prove current object
membership or total count.**

Sizing and prefix selection finish before `_revalidate_prepared_capture()` is
called (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:271-304`).
The new final pass checks the coordinator base, active document, document
scalars, object scalars including Name, and lifecycle handles
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:423-465`).
However, it does not reacquire or otherwise validate `document.Objects`, its
total count, the native prefix, or each proxy's current document membership.
Neither `_read_document_scalars()` nor `_read_object_scalars()` supplies that
missing proof (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:518-572`).

A deterministic sizing hook can therefore remove or replace a captured object
without changing its readable scalar fields or the callback-backed lifecycle
revision, after which final revalidation can still commit the stale collection.
The approved algorithm explicitly requires a Name/proxy-membership recheck
before completion commit
(`docs/execplans/issue-006d-object-summary-inspection.md:868-869`). The added
regression changes Name on the third scalar read, but does not mutate membership
(`tests/test_object_listing_adapter_fake.py:264-280`).

The normal same-thread Qt path makes ordinary interleaving unlikely, so this
remains Medium rather than High. It is nevertheless a missing approved
fail-closed guard, not a pinned-runtime unknown.

**M2. The claimed mixed 006C/006D regression does not exercise the real
operations.**

The new test registers the same synthetic `prepared_operation` and the same
generic `_PreparedChange` under both method strings
(`tests/test_dispatcher.py:690-716`), then submits the calls sequentially and
checks only the operation name and revision count
(`tests/test_dispatcher.py:717-735`). It never invokes
`create_document_get_active_operation()` or
`create_document_list_objects_operation()`, never builds their different
document/object states, and never validates frozen 006C wire behavior while
006D shares the coordinator.

The Stop-before-commit and lifecycle-revision-conflict barriers themselves are
present (`tests/test_dispatcher.py:606-687`), and the 501-object, count-limit,
byte-limit, and repeated-100 adapter regressions are present
(`tests/test_object_listing_adapter_fake.py:283-346`). M3 is therefore improved
but not fully closed. Add one mixed test using the actual 006C and 006D
operations over one fake FreeCAD/coordinator, with concurrent submissions or a
barrier that proves terminal behavior, identity stability, and no deadlock.

## Low findings

**L1. Living project-control labels remain internally stale after the reported
rerun.**

The implementation record still marks "Remediation and final readiness rerun"
`NOT STARTED` (`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:67-68`)
while recording that rerun complete at
`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:209-220`.
Similarly, smoke readiness says `REMEDIATION VERIFICATION IN PROGRESS`
(`docs/project-control/006d-smoke-readiness-status.md:3-5`) while its automated
table and review text say full verification is complete
(`docs/project-control/006d-smoke-readiness-status.md:30-55`).

The planning status correctly says fresh re-review pending
(`docs/project-control/006d-planning-status.md:35-37`), so this is status
reconciliation rather than a false smoke-ready claim.

## Confirmed remediations

- Review 01 H1 is fixed. `select_prefix()` derives `retired_proxies` from every
  inspected candidate, including byte-omitted candidates, and excludes those
  stale mappings from the replacement state
  (`apps/freecad_addon/OpenCADBridge/identity_session.py:158-193`). Only selected
  new object IDs enter `issued_ids`
  (`apps/freecad_addon/OpenCADBridge/identity_session.py:222-234`). The Name
  round-trip regression proves the old omitted ID does not revive
  (`tests/test_object_identity.py:122-140`).
- Review 01 H2 is fixed. `slotCreatedObject` checks `is_owner_thread()` before
  reading `object_proxy.Document`
  (`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:609-619`), and the
  guarded-property regression proves zero document reads on the wrong thread
  (`tests/test_object_lifecycle.py:77-103`).
- Review 01 H3's exact JSON status and assignment defect is fixed.
  Each filename is bound to `REQUIRED_JSON_FIXTURES`, fixture mismatch is
  rejected, and status is limited to `pass` or an allowed race-specific
  `not_reproduced`
  (`scripts/validate_object_summary_evidence.py:12-36`,
  `scripts/validate_object_summary_evidence.py:53-80`). Failed, arbitrary, and
  substituted JSON cases now have regressions
  (`tests/test_object_summary_evidence.py:63-101`). H1 above identifies the
  remaining broader freeze-gate defect.
- Review 01 M1 is partially fixed. Active document, document/object scalars,
  Name, base revision, and lifecycle are now revalidated after sizing
  (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:293-304`,
  `apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:423-465`).
  Current native membership and total remain unresolved per M1 above.
- Review 01 M2 is fixed. Promotion computes the combined retained plus
  additional object-record count, fails only object capability closed on
  overflow, and raises `object_lifecycle_unavailable`
  (`apps/freecad_addon/OpenCADBridge/identity_session.py:160-185`). The cap
  regression confirms document capability remains available
  (`tests/test_object_identity.py:185-202`).
- Review 01 M3 is partially fixed. Stop/commit, lifecycle/commit, 501-index,
  count/byte-limit, final scalar revalidation, and repeated-100 tests were added.
  The real mixed-operation proof remains unresolved per M2 above.
- Review 01 L1 is fixed. Critical hash parity now includes
  `opencad_protocol/object_listing.py`
  (`tests/test_addon_packaging.py:250-276`).
- Review 01 L2's smoke-ready overstatement is removed: the planning and smoke
  controls still state that focused re-review is pending
  (`docs/project-control/006d-planning-status.md:35-37`,
  `docs/project-control/006d-smoke-readiness-status.md:47-55`). The narrower
  stale labels are recorded as L1 above.

## Confirmed implementation properties

- `document.list_objects` is the only new bridge capability. Exact present-empty
  params are validated before dispatcher submission
  (`apps/freecad_addon/OpenCADBridge/bridge_server.py:340-376`,
  `packages/protocol/opencad_protocol/object_listing.py:33-49`).
- One immutable coordinator state contains document/object lifecycle and
  identity records
  (`apps/freecad_addon/OpenCADBridge/generation_state.py:66-80`).
- Stable capture derives count and prefix from one collection acquisition per
  phase and indexes at most 500 entries
  (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:175-199`,
  `apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:229-267`).
- The object mapper reads only Name, Label, TypeId, and scalar visibility; fixed
  honesty fields and empty relationships are constructed without shape,
  property, state, or relation access
  (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:468-515`,
  `apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:549-572`).
- Largest-fitting-prefix selection is deterministic and byte-oriented
  (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:348-420`).
- Prepared completion serializes deadline, Stop, generation commit, terminal
  result storage, and signaling under the completion lock
  (`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:183-227`).
- A false `Event.wait()` result observes the lock-backed terminal outcome
  instead of overwriting committed success
  (`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:514-526`).
- Canonical preparation and socket writing use one encoder, include the newline
  in the ceiling, compare prepared bytes, and call `sendall` once
  (`apps/freecad_addon/OpenCADBridge/response_encoding.py:13-24`,
  `apps/freecad_addon/OpenCADBridge/bridge_server.py:696-725`).

## Schema verdict

The `object-summary-collection/0.1` schema is minimal, strict, and preserves the
approved serialization order. It enforces document/snapshot ownership, unique
object IDs, fixed page behavior, exact truncation arithmetic, fixed honesty
fields, empty relationships, native ordering, and `not_inspected` scope
(`packages/protocol/opencad_protocol/object_listing.py:67-172`,
`packages/protocol/opencad_protocol/object_listing.py:175-225`).

Registration adds one known inspection success type without altering generic
`ResponseEnvelope.error`
(`packages/protocol/opencad_protocol/inspection_errors.py:259-269`). The frozen
standalone `ObjectSummary` alternatives remain accepted
(`tests/test_document_list_objects_protocol.py:144-159`).

Schema verdict: pass for real-smoke preparation; it correctly remains proposed
and not frozen.

## Lifecycle and identity verdict

The stale omitted Name-mismatch revival and provisional promotion cap are
fixed. Matching still requires exact proxy, document ID, object/document epochs,
internal Name, and generation
(`apps/freecad_addon/OpenCADBridge/identity_session.py:577-610`). Delete, Name
change, document close, capability failure, and Stop remove mappings and clear
retained references through copy-on-write state replacement
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:189-236`,
`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:396-472`,
`apps/freecad_addon/OpenCADBridge/generation_state.py:177-265`).

Lifecycle and identity verdict: static identity behavior is acceptable, subject
to M1's missing final membership proof and mandatory real callback/proxy
validation.

## Prepared completion verdict

Prepared completion is sound. The completion lock covers state eligibility,
deadline/generation checks, coordinator commit, result selection, terminal
state, and event signaling
(`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:183-227`). Timeout and Stop
use the same lock-backed observe-or-transition protocol
(`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:276-305`,
`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:388-422`).

Revision conflict selects the prevalidated domain result without a state swap,
and discard/release occurs after the completion lock. No reverse
coordinator-to-completion acquisition was found. Prepared completion verdict:
pass.

## Capture and truncation verdict

The two-phase algorithm honestly compares active document, document scalars,
total count, exact native proxy prefix, object scalar fingerprints, and
lifecycle handles before sizing
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:151-269`). Binary
search selects the largest non-empty fitting prefix; empty documents alone use
zero objects, and a first-object overflow returns the typed limit error
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:348-420`).

Truncation arithmetic and the 500-object indexing bound pass static review.
Capture remains incomplete for smoke because M1 omits the approved
post-preparation native membership/total proof.

## Byte-limit verdict

The canonical encoder pins compact separators, ASCII escaping, NaN rejection,
UTF-8 bytes, and the trailing newline
(`apps/freecad_addon/OpenCADBridge/response_encoding.py:13-24`). Preparation
measures the full request-correlated envelope and commits only a fitting prefix
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:348-420`). The
writer re-encodes, rejects prepared-byte mismatch or typed oversize output
before any send, and uses one `sendall`
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:696-725`).

Exact-limit and one-byte-over writer regressions are present
(`tests/test_document_list_objects_bridge.py:403-429`). Byte-limit verdict:
pass.

## Threading and shutdown verdict

Every adapter entry asserts owner-thread execution before FreeCAD access
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:139-149`,
`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:108-115`). The H2 create
callback pre-dereference guard is fixed, and delete/change callbacks also fail
object capability closed on a wrong thread
(`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:396-442`,
`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:609-627`).

Stop clears published globals first, then stops dispatcher/server, detaches the
observer, and clears identity/coordinator state despite individual cleanup
failures (`apps/freecad_addon/OpenCADBridge/commands.py:282-309`). Static lock
ordering and shutdown verdict: pass. Callback thread identity and detach
behavior remain mandatory real-only gates.

## 006C regression verdict

`document.get_active` now prepares document/snapshot state and returns the same
typed result/error models through the shared prepared protocol
(`apps/freecad_addon/OpenCADBridge/readonly_adapter.py:185-256`). Bridge writing
reconstructs and validates the same top-level inspection envelope before
requiring prepared-byte parity
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:435-520`).

No frozen 006C wire or error regression was found statically. The implementation
agent reports the frozen 006C regression suite passing 131 tests
(`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:228-231`).
M2 means the cross-method regression is not yet a strong real-adapter proof,
but it is not an observed 006C contract failure.

## Packaging verdict

All new add-on modules are listed in `ADDON_FILES`, and the complete protocol
package is copied (`scripts/build_freecad_addon.py:14-40`). Packaging tests cover
package mode, FreeCAD entry-file mode without `__file__`, clean rebuilds,
command registration, staged imports, and source/staged parity
(`tests/test_addon_packaging.py:20-67`,
`tests/test_addon_packaging.py:70-142`,
`tests/test_addon_packaging.py:145-247`,
`tests/test_addon_packaging.py:250-276`).

No production dependency was added. Packaging verdict: pass for source/staged
smoke preparation; installed/staged parity remains a real-smoke entry gate.

## Real-FreeCAD-only risks

The following are correctly gated pinned-runtime risks, not current static code
defects:

- callback availability, exact proxy/document association, callback order,
  callback thread identity, detach behavior, duplicate-event behavior, and
  same-proxy delete/recreate separation;
- weak-reference support and real nonweak proxy release behavior;
- native `document.Objects` ordering, materialization/indexing behavior,
  auto-origin inclusion, and 500/501-object acquisition latency;
- real TypeId, ViewObject, scalar Visibility, and non-mutation behavior;
- Qt heartbeat responsiveness, exact installed payload boundary, GUI
  non-mutation observations, evidence sanitation, and final listener cleanup.

The runbook makes these mandatory failure gates
(`docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:142-230`,
`docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:232-306`).
They must not be inferred from fake tests. H1 must be fixed first so the freeze
validator can enforce the resulting evidence.

## Scope verdict

The changed surface adds no public MCP method, CAD mutation, arbitrary Python,
filesystem/process/network authority, relationship traversal, geometry access,
persistent identity store, or production dependency. Scope guards confirm the
new method is absent from the MCP server and forbidden object reads/mutations
are absent from the adapter (`tests/test_scope_guards.py:24-65`).

The coordinator, dispatcher, combined lifecycle observer, canonical encoder,
packaging, ADR, evidence, and project-control changes are within the approved
006D architecture. Scope verdict: pass.

## Recommendation

FIX BEFORE REAL GUI SMOKE
