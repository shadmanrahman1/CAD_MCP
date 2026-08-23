# 006G targeted object property inspection — code review 02

## Scope and disposition

This is a fresh focused re-review of the Code Review 01 remediation. I read
Code Review 01 in full and inspected the remediated capture script, strict
evidence validator, production bridge/public size-enforcement paths, negative
evidence tests, public inspection tests, runtime bootstrap, and controller. I
did not run FreeCAD and did not modify production code or tests.

The two Code Review 01 HIGH findings are substantively resolved. The evidence
now retains per-call object, snapshot, request-correlation, and latency
observations; the validator independently derives stability, freshness,
correlation, latency summaries, and bounded completion. The bridge probe calls
the production `_BridgeRequestHandler._write_response` path at exact and
adjacent sizes, while the public probe calls the same production encoding and
limit predicate used by `enforce_result_size`; the validator independently
constructs and hashes both 65,536-byte and 65,537-byte inputs. No prior verdict
literal remains in place of the reviewed sequential/concurrent/boundary
observations.

The native matrix is also exact: Box, Cylinder, and Pad are checked for ordered
property IDs, typed values, exact scalars, canonical units/displays,
source/confidence/editability, completeness, omissions, and capability
metadata. Body, Sketch, and Group are checked as exact metadata-only empty
results. The public discovery/capability/availability projection, public Box
projection and object correlation, success/error envelopes, unsupported error
code, and doctor capability are validated. The negative regressions exercise
identity change, snapshot reuse, response mismatch, deadline overrun, both byte
boundaries, native property/value/order/type/capability defects, metadata-only
leakage, public compatibility/availability/object/error defects, and absent
doctor capability.

Two new harness defects nevertheless prevent the current revision from being
safe to run as the release smoke.

## Prior finding dispositions

### Code Review 01 HIGH — observation and byte-boundary evidence

**Resolved.**

- `scripts/capture_006g_targeted_inspection.py:254-294` records the requested
  request ID, response-correlated request ID, returned object ID, returned
  snapshot ID, and measured latency for all 100 sequential and 12 concurrent
  calls.
- `scripts/validate_targeted_object_inspection_evidence.py:425-502` derives
  object stability, exact request correlation, snapshot freshness, latency
  summaries, and the two-second concurrent deadline from those observations.
- `scripts/capture_006g_targeted_inspection.py:144-199` probes the production
  bridge writer and public structured-result encoder/predicate at the exact and
  adjacent byte limits.
- `scripts/validate_targeted_object_inspection_evidence.py:166-220,506-521`
  independently reconstructs the canonical bytes, hashes, exact lengths, and
  expected accepted/rejected outcomes.
- `tests/test_targeted_object_inspection_evidence.py:296-377` includes focused
  production-probe equality and negative derivation tests.

### Code Review 01 HIGH — exact native/public semantic evidence

**Resolved.**

- `scripts/capture_006g_targeted_inspection.py:238-252,378-465` preserves the
  complete bounded native result matrix, public capability projection, public
  success/error payloads, and doctor capability.
- `scripts/validate_targeted_object_inspection_evidence.py:43-150,290-420`
  fixes and checks exact Box/Cylinder/Pad semantics and exact metadata-only
  Body/Sketch/Group semantics.
- `scripts/validate_targeted_object_inspection_evidence.py:524-645` checks
  public availability/compatibility, object correlation, exact Box projection,
  result/error correlation, exact unsupported contract, and doctor capability.
- `tests/test_targeted_object_inspection_evidence.py:380-500` supplies the
  requested table-driven semantic and public/doctor negative regressions.

## New findings

### HIGH — empty-document evidence uses a nonexistent protocol attribute

Locations:

- `scripts/capture_006g_targeted_inspection.py:414`
- `packages/protocol/opencad_protocol/object_listing.py:52-60`
- `pyproject.toml:76-78`

Failure mode:

The capture emits `empty_listing.value.total_count == 0`, but
`ObjectSummaryCollection` defines `total_object_count`, not `total_count`.
After the real runtime calls complete, artifact assembly will raise
`AttributeError`; the capture cannot complete or produce strict evidence.

The normal `uv run pyright` gate does not detect this because its configured
include set is only `apps`, `packages`, and `tests`. An explicit Pyright run on
the reviewed capture script reports this defect (plus five connection-status
narrowing errors), even though the configured repository Pyright command
reports zero findings.

Required fix and regression:

- Use `empty_listing.value.total_object_count`.
- Narrow the handshake result explicitly to `ConnectedConnectionStatus` rather
  than relying on `hasattr`.
- Add the runtime/evidence Python scripts to a type-checking gate, or add a
  capture-orchestration fake test that reaches artifact construction and proves
  the empty-document field is read from the real protocol model.

### MEDIUM — sequential latency summary is not derived from the persisted observations

Locations:

- `scripts/capture_006g_targeted_inspection.py:254-272`
- `scripts/capture_006g_targeted_inspection.py:432-436`
- `scripts/validate_targeted_object_inspection_evidence.py:490-502`

Failure mode:

Each persisted sequential observation rounds its latency to three decimals,
but the summary is computed from the unrounded `sequential_latencies` list.
The validator correctly recomputes the summary from the persisted rounded
observations. With 100 observations, rounding the two raw middle values after
their median can differ from taking the median after individually rounding
them. A valid real run can therefore fail strict validation nondeterministically.
The concurrent path already summarizes its persisted values correctly.

Required fix and regression:

- Compute the sequential summary from
  `[item["latency_ms"] for item in sequential_observations]`.
- Add a regression using two middle values whose median changes under the
  current double-rounding order, and assert that emitted evidence validates
  from the exact recorded values.

## Gate evidence

- The reported post-remediation repository gate is Ruff PASS, format PASS,
  configured Pyright PASS, Bandit PASS, pip-audit PASS with the documented local
  package skip, 758 full tests PASS, matching two-build add-on/wheel/sdist/bundle
  sets, and pending evidence validation PASS.
- This review independently ran focused Ruff and format checks: PASS.
- Focused evidence/public tests: 32 passed with the preserved pytest cache
  permission warning.
- Configured full Pyright: 0 errors. Explicit Pyright on the capture script: 6
  errors, including the runtime-fatal `total_count` access described above.
- `git diff --check`: PASS; only line-ending conversion warnings were emitted.
- No new secret exposure, arbitrary-property access, mutation, non-loopback
  listener, unsafe recursive cleanup target, or unrelated production-scope
  expansion was found in this focused review.

The prior HIGH evidence-chain issues are closed, but the runtime-fatal field
access and the evidence-summary inconsistency must be remediated and retested
before FreeCAD is started.

FIX BEFORE REAL GUI SMOKE
