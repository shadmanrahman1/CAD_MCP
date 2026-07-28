# 006D Object Summary Inspection Code Review 06

## Findings

### Critical

None.

### High

None.

### Medium

#### M1. The resolved-target alias remediation has no regression test

- `scripts/build_freecad_addon.py:51-58`
- `tests/test_addon_packaging.py:22-81`
- `docs/reviews/006d-object-summary-inspection-code-review-05.md:29-40`
- `AGENTS.md:23`

The implementation now uses lexical absolute entry identity: a distinct
top-level backup-labelled directory link or junction is not excluded merely
because it resolves to the intended output. That closes the Review 05
behavioral defect by inspection. The focused tests, however, exercise only
ordinary directories. None creates a directory link/junction alias or
simulates two distinct lexical entries with the same resolved target.

Review 05 explicitly included link/junction aliases in the inadequately bounded
classification cases, and the repository agreement requires a regression test
for every fixed failure. The remediation therefore does not establish that
specific classification boundary in tests. This is a release-gating Medium
test defect; no production misclassification was found in the current code.

### Low

None.

## Packaging verdict

Fail pending the alias regression in M1.

The production classification is otherwise correct. Compaction plus substring
matching rejects prefix and suffix backup labels, case/separator variants, and
numeric/copy variants (`scripts/build_freecad_addon.py:40-42`), with
representative ordinary-directory coverage at
`tests/test_addon_packaging.py:22-44`. The intended lexical output entry is
excluded while distinct lexical top-level entries remain candidates
(`scripts/build_freecad_addon.py:51-58`). The invalid
`OpenCADBridge\OpenCADBridge` layout is checked separately
(`scripts/build_freecad_addon.py:59-64`,
`tests/test_addon_packaging.py:72-81`), while unrelated descendants of other
add-ons are not traversed or rejected
(`scripts/build_freecad_addon.py:52-64`,
`tests/test_addon_packaging.py:64-69`).

Conflict strings are sorted, so reporting is deterministic
(`scripts/build_freecad_addon.py:65-70`). Detection runs before deletion,
creation, or copying (`scripts/build_freecad_addon.py:73-82`), and the
preservation regression proves an existing intended output survives a detected
conflict (`tests/test_addon_packaging.py:47-62`). The normal
`dist\freecad-addon\OpenCADBridge` output has no ancestor named as a configured
FreeCAD scan root, so the guard returns without scanning an installed `Mod`
path (`scripts/build_freecad_addon.py:9-13,33-50`).

The recorded remediation verification is internally consistent with the
reviewed tree: Ruff and format pass, Pyright reports zero errors, full pytest
reports 407 passed, focused 006D/shared reports 90 passed, frozen 006C/shared
reports 187 passed, packaging/loader reports ten passed, staging reports two
successful builds, pending evidence parsing passes, and source/staged parity is
10/10 (`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:299-310`).
Those results do not replace the missing alias regression.

## Regression and scope verdict

Pass for production regression and collateral scope; fail only for the focused
test-completeness issue in M1.

The packaging remediation is isolated to the build guard, focused packaging
tests, and living/status documentation. Inspection of the baseline-to-current
006D diff found no collateral public MCP capability, mutation surface,
production dependency, or weakening of the previously reviewed protocol
schemas, authenticated bridge routing, prepared completion, identity/lifecycle
coordination, canonical response encoding, evidence validation, or staged
payload parity. The current living records retain the pending-review and
pending-real-runtime states
(`docs/execplans/issue-006d-implementation-and-smoke-readiness.md:223-270,367-396`;
`docs/project-control/006d-smoke-readiness-status.md:77-83,88-103`).

## Real-only boundaries

No FreeCAD installation, launch, GUI observation, installed add-on change, or
real evidence was performed. The following remain pinned-runtime boundaries:

- FreeCAD 1.1.1 discovery behavior for installed directories and actual
  Windows directory-link/junction layouts;
- document/object proxy identity, lifecycle callback availability and ordering,
  GUI-thread ownership, and delete/close/recreate races;
- Qt responsiveness and request latency at the 500-object and 65,536-byte
  boundaries;
- real `Name`, `Label`, `TypeId`, visibility, modified state, selection,
  listener cleanup, observer detach, traceback, and Report View observations;
- installed/staged parity and complete before/after non-mutation evidence under
  the approved smoke runbook.

FIX BEFORE REAL GUI SMOKE
