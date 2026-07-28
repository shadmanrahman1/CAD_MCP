# 006D Object Summary Inspection Runtime Review 08

## Critical

None.

## High

### H1. The repository's release-evidence test fails against the completed evidence

`tests/test_object_summary_evidence.py:239-246` still asserts that the
repository evidence is pending and that strict freeze validation must return
errors. The evidence has now been replaced with `status="pass"` artifacts, so
the assertion is false.

Fresh verification:

```text
uv run pytest tests/test_object_summary_evidence.py tests/test_addon_packaging.py -q
1 failed, 17 passed
```

The failure is:

```text
test_prepared_pending_evidence_is_complete_but_blocks_freeze
assert freeze_errors
E assert []
```

This violates the approved Definition of Done requirement that all automated
and staged checks pass
(`docs/execplans/issue-006d-object-summary-inspection.md:1759-1767`).
The pending-template behavior should be tested with temporary pending
fixtures, while the checked-in evidence should have a separate strict-pass
test. The full automated gate must then be rerun.

### H2. The 500/501 heartbeat evidence cannot be independently recomputed

The approved plan requires the 2.0-second deadline, a 50 ms Qt heartbeat,
heartbeat samples covering each request, the maximum gap, and explicit
pass/fail evidence
(`docs/execplans/issue-006d-object-summary-inspection.md:1437-1447`,
`:1506-1514`). Missing high-count samples are explicitly a smoke failure.

`tests/evidence/object-summary-inspection/high-count-latency.json:7-19`
records elapsed times, one aggregate maximum, a sample count, total/returned
counts, and truncation booleans. It does not record:

- the configured 2.0-second deadline;
- the configured 50 ms heartbeat interval;
- the monotonic inter-tick samples, or per-request sample partitions;
- a recomputable per-request maximum gap.

The only recorded maximum is exactly the acceptance boundary, `500.0` ms,
across eight samples
(`tests/evidence/object-summary-inspection/high-count-latency.json:9-10`).
The manual report repeats that aggregate claim but supplies no underlying
measurements
(`tests/evidence/object-summary-inspection/manual-test-report.md:66-73`).

The validator checks only that two elapsed values are below 2.0, one aggregate
maximum is at most 500, the sample count is positive, and the assertion fields
are true (`scripts/validate_object_summary_evidence.py:347-366`). It does not
require the current 500/501 count and truncation fields, the deadline, the
heartbeat interval, or sample values. Consequently, an independent reviewer
cannot verify that a 50 ms timer covered both real requests or recompute the
threshold result.

Add sanitized monotonic gap samples or an equivalently recomputable
per-request measurement record, plus explicit deadline and interval fields.
Make the validator enforce the 500/501 totals, returned-count bounds,
truncation, timing configuration, sample coverage, and derived maxima. If the
underlying measurements were not retained, rerun these two real-runtime
fixtures.

### H3. The real byte-ceiling and maximal-prefix proof is assertion-only

The real-runtime plan requires returned/total/truncation counts and response
bytes, and treats the UTF-8 boundary as a mandatory pinned-runtime probe
(`docs/execplans/issue-006d-object-summary-inspection.md:1457-1474`,
`:1506-1514`).

`tests/evidence/object-summary-inspection/response-size-boundary.json:7-11`
contains one measured value, `65536`, followed by four pass booleans. It does
not retain the returned prefix count, total object count, accepted line byte
count paired with that prefix, next-prefix byte count, or exact write-call
counts. The manual report states that the next object exceeded the limit and
that the write counts were one and zero, but provides no values from which
those claims can be checked
(`tests/evidence/object-summary-inspection/manual-test-report.md:57-69`).

The validator accepts `largest_fitting_prefix_pass`,
`one_byte_over_rejected`, and `single_write_pass` as booleans
(`scripts/validate_object_summary_evidence.py:333-345`). The strong bridge
unit test at `tests/test_document_list_objects_bridge.py:329-432` proves the
writer behavior in the automated environment, but it does not replace the
required installed FreeCAD maximal-prefix measurement.

Record the real returned and total counts, accepted and next-prefix encoded
line sizes including newline, and exact successful/oversize write counts.
Validate their arithmetic and boundary relations rather than accepting only
pass assertions. Rerun the boundary fixture if those measurements were not
retained.

## Medium

### M1. Release-state documents contradict the completed runtime evidence

The repository does not currently present one coherent release state:

- `docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:5`
  says the runbook has not been executed, and line 338 still records
  `PENDING_REAL_FREECAD_EVIDENCE`.
- `docs/project-control/006d-current-state.md:7-20` says the smoke is in
  progress and installation/evidence replacement have not started. Lines
  119-141 still say every artifact is pending, FreeCAD was not launched, and
  the installed add-on was not replaced.
- `docs/project-control/006d-planning-status.md:64` says only pending
  templates exist.
- `docs/execplans/issue-006d-implementation-and-smoke-readiness.md:419-447`
  marks runtime validation pending and installation, evidence replacement,
  runtime review, smoke, freeze, and commit/tag not started.
