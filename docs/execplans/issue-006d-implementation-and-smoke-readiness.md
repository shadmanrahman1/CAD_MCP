# Issue 006D Implementation And Smoke Readiness

## Purpose

Track implementation, verification, independent review, and real-FreeCAD smoke
readiness for the internal read-only `document.list_objects` bridge method.

Status: READY TO FREEZE 006D

## Frozen baseline

- Branch: `feat/006d-object-summary-inspection`
- Baseline commit: `62f66e36cab820837be29adce0e11d6a5293f8c4`
- Baseline tag: `active-document-inspection-v0.4.0`
- Frozen predecessors: 006A main-thread dispatcher, 006B read-only schemas,
  and 006C active-document inspection.
- Approved planning artifacts remain uncommitted and preserved.

Status: COMPLETE

## Approved architecture

- One new internal method: `document.list_objects`.
- One immutable bridge-generation state coordinated through a single
  copy-on-write coordinator.
- Prepared GUI results become caller-visible only when completion state and
  generation state commit together.
- Domain outcomes use top-level `InspectionResultEnvelope`; infrastructure
  outcomes retain `ResponseEnvelope`.
- Canonical UTF-8 JSON-line encoding is shared by byte-limit calculation and
  socket writes.
- Object listing uses bounded two-phase capture, document-native ordering,
  deterministic prefix truncation, and no relationship/property/shape reads.

Status: COMPLETE

## Scope and non-goals

In scope: strict request and collection schemas, object/document identity,
combined lifecycle observation, prepared dispatch, bounded read-only adapter,
bridge routing, packaging, automated tests, ADR, pending evidence, and a real
smoke runbook.

Out of scope: public MCP tools, mutation, object properties, shape inspection,
relationship traversal, cursor pagination, installed add-on replacement,
FreeCAD launch, real evidence fabrication, commit, tag, and milestone freeze.

Status: COMPLETE

## Implementation work packages

| Work package | Status |
| --- | --- |
| Repository and frozen-contract reconnaissance | COMPLETE |
| Protocol request and collection schemas | COMPLETE |
| Canonical response encoder | COMPLETE |
| Generation coordinator and lifecycle migration | COMPLETE |
| Document and object identity preparation | COMPLETE |
| Prepared dispatcher completion | COMPLETE |
| Active-document prepared-path migration | COMPLETE |
| Object-listing adapter | COMPLETE |
| Bridge routing and bounded writer | COMPLETE |
| Start/Stop wiring and observer binding | COMPLETE |
| Staged packaging and parity | COMPLETE |
| ADR, scope guards, evidence validator, and runbook | COMPLETE |
| Full automated verification | COMPLETE |
| Independent implementation review | COMPLETE |
| Remediation and final readiness rerun | COMPLETE |

## File inventory

Expected production additions:

- `packages/protocol/opencad_protocol/object_listing.py`
- `apps/freecad_addon/OpenCADBridge/generation_state.py`
- `apps/freecad_addon/OpenCADBridge/response_encoding.py`
- `apps/freecad_addon/OpenCADBridge/object_listing_adapter.py`

Expected focused test additions:

- `tests/test_document_list_objects_protocol.py`
- `tests/test_object_identity.py`
- `tests/test_object_lifecycle.py`
- `tests/test_object_listing_adapter_fake.py`
- `tests/test_document_list_objects_bridge.py`
- `tests/test_object_summary_evidence.py`

Expected documentation additions:

- `docs/adr/ADR-0003-prepared-inspection-generation-state.md`
- `docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md`
- `docs/project-control/006d-smoke-readiness-status.md`

Status: COMPLETE

## Schema implementation status

Implemented strict present-empty request validation and the proposed
`object-summary-collection/0.1` model without narrowing frozen standalone
schemas.

Status: COMPLETE

## Coordinator and lifecycle status

One immutable copy-on-write generation state now owns document/object lifecycle
and identity records. Object lifecycle failure remains method-specific.

Status: COMPLETE

## Identity implementation status

Document, object, snapshot, and session IDs use the frozen opaque grammar.
Object mappings are stable across Label changes and rotate across internal Name,
delete/recreate, document close, and generation restart boundaries.

Status: COMPLETE

## Prepared dispatch status

Timeout, Stop, prepared commit, result storage, and event signaling serialize
through the completion lock. The only nested lock is completion to coordinator.
006C active-document success uses the same prepared path.

Status: COMPLETE

## Adapter status

The adapter performs two-phase capture with at most two attempts, two
`document.Objects` acquisitions per attempt, at most 500 indexed object probes,
and no shape/property/status/relationship traversal.

Status: COMPLETE

## Byte-limit status

