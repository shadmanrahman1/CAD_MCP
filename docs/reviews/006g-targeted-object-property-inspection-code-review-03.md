# 006G targeted object property inspection - code review 03

## Scope and disposition

This is a fresh focused review of the Code Review 02 remediation. I read Code
Review 02 in full, inspected the remediated capture and evidence-validation
paths, checked the associated regression, and reviewed the runtime bootstrap
and PowerShell controller for a remaining issue likely to prevent the
autonomous smoke. I did not run FreeCAD and did not modify production code or
tests.

Both Code Review 02 findings are resolved. The previously remediated evidence
chain remains intact: persisted per-call observations are independently
validated; the bridge and public byte probes still exercise production paths
at the exact and adjacent limits; exact native/public semantics, identity
lifecycle, doctor capability, and cleanup requirements remain enforced. I
found no new blocking or pre-smoke finding in the reviewed scope.

## Code Review 02 finding dispositions

### HIGH - empty-document field, connection narrowing, and script type checking

**Resolved.**

- `scripts/capture_006g_targeted_inspection.py:419` reads the real protocol
  field `empty_listing.value.total_object_count`.
- `scripts/capture_006g_targeted_inspection.py:217-219` explicitly narrows the
  handshake result with `isinstance(status, ConnectedConnectionStatus)` before
  accessing connected-only version and capability fields.
- `pyproject.toml:77` includes `scripts` in the normal Pyright scope, and the
  normal repository Pyright gate reports zero errors and warnings.

### MEDIUM - sequential summary provenance and rounding regression

**Resolved.**

- `scripts/capture_006g_targeted_inspection.py:141-142,440-441` computes the
  sequential latency summary from the exact persisted observation values,
  after their three-decimal rounding. The concurrent evidence uses the same
  helper.
- `tests/test_targeted_object_inspection_evidence.py:304-312` supplies a
  targeted middle-pair regression for the median-ordering case: it proves the
  persisted-value summary differs from the old raw-value calculation and
  asserts the persisted result.

## Preserved evidence remediations

- The validator still derives request correlation, stable object identity,
  fresh snapshots, latency summaries, and the concurrent deadline from each
  persisted observation (`scripts/validate_targeted_object_inspection_evidence.py:439-502`).
- Exact and adjacent bridge/public payload probes remain independently
  reconstructed and checked (`scripts/validate_targeted_object_inspection_evidence.py:166-220,506-521`).
- Exact Box, Cylinder, and Pad property semantics and metadata-only Body,
  Sketch, and Group results remain mandatory
  (`scripts/validate_targeted_object_inspection_evidence.py:290-420`).
- Public discovery, capability compatibility and availability, object/result
  correlation, unsupported error behavior, doctor capability/provenance, and
  cleanup proof remain fail-closed. The table-driven negative regressions are
  still present in `tests/test_targeted_object_inspection_evidence.py`.

## Runtime-readiness audit

The capture/controller sequence is internally consistent for the controlled
smoke: it proves no-active-document and empty-document behavior before fixture
population, uses typed connection status and protocol fields, records exact
rounded observations, exercises native and stdio public calls, checks label,
delete/recreate, and bridge-restart identity behavior, runs installed-state
doctor, requests GUI-thread shutdown, and writes cleanup evidence only after
owned-process, listener, profile, token, and installed-payload checks. The
bootstrap keeps fixture mutation and recompute in explicit setup/lifecycle
actions rather than the inspection adapter. No remaining runtime-fatal field,
argument, action-sequence, or evidence-schema mismatch was found by static
inspection.

## Independent gate evidence

- `git diff --check`: PASS; only existing LF-to-CRLF working-copy warnings were
  emitted.
- `uv run ruff check .`: PASS.
- `uv run ruff format --check .`: PASS, 123 files already formatted.
- `uv run pyright`: PASS, 0 errors, 0 warnings, including `scripts`.
- `uv run bandit -r apps packages scripts -q -ll`: PASS.
- `uv run pip-audit`: PASS, no known vulnerabilities; the local unpublished
  `opencad-forge 0.8.0` package was skipped as documented.
- `uv run pytest -q`: PASS, 759 passed in 94.66 seconds; the only warning was
  the established pytest-cache permission warning.
- Pending evidence validation with `--allow-pending`: PASS.

The Code Review 02 release-smoke blockers are closed and the reviewed revision
is ready for the controlled real-FreeCAD GUI smoke.

READY FOR REAL GUI SMOKE