- `docs/project-control/006d-smoke-readiness-status.md:102-121` still presents
  runtime work as an unexecuted gate and prohibits installation and launch in
  the described phase.

Those statements conflict with the 17 completed evidence artifacts and the
manual PASS report. Reconcile the runbook execution result, living record, and
project-control files after the evidence findings are remediated and before
freeze. The milestone closeout required by
`docs/execplans/issue-006d-object-summary-inspection.md:1770-1772` is also not
yet present.

### M2. The strict validator does not pin most of the supported runtime

The runbook pins Windows 11 x86_64, Python 3.11.14, OCCT 7.8.1, PySide 6.8.3,
and Qt 6.8.3
(`docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:20-31`).
The checked-in evidence reports those exact values
(`tests/evidence/object-summary-inspection/environment.json:7-14`), but the
validator requires only nonempty strings for Python, OCCT, PySide, Qt, and the
operating system (`scripts/validate_object_summary_evidence.py:180-193`).

As written, the freeze validator would accept an unsupported OS and arbitrary
nonempty component versions. Pin the supported values, or encode an explicit
reviewed compatibility rule, and add negative tests for version and OS drift.

## Low

None.

## Runtime evidence assessment

The current strict validator itself passes:

```text
uv run python scripts/validate_object_summary_evidence.py
006D evidence validation passed.
```

The evidence reports the expected FreeCAD 1.1.1, Python 3.11.14, OCCT 7.8.1,
PySide/Qt 6.8.3, Windows 11 x86_64 runtime. The identity grammar and visible
cross-file relations are internally consistent:

- label rename preserves the object ID and changes the snapshot ID;
- delete/recreate uses a different object ID and reports a changed epoch;
- repeated requests report 100/100 success and 100 snapshots;
- the concurrent burst reports 12/12 success and no deadlock;
- Stop/Start changes identity session, document, and object IDs and reports no
  old-generation delivery
  (`tests/evidence/object-summary-inspection/restart-identity-summary.json:7-21`);
- the observer summary reports attachment, GUI-thread callback handling,
  delete/close invalidation, detach, ordering, and generation isolation
  (`tests/evidence/object-summary-inspection/observer-callback-summary.json:7-18`).

The before/after non-mutation maps are exact matches, including document state,
native membership order, object scalars, visibility, modified state,
selection, and workbench. Unsupported recompute and undo/transaction state are
honestly recorded as `not_observable`
(`tests/evidence/object-summary-inspection/non-mutation-before.json:7-57`,
`tests/evidence/object-summary-inspection/non-mutation-after.json:7-59`).

The production audit found the intended prepared-completion behavior:
completion and generation-state commit serialize under the completion lock
(`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:183-227`), timed-out or
stopped work is abandoned (`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py:388-422`,
`:514-530`), and late prepared results cannot commit to a changed generation.
The response writer verifies prepared-byte parity, enforces the 65,536-byte
ceiling including newline, and performs one `sendall`
(`apps/freecad_addon/OpenCADBridge/bridge_server.py:696-725`).

These implementation properties and the fake/unit regressions are strong, but
the missing real measurement detail in H2 and H3 prevents the runtime-only
claims from being independently certified.

## Cleanup and sanitation

Fresh read-only checks found:

- zero running FreeCAD processes;
- zero listeners on `127.0.0.1:8765`;
- one installed `OpenCADBridge` scan entry and no nested duplicate;
- installed/staged parity: 29 files, zero SHA-256 mismatches;
- critical source/staged parity: 10 files, zero mismatches;
- the backup directories are outside the FreeCAD `Mod` scan root.

The documented context-aware sanitation scan was rerun across all 17 evidence
files and passed with no unexpected credential, authorization, local-path,
traceback, repr, memory-address, 64-hex, or long-base64url matches. The manual
report records listener cleanup, observer detach, no Report View traceback,
and final PASS exactly once. No sanitation finding was identified.

## Scope assessment

The production diff from
`62f66e36cab820837be29adce0e11d6a5293f8c4` adds the internal
`document.list_objects` protocol, generation/lifecycle state, prepared
dispatcher path, bounded read-only adapter, response encoding, packaging, and
tests. No file under `apps/mcp_server` changed, and no public MCP marker for
`document.list_objects` is present.

The scope guard keeps both document inspection methods out of the public MCP
server and forbids shape, status, property, relationship, recompute, save,
open, export, and arbitrary-Python surfaces
(`tests/test_scope_guards.py:24-65`). A fresh source scan found no mutation API
marker in the add-on or MCP server. The object adapter reads only bounded
document/object scalars and fixed honesty fields
(`apps/freecad_addon/OpenCADBridge/object_listing_adapter.py:130-347`,
`:499-603`).

The staged loader/package portion of the focused check passed, source/staged
hash parity passed, and installed/staged parity passed. No public-tool,
mutation, dependency-graph, property-inspection, or packaging-scope expansion
was found.

## Final recommendation

FIX BEFORE FREEZE