One canonical encoder is used for preparation and writing. Tests cover encoder
parity, deterministic byte truncation, exact 65,536-byte success, and zero
writes for a typed one-byte-oversize result.

Status: COMPLETE

## Bridge integration status

The internal method is authenticated, strict, dispatcher-only, and returns
typed top-level domain envelopes. Invalid params are rejected before dispatch.

Status: COMPLETE

## Packaging status

All new modules are listed for staged packaging. Fresh-process loader tests,
two consecutive builds, and source/staged SHA-256 parity pass.

Status: COMPLETE

## Test matrix

| Area | Planned coverage | Status |
| --- | --- | --- |
| Protocol | strict params, exact fields/order, nested restrictions | COMPLETE |
| Identity | stable IDs, fresh snapshots, close/recreate, restart | COMPLETE |
| Lifecycle | observer ordering, ambiguity, capability fail-closed | COMPLETE |
| Dispatch | timeout/Stop/commit races and old-generation isolation | COMPLETE |
| Adapter | two-phase capture, instability, forbidden reads, truncation | COMPLETE |
| Bridge | envelopes, byte ceiling, one-buffer write, pre-dispatch rejects | COMPLETE |
| Packaging | staged imports, loader mode, source/staged parity | COMPLETE |
| Regression | focused 006C and full suite | COMPLETE |
| Evidence | pending markers and freeze-blocking validation | COMPLETE |

## Independent review log

Review 01:

- File:
  `docs/reviews/006d-object-summary-inspection-code-review-01.md`
- Recommendation: `FIX BEFORE REAL GUI SMOKE`.
- Critical findings: none.
- High findings: three.
- Medium findings: three.
- Low findings: two.

Review 02:

- File:
  `docs/reviews/006d-object-summary-inspection-code-review-02.md`
- Recommendation: `FIX BEFORE REAL GUI SMOKE`.
- Critical findings: none.
- High findings: one.
- Medium findings: two.
- Low findings: one.

Review 03:

- File:
  `docs/reviews/006d-object-summary-inspection-code-review-03.md`
- Recommendation: `FIX BEFORE REAL GUI SMOKE`.
- Critical findings: none.
- High findings: one evidence-validator bypass.
- Medium findings: none.
- Low findings: one reviewer-environment-only Pyright reproducibility note.

Review 04:

- File:
  `docs/reviews/006d-object-summary-inspection-code-review-04.md`
- Recommendation: `READY FOR REAL GUI SMOKE`.
- Critical findings: none.
- High findings: none.
- Medium findings: none.
- Low findings: none.

Review 05:

- File:
  `docs/reviews/006d-object-summary-inspection-code-review-05.md`
- Recommendation: `FIX BEFORE REAL GUI SMOKE`.
- Critical findings: none.
- High findings: none.
- Medium findings: one packaging scan-entry classification defect.
- Low findings: one recursion-boundary issue covered by the same remediation.

Review 06:

- File:
  `docs/reviews/006d-object-summary-inspection-code-review-06.md`
- Recommendation: `FIX BEFORE REAL GUI SMOKE`.
- Critical findings: none.
- High findings: none.
- Medium findings: one missing resolved-target alias regression.
- Low findings: none.

Review 07:

- File:
  `docs/reviews/006d-object-summary-inspection-code-review-07.md`
- Recommendation: `READY FOR REAL GUI SMOKE`.
- Critical findings: none.
- High findings: none.
- Medium findings: none.
- Low findings: none.

Status: COMPLETE

## Finding remediation log

- H1: fixed stale object-ID revival after an omitted internal-Name mismatch.
  The successful replacement state retires every observed stale mapping,
  including byte-omitted candidates, without issuing the omitted candidate ID.
- H2: fixed wrong-thread create callbacks reading `object_proxy.Document`
  before the owner-thread guard. The callback now fails object capability
  closed before any proxy dereference.
- H3: fixed freeze evidence accepting failed/arbitrary statuses or fixture
  substitution. Every file is bound to one fixture and accepts only `pass` or
  an approved race-specific `not_reproduced`.
- M1: added final active-document, scalar, lifecycle, and object-fingerprint
  revalidation after sizing and before prepared completion.
- M2: added the combined lifecycle-record cap to provisional promotion with
  object-only fail-closed behavior.
- M3: added Stop-versus-commit, lifecycle-revision-versus-commit, mixed
  006C/006D, 501-object bound, count/byte failure, final-revalidation, and
  repeated-100 regressions.
- L1: source/staged SHA-256 parity now includes the new protocol module.
- L2: coverage status remains in progress until the post-remediation full
  verification and focused re-review pass.
- Review 02 H1: strengthened the freeze validator from generic status/heading
  checks to fixture-specific runtime measurements, exact supported runtime
  values, cross-file non-mutation correlation, exact manual PASS, evidence
  scan, listener cleanup, observer detach, and Report View checks.
