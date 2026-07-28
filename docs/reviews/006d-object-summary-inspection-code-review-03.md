# 006D Object Summary Inspection Code Review 03

## Findings

### Critical

None.

### High

**H1. The freeze validator can accept failed/contradictory manual results and
does not prove that the recorded non-mutation observations match.**

This is a mandatory static-gate defect, not a real-FreeCAD-only risk.

The manual-report validator uses independent unanchored searches for the
presence of one exact `PASS` line for each result
(`scripts/validate_object_summary_evidence.py:518-526`). It does not require
each result label to occur exactly once and does not reject a contradictory
`Final result: FAIL`, `Evidence scan result: FAIL`, listener cleanup failure,
or observer-detach failure elsewhere in the same report. A report containing
both `Final result: FAIL` and `Final result: PASS` therefore satisfies the
current check. The tests replace PASS with FAIL, but do not cover a retained
FAIL plus an appended PASS
(`tests/test_object_summary_evidence.py:356-373`). This does not meet the
approved requirement to reject mandatory runtime proof that is failed
(`docs/execplans/issue-006d-object-summary-inspection.md:1521-1522`) or the
runbook's exact all-PASS rule
(`docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:311-314`).

The fixture-specific non-mutation checks require observations to be present,
plus asserted summary flags
(`scripts/validate_object_summary_evidence.py:387-405`), but the cross-file
validator compares only `comparison_id`
(`scripts/validate_object_summary_evidence.py:441-452`). Different before and
after observation values can pass if the after file asserts
`all_observable_unchanged=true`, `mutation_detected=false`, and an empty
differences list. The corresponding regression checks only a comparison-ID
mismatch (`tests/test_object_summary_evidence.py:347-353`). Thus the freeze
gate does not independently prove the runbook's required before/after
non-mutation comparison.

Required correction before real GUI smoke: parse each required manual result
as one unambiguous exact value and reject any missing, duplicate,
contradictory, or non-PASS value; compare the complete supported before/after
observation maps and require exact equality, with negative regressions for
both bypasses.

### Medium

None.

### Low

**L1. The reported Pyright result could not be reproduced in this review
environment.**

The repository-local `uv` invocation was blocked before tool execution by
access denial to `F:\DevCache\uv`. Direct `.venv` Pyright invocation then
reported 16 unresolved imports, including `pytest`, `pydantic`, and
`mcp.server.fastmcp`; this is consistent with an environment/interpreter
resolution problem rather than a 006D type defect. Ruff check and format
passed directly, and the full 400-test suite passed. The reported zero-error
Pyright result remains unaudited here, not contradicted by a source-specific
diagnostic.

## Verified remediation and implementation properties

- **Byte-omitted stale Name mappings cannot revive.** Preparation marks a
  current proxy/epoch mapping with a mismatched Name for retirement
  (`apps/freecad_addon/OpenCADBridge/identity_session.py:451-456`), and prefix
  selection removes entries for all `retired_proxies`, including objects
  omitted by byte truncation
  (`apps/freecad_addon/OpenCADBridge/identity_session.py:158-193`). The
  Name-round-trip regression verifies that the original ID is not reused
  (`tests/test_object_identity.py:122-140`).

- **Callbacks guard thread ownership before proxy dereference.** The create
  callback checks `is_owner_thread()` before reading `object_proxy.Document`
  (`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:609-617`).
  Delete and change enter tracker methods whose first meaningful action is the
  thread check, before record proxy dereference
  (`apps/freecad_addon/OpenCADBridge/document_lifecycle.py:396-407`,
  `apps/freecad_addon/OpenCADBridge/document_lifecycle.py:439-450`). The
  guarded-property regression proves zero wrong-thread Document reads
  (`tests/test_object_lifecycle.py:77-103`).

- **Post-preparation validation proves current membership and count without a
  third `Objects` acquisition.** It validates the second acquired native
  collection's current length against the captured total and checks each proxy
  through exact `object_proxy.Document` and
  `document.getObject(internal_name)` membership
  (`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:425-480`,
  `apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:483-496`).
  Stable attempts acquire `document.Objects` only at lines 181 and 234; the
  membership-change regression confirms retry behavior and four acquisitions
  across two attempts
  (`tests/test_object_listing_adapter_fake.py:293-331`).

- **The lifecycle-record cap is enforced.** Provisional promotion checks the
  combined retained and additional object lifecycle record count before
  constructing the next state and fails object capability closed on overflow
  (`apps/freecad_addon/OpenCADBridge/identity_session.py:160-185`). The cap
  regression exercises this path
  (`tests/test_object_identity.py:185-202`).

- **The mixed 006C/006D test uses the actual factories.** It binds
  `create_document_get_active_operation` and
  `create_document_list_objects_operation` to one real session/coordinator
  (`tests/test_dispatcher.py:747-770`), submits both registered methods, and
  validates shared document/session identity
  (`tests/test_dispatcher.py:772-800`).

- **Hash parity covers every critical new module and the protocol object
  listing.** Nine critical add-on modules, including the coordinator, listing
  adapter, and encoder, are hashed source-to-stage
  (`tests/test_addon_packaging.py:250-269`), and
  `opencad_protocol/object_listing.py` is separately hashed
  (`tests/test_addon_packaging.py:271-276`).

- **Fixture-specific evidence contracts and supported runtime values are
  otherwise enforced.** The validator binds every filename to its fixture,
  requires exact operation/protocol/FreeCAD values, rejects invalid statuses,
  and dispatches fixture-specific validation
  (`scripts/validate_object_summary_evidence.py:455-496`). It contains concrete
  environment, identity, concurrency, boundary, latency, callback, and
  non-mutation requirements
  (`scripts/validate_object_summary_evidence.py:168-407`). The defect in H1
  prevents an overall evidence-gate pass verdict.

