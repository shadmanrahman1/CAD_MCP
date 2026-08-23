# 006G targeted object property inspection - runtime fix review 01

## Scope and disposition

This is a fresh focused review of the first real-runtime failure remediation.
I inspected the sanitized failure and cleanup evidence, the 006G runtime
bootstrap change, the production GUI modified-state reader reused by that
change, its direct regressions, and the frozen 006C real-FreeCAD evidence. I
did not run FreeCAD and did not modify production code or tests.

No blocking, high, medium, or low finding remains in the reviewed scope. The
failure was caused by attempting to use a document-proxy modified-state API
that the supported real FreeCAD runtime does not expose. The remediation
reuses the already reviewed, document-bound GUI MDI reader and is ready for a
controlled GUI rerun.

## Failure and cleanup assessment

`tests/evidence/targeted-object-inspection/runtime-failure-01.json` preserves
the attempt as failed at `empty_document_fixture` with the sanitized
`runtime_action_failed` code. It contains no raw exception and records staged
and installed payload parity before the run.

The failure record and `cleanup.json` both show that cleanup completed for all
security- and lifecycle-relevant resources: no bridge listener, FreeCAD
process, controller process, disposable profile, or persisted token remained.
Installed payload parity was retained. `cleanup.json` correctly remains
`passed=false` because the smoke itself failed; it does not misrepresent the
failed attempt as a successful run.

## Root-cause evidence

The frozen 006C real-FreeCAD report records that FreeCAD 1.1.1 App and Gui
document proxies did not expose callable `isModified()` methods
(`tests/evidence/active-document-inspection/manual-test-report.md:31-42`). It
also records the accepted source, `QMdiSubWindow.isWindowModified()`, and the
two required bindings: the active Gui document referred to the exact inspected
App document, and its graphics view belonged to the active MDI window. The
observed value transitioned from false for an empty document to true after
fixture mutation.

That runtime result and its fail-closed semantics are frozen in
`docs/milestones/active-document-inspection-v0.4.0.md:60-74` and were approved
in `docs/reviews/006c-active-document-inspection-code-focused-review-07.md`.
The remediation therefore uses reviewed runtime knowledge rather than adding
a new FreeCAD API assumption.

## Modified-state remediation

`scripts/freecad_006g_runtime_bootstrap.py:38-87` now obtains
`commands._create_gui_modified_state_reader(FreeCADGui)`, fails if the
reviewed reader is unavailable, and reads the empty document's modified state
through that reader. The bootstrap does not call `document.isModified()`.

The reused production reader is suitably narrow
(`apps/freecad_addon/OpenCADBridge/commands.py:96-128`):

- it requires `FreeCADGui.activeDocument().Document is document`;
- it requires exactly one Qt MDI area and an active subwindow;
- it proves that the active Gui document's graphics view is the active widget
  or its descendant;
- it accepts only a real boolean from `isWindowModified()`; and
- it fails closed on unavailable, ambiguous, mismatched, raising, or
  non-boolean state.

These are observational Qt and identity operations only. The reader does not
save, recompute, select, transact, change a property, or mutate the document.
It is document-bound rather than title-, label-, path-, hash-, or
representation-bound.

The `empty` action executes in the bootstrap's Qt timer callback, on the same
GUI event thread that owns the FreeCAD GUI objects. It calls the reader
directly and does not send a proxy across the bridge, worker, serialization,
or MCP boundary. The change is confined to runtime evidence capture; it does
not alter the targeted-inspection adapter, registry, protocol, public MCP
contract, or mutation surface.

## Regression assessment

The existing direct production-reader tests prove the exact App-document
success and mismatch paths and cover no/multiple MDI areas, missing active
window or widget, mismatched view containment, missing APIs, raising getters,
and non-boolean state (`tests/test_addon_commands.py:210-279`).

The 006G controller regression now requires the bootstrap to use
`_create_gui_modified_state_reader(FreeCADGui)` and forbids
`document.isModified()` (`tests/test_setup_process.py:99-115`). It also
preserves the controller's installed-payload, hidden-process, owned-cleanup,
credential, and strict-evidence invariants. Combined with the direct reader
matrix and frozen real-runtime observation, this is sufficient regression
coverage for the focused remediation.

## Gate evidence

- `git diff --check`: PASS; only existing LF-to-CRLF working-copy warnings.
- `uv run ruff check .`: PASS.
- `uv run ruff format --check .`: PASS, 123 files already formatted.
- `uv run pyright`: PASS, 0 errors, 0 warnings, 0 informations.
- `uv run bandit -r apps packages scripts -q -ll`: PASS.
- `uv run pytest -q`: PASS, 759 passed.
- `uv run pip-audit`: PASS; no known vulnerabilities, with the local
  unpublished `opencad-forge 0.8.0` package skipped as documented.
- Pending targeted-object-inspection evidence validation with
  `--allow-pending`: PASS.

The focused fix is read-only, GUI-thread safe, exact-document bound, and
consistent with the previously reviewed and real-runtime-proven 006C source.
It should correct the empty-document action without scope leakage.

READY FOR REAL GUI SMOKE