- Review 02 M1: final post-sizing validation now rechecks total count from the
  current phase-two collection and proves each proxy is still a current
  document member by exact Name lookup and document ownership.
- Review 02 M2: replaced the synthetic mixed-method regression with concurrent
  submissions through the real 006C and 006D adapter operation factories,
  validating shared document/session identity, unique snapshots, stable object
  identity, terminal completion, and no deadlock.
- Review 02 L1: reconciled living status labels with the active second
  remediation and re-review cycle.
- Review 03 H1: exact manual result labels must now occur once with their one
  accepted value; duplicate or contradictory PASS/FAIL lines fail validation.
  The complete supported before/after non-mutation observation maps must match
  exactly, and unexpected observation keys are rejected.
- Review 03 L1: repository-local `uv run pyright` remains reproducible in the
  implementation environment and passes with zero errors or warnings.
- Review 05 M1/L1: the packaging guard now classifies case/separator and
  prefix/suffix variants at the actual top-level scan-entry boundary, uses
  lexical entry identity so links/junction aliases cannot hide behind the
  intended target, rejects the invalid nested add-on layout, and ignores
  unrelated nested assets. Detection still occurs before deleting the intended
  output.
- Review 06 M1: added a deterministic resolved-target alias regression using
  two distinct lexical scan entries with the same simulated resolved target.
  The backup entry is rejected and the intended output remains untouched.

Focused remediation tests: PASS, 54 tests.

Second-remediation narrow suite: PASS, 43 tests.

Second-remediation final verification:

- Static checks: PASS.
- Full suite: PASS, 400 tests in 79.92 seconds.
- Focused 006D plus shared dispatcher/packaging: PASS, 83 tests in 15.20
  seconds.
- Frozen 006C plus shared regression surface: PASS, 181 tests in 46.23
  seconds.
- Staged build: PASS twice.
- Critical source/staged parity: PASS, ten of ten files.
- Pending evidence preparation mode: PASS.
- Freeze evidence mode: expected failure on all 17 pending artifacts.

Third-remediation final verification:

- Focused evidence-validator suite: PASS, seven tests.
- Static checks: PASS, including Pyright with zero errors or warnings.
- Full suite: PASS, 401 tests in 82.42 seconds.
- Focused 006D plus shared dispatcher/packaging: PASS, 84 tests in 14.93
  seconds.
- Pending evidence preparation mode: PASS.
- Freeze evidence mode: expected failure on all 17 pending artifacts.

Packaging-guard remediation verification:

- Packaging/loader suite: PASS, ten tests.
- Static checks: PASS, including Pyright with zero errors or warnings.
- Full suite: PASS, 407 tests in 81.90 seconds.
- Focused 006D plus shared dispatcher/packaging: PASS, 90 tests in 15.46
  seconds.
- Frozen 006C plus shared regression surface: PASS, 187 tests in 46.20
  seconds.
- Staged build: PASS twice.
- Critical source/staged parity: PASS, ten of ten files.
- Pending evidence preparation mode: PASS.

Alias-regression remediation verification:

- Packaging/loader suite: PASS, eleven tests.
- Static checks: PASS, including Pyright with zero errors or warnings.
- Full suite: PASS, 408 tests in 80.93 seconds.
- Focused 006D plus shared dispatcher/packaging: PASS, 91 tests in 14.74
  seconds.
- Frozen 006C plus shared regression surface: PASS, 188 tests in 46.46
  seconds.
- Staged build: PASS twice.
- Critical source/staged parity: PASS, ten of ten files.
- Pending evidence preparation mode: PASS.

Post-Review-07 final verification:

- `git diff --check`: PASS with expected LF/CRLF conversion warnings only.
- Ruff check: PASS.
- Ruff format check: PASS, 65 files already formatted.
- Pyright: PASS, zero errors or warnings.
- Full suite: PASS, 408 tests in 80.70 seconds.
- Focused 006D plus shared dispatcher/packaging: PASS, 91 tests in 17.83
  seconds.
- Frozen 006C plus shared regression surface: PASS, 188 tests in 43.43
  seconds.
- Packaging/loader suite: PASS, eleven tests in 2.32 seconds.
- Staged build: PASS twice at
  `dist/freecad-addon/OpenCADBridge`.
- Critical source/staged parity: PASS, ten of ten files.
- Pending evidence preparation mode: PASS.
- Freeze evidence mode: expected failure on all 17 pending artifacts.

Post-remediation verification:

- Static checks: PASS.
- Full suite: PASS, 396 tests in 79.45 seconds.
- Focused 006D plus shared dispatcher/packaging: PASS, 79 tests in 15.21
  seconds.
