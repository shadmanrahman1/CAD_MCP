# 006D Object Summary Inspection Code Review 07

## Findings

### Critical

None.

### High

None.

### Medium

None.

### Low

None.

## Review 06 M1 closure

M1 is fully closed.

- The regression creates the intended output and a separately named
  `backup-OpenCADBridge` directory as two distinct lexical entries beneath the
  same simulated FreeCAD `Mod` scan root
  (`tests/test_addon_packaging.py:77-86`).
- Its monkeypatch changes only the backup entry's `Path.resolve()` result to
  the intended entry and explicitly proves resolved-target equality before the
  build is attempted (`tests/test_addon_packaging.py:88-94`). The production
  guard does not use `resolve()` for entry identity: it compares
  `candidate.absolute()` with `output_dir.absolute()`
  (`scripts/build_freecad_addon.py:51-57`). The backup-labelled lexical entry
  therefore remains a candidate despite target equality.
- The test requires the raised conflict to identify
  `backup-OpenCADBridge`, proving that the backup-labelled entry rather than
  the intended entry is rejected, and then reads the pre-existing sentinel
  unchanged (`tests/test_addon_packaging.py:96-99`). This directly establishes
  that rejection precedes output deletion.

The regression is deterministic and does not depend on Windows link creation
privileges. It models the exact resolved-target alias condition from Review 06
while retaining two independently enumerable scan entries.

## Packaging verdict

Pass.

The approved 006D requirement forbids stale or backup `OpenCADBridge`
directories beneath any FreeCAD Mod/add-on scan directory
(`docs/execplans/issue-006d-object-summary-inspection.md:1375-1395`). The guard
finds a recognized scan-root ancestor using case-insensitive lexical directory
names (`scripts/build_freecad_addon.py:13,33-37`) and classifies actual
top-level entries by lexical identity rather than resolved target identity
(`scripts/build_freecad_addon.py:51-58`).

Compacting each entry name to case-folded alphanumeric text and matching
`opencadbridge` as a substring catches prefix, suffix, case, separator,
old/copy, and numeric variants (`scripts/build_freecad_addon.py:40-42`).
Representative coverage includes `OpenCADBridge-backup`,
`backup-OpenCADBridge`, `OLD_open-cad-bridge`, and
`OpenCADBridgeCopy2` (`tests/test_addon_packaging.py:22-44`). A distinct
same-target lexical alias is covered separately
(`tests/test_addon_packaging.py:72-99`).

The invalid `OpenCADBridge\OpenCADBridge` layout is inspected separately and
rejected (`scripts/build_freecad_addon.py:59-64`;
`tests/test_addon_packaging.py:102-110`). The top-level scan does not recurse
through other add-ons, so an unrelated nested
`OtherAddon\assets\OpenCADBridgeFixture` remains accepted and untouched
(`tests/test_addon_packaging.py:64-69`). Conflict detection and reporting
complete before `rmtree`, output creation, or copying
(`scripts/build_freecad_addon.py:65-82`), with both the ordinary-conflict and
same-target-alias regressions proving preservation of existing output
(`tests/test_addon_packaging.py:47-62,72-99`).

Normal `dist\freecad-addon\OpenCADBridge` staging has no ancestor matching the
configured scan-directory names, so the guard returns before enumerating any
scan root (`scripts/build_freecad_addon.py:9-13,33-50`). Normal staging
therefore remains isolated from installed FreeCAD `Mod` paths.

## Regression and scope verdict

Pass.

The post-Review-04 work is confined to the approved packaging safety guard,
focused packaging regressions, and status/living records. It adds no
production dependency and does not expand public MCP capability or CAD
mutation scope. The staged payload remains the reviewed 006D module set plus
the complete protocol package (`scripts/build_freecad_addon.py:15-30,79-82`),
and exact source/staged SHA-256 parity still covers nine critical add-on
modules and the object-listing protocol module
(`tests/test_addon_packaging.py:344-370`).

Fresh direct verification against the current branch passed:

- Ruff check and Ruff format check;
- Pyright with 0 errors and 0 warnings;
- full pytest: 408 passed;
- focused 006D/shared: 91 passed;
- frozen 006C/shared: 188 passed;
- packaging/loader: 11 passed;
- staged add-on build twice in an isolated temporary output;
- pending evidence parser with `--allow-pending`;
- source/staged parity: 10 of 10.

The living records consistently retain the pending final-review state and the
post-alias counts (`docs/project-control/006d-current-state.md:93-105`;
`docs/project-control/006d-planning-status.md:57-64`;
`docs/project-control/006d-smoke-readiness-status.md:85-90`). No collateral
regression or scope expansion was found.

## Real-only boundaries

No FreeCAD installation, launch, installed add-on replacement, GUI
observation, commit, tag, or real-evidence production was performed. Static
success does not establish real FreeCAD behavior. The remaining real-only
boundaries are:

- FreeCAD 1.1.1 discovery behavior for installed directory entries and actual
  Windows link/junction layouts;
- document/object proxy identity, lifecycle callback availability and
  ordering, GUI-thread ownership, and delete/close/recreate races;
- weak/nonweak proxy behavior and release of retained references;
- native object ordering, auto-origin membership, exact acquisition cost, and
  responsiveness at the 500/501-object and 65,536-byte boundaries;
- real `Name`, `Label`, `TypeId`, visibility, modified state, selection,
  listener cleanup, observer detach, traceback, and Report View observations;
- installed/staged parity and complete sanitized before/after non-mutation
  evidence under the approved runbook.

READY FOR REAL GUI SMOKE