## Area verdicts

### Schema and wire compatibility

Pass. `DocumentListObjectsRequest` accepts only an exact empty mapping
(`packages/protocol/opencad_protocol/object_listing.py:38-49`), while the
bridge requires the raw params member before dispatcher access
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:340-357`). The proposed
collection strictly validates ownership, fixed honesty fields, unique IDs,
page/truncation arithmetic, native ordering, and relationship scope
(`packages/protocol/opencad_protocol/object_listing.py:67-172`). Registration
adds only the new known result schema
(`packages/protocol/opencad_protocol/inspection_errors.py:259-268`);
frozen standalone 006C and 006B result shapes are not narrowed.

### Lifecycle and identity

Static pass. One coordinator owns the immutable document/object lifecycle and
identity state (`apps/freecad_addon/OpenCADBridge/generation_state.py:67-85`).
Exact proxy, document ID, object/document epochs, Name, and generation are
required for reuse
(`apps/freecad_addon/OpenCADBridge/identity_session.py:577-610`). Name change,
delete, document close, capability failure, and Stop retire mappings and clear
retained references. Real callback ordering, proxy reuse, and nonweak-reference
behavior remain mandatory real-only gates.

### Prepared completion

Pass. The completion lock serializes terminal-state eligibility, deadline and
generation checks, coordinator commit, result selection, state storage, and
signaling
(`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:183-227`). Timeout and
Stop use the same lock-backed observe/transition path
(`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:276-305`,
`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:388-422`).
Coordinator commit validates exact active base state and revision
(`apps/freecad_addon/OpenCADBridge/generation_state.py:228-243`).
No late timed-out, stopped, or revision-conflicted prepared state can publish
new IDs.

### Capture and truncation

Pass. All FreeCAD access begins after owner-thread assertions
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:139-149`).
Each attempt performs two bounded native collection captures, indexes no more
than 500 objects, compares exact proxies and safe scalars, and performs the
post-sizing count/membership/lifecycle validation
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:151-310`).
Binary search selects the maximal non-empty native-order prefix that fits;
empty documents alone return an empty success, and a non-empty response whose
first object cannot fit returns the typed size-limit error
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:350-422`).

### Canonical byte ceiling

Pass. Preparation and writing share compact, ASCII-safe, NaN-rejecting UTF-8
JSON plus one newline
(`apps/freecad_addon/OpenCADBridge/response_encoding.py:13-24`). The
65,536-byte ceiling therefore includes the newline. The writer requires exact
prepared-byte parity, performs the bound check before transport, and makes one
`sendall` call
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:696-725`).

### Threading and shutdown

Static pass. FreeCAD reads are GUI-thread-only; callback wrong-thread paths
fail object capability without proxy access. Stop unpublishes generation
globals before attempting every dispatcher, server, observer, and identity
cleanup independently
(`apps/freecad_addon/OpenCADBridge/commands.py:282-315`). Callback thread
identity, detach, and post-detach isolation still require real FreeCAD proof.

### 006C regression

Pass. `document.get_active` uses the shared prepared-state completion without a
wire-model change, and the actual-factory mixed regression passes. The full
runtime-free suite includes all frozen 006C tests and passed 400/400. No 006C
schema, error-envelope, exact-params, lifecycle, or shutdown regression was
found.

### Packaging

Pass. All new add-on modules are present in `ADDON_FILES`, and the entire
protocol package is staged
(`scripts/build_freecad_addon.py:14-40`). The full test run exercised clean
temporary staging, loader isolation, and 10/10 critical hash parity. I did not
rerun the reported two repository `dist` builds because this review was
required to create only its review file.

### Evidence gate

Fail before smoke because of H1. In the current pending templates,
`--allow-pending` passed and freeze mode rejected all 17 pending artifacts,
matching the report. Fixture/value validation is materially stronger than
review 02, but contradictory manual outcomes and unequal before/after
observations can still pass freeze validation.

### Non-mutation and scope

Static scope pass. The changed production surface adds only the internal
read-only bridge method and generation/lifecycle infrastructure. No public MCP
tool, CAD mutation, arbitrary Python, geometry/property traversal,
filesystem/process/network authority, persistence, or production dependency
was added. Actual GUI non-mutation remains a real-only gate and must be backed
by corrected evidence validation.

## Verification audit

- Baseline and branch matched the requested
  `62f66e36cab820837be29adce0e11d6a5293f8c4` review scope.
- Direct Ruff check passed.
- Direct Ruff format check passed: 65 files formatted.
- Full pytest passed: 400 tests.
- The reported 83-test focused and 181-test frozen/shared slices were not
  separately rerun; the passing full suite contains both sets.
- The packaging test in the full suite rebuilt a temporary staged add-on and
  passed all critical source/staged hashes, including the protocol object
  listing.
- Pending evidence validation passed; freeze validation emitted exactly 17
  pending errors.
- Pyright was not reproducible for the environment reason recorded in L1.

## Real-FreeCAD-only gates

These are risks to validate in the pinned runtime, not static defects found in
this review:

- exact create/change/delete/document-close callback availability, order,
  proxy/document association, GUI-thread execution, duplicate handling,
  detach, and delete/close/recreate retirement;
- weak/nonweak proxy support and strong-reference release;
- native `document.Objects` order, materialization/index behavior,
  auto-origin membership, and exact two-acquisition behavior;
- real `Name`, `Label`, `TypeId`, `ViewObject.Visibility`, and GUI modified
  state behavior;
- 500/501-object latency, heartbeat responsiveness, installed/staged parity,
  exact wire-boundary behavior, non-mutation, sanitation, listener cleanup,
  observer detach, and process cleanup.

FIX BEFORE REAL GUI SMOKE