- Frozen 006C regression: PASS, 131 tests in 16.07 seconds.
- Staged build: PASS twice after remediation.
- Critical source/staged parity: PASS, ten of ten files including the new
  protocol schema.

Status: COMPLETE

## Automated verification log

- `uv run ruff check .`: PASS.
- `uv run ruff format --check .`: PASS after applying the formatter.
- `uv run pyright`: PASS, zero errors or warnings.
- Initial `uv run pytest`: PASS, 386 tests in 78.55 seconds.
- Post-remediation `uv run pytest`: PASS, 396 tests in 79.45 seconds.
- Post-remediation focused 006D/shared suite: PASS, 79 tests in 15.21 seconds.
- Post-remediation frozen 006C regression suite: PASS, 131 tests in 16.07
  seconds.
- Second-remediation `uv run pytest`: PASS, 400 tests in 79.92 seconds.
- Second-remediation focused 006D/shared suite: PASS, 83 tests in 15.20
  seconds.
- Second-remediation frozen 006C/shared suite: PASS, 181 tests in 46.23
  seconds.
- Third-remediation `uv run pytest`: PASS, 401 tests in 82.42 seconds.
- Third-remediation focused 006D/shared suite: PASS, 84 tests in 14.93
  seconds.
- Staged add-on build: PASS twice.
- Fresh-process staged loader coverage: PASS.
- Critical source/staged SHA-256 parity: PASS, ten of ten files.
- `git diff --check`: PASS with expected line-ending warnings only.

Status: COMPLETE

## Work-artifact reconciliation

The five approved untracked 006D planning artifacts were present at preflight.
No tracked baseline changes were present before implementation began.

Status: COMPLETE

## Real-only risk register

- FreeCAD document/object proxy weak-reference behavior.
- Combined observer callback names and callback ordering in FreeCAD 1.1.1.
- Exact GUI-thread behavior under active-document switches and deletion races.
- Qt heartbeat and request latency at the 500-object and 65,536-byte boundary.
- Modified-state and non-mutation observability in the supported GUI runtime.

Status: COMPLETE

## Real FreeCAD execution status

- Real FreeCAD smoke: PASS
- Installed add-on replacement: COMPLETE
- Runtime evidence replacement: COMPLETE
- Final runtime review: COMPLETE, REVIEW 09 READY TO FREEZE 006D
- Milestone freeze: COMPLETE
- Commit/tag: NOT STARTED

The authorized real-runtime gate began on 2026-07-28 from the independently
reviewed `READY FOR REAL GUI SMOKE` state. The proposed schema and milestone
are frozen for v0.5.0. Commit and tag remain pending final verification.

Post-Review-08 remediation verification:

- Ruff check: PASS.
- Ruff format check: PASS, 65 files.
- Pyright: PASS, 0 errors, 0 warnings, 0 informations.
- Full pytest: PASS, 410 tests in 82.01 seconds.
- Focused 006D/shared: PASS, 125 tests in 20.56 seconds.
- Frozen 006C/shared: PASS, 188 tests in 20.11 seconds.
- Packaging/loader: PASS, 11 tests in 1.22 seconds.
- Evidence plus packaging focused gate: PASS, 20 tests.
- Strict evidence validator: PASS.
- Context-aware sanitation scan: PASS, 17 artifacts.
- Staged add-on build: PASS twice.
- Critical source/staged parity: PASS, 11 of 11.
- Installed/staged parity: PASS, 29 files.
- FreeCAD processes and port 8765 listeners after cleanup: zero.

## Smoke-readiness checklist

| Gate | Status |
| --- | --- |
| Approved plan and focused plan review | COMPLETE |
| Implementation and regression tests | COMPLETE |
| Full automated verification | COMPLETE |
| Staged build twice and source parity | COMPLETE |
| Independent review recommendation | COMPLETE |
| Pending evidence and runbook prepared | COMPLETE |
| Installed add-on replaced | COMPLETE, 29-file installed/staged parity |
| Real FreeCAD smoke | PASS |
| Runtime evidence validator and sanitation | PASS, 17 artifacts |
| Final runtime review | COMPLETE, REVIEW 09 READY TO FREEZE 006D |
| Schema and milestone documentation | FROZEN FOR v0.5.0 |
| Commit, tag, and freeze | NOT STARTED |

## Stop conditions

Do not commit or tag while final verification is pending. Any frozen-schema
conflict, failed real evidence invariant, or unresolved Critical/High review
finding blocks release.

Status: COMPLETE

## Final readiness decision

Decision: READY TO FREEZE 006D

The final complete smoke passed. Review 08 findings were remediated. Runtime
Review 09 found no remaining finding and recommended exactly
`READY TO FREEZE 006D`.
