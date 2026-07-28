# 006D Object Summary Inspection Code Review 05

## Findings

### Critical

None.

### High

None.

### Medium

#### M1. Backup classification misses prefix-labelled OpenCADBridge copies

- `scripts/build_freecad_addon.py:40-42`
- `tests/test_addon_packaging.py:22-32`
- `docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:14-15`
- `docs/smoke/006d-object-summary-inspection-real-freecad-runbook.md:58-61`

The approved rule excludes any stale or backup `OpenCADBridge` directory from a
FreeCAD add-on scan directory, but `_is_opencadbridge_copy()` only accepts a
compacted directory name that starts with `opencadbridge`. A directory such as
`Mod\backup-OpenCADBridge` or `Mod\old-OpenCADBridge` is therefore not rejected,
even though it can contain the same FreeCAD entry files and present the same
duplicate-workbench risk as the tested `OpenCADBridge-backup` directory.

There is a second alias-related false negative at
`scripts/build_freecad_addon.py:51-57`: a backup-named directory link or
junction that resolves to the intended output is excluded by resolved-target
equality even though it remains a distinct directory entry beneath the scan
root. FreeCAD discovery operates on directory entries, so target equality does
not make that duplicate scan entry safe.

The sole guard regression exercises only one suffix-labelled spelling and an
absent intended output. It does not establish rejection of prefix-labelled
backups, case/separator variants, exact duplicate scan entries, or
link/junction aliases. The classification requirement is therefore not fully
implemented or adequately bounded by tests. This is a release-gating Medium
static defect.

### Low

#### L1. Recursive classification is broader than the tested scan-entry model

- `scripts/build_freecad_addon.py:52-58`
- `tests/test_addon_packaging.py:22-32`

The guard recursively examines every descendant of the detected scan root, not
only add-on entries and the specifically prohibited nested
`OpenCADBridge\OpenCADBridge` layout. It can reject an unrelated descendant
whose compacted name merely begins with `opencadbridge`, such as an asset or
fixture directory inside another add-on. The current test does not define the
intended recursion boundary or cover a benign prefixed descendant. This does
not affect the current repository staging path, but the classification contract
should be made explicit when M1 is remediated.

## Packaging guard verdict

Fail for the approved scan-path safety gate. The guard is deterministic for a
fixed directory tree because conflicts are sorted before reporting
(`scripts/build_freecad_addon.py:52-63`), and it is called before the intended
output can be deleted or recreated (`scripts/build_freecad_addon.py:66-70`).
Thus a detected conflict prevents `rmtree`, `mkdir`, and copying. The normal
staging target
`dist\freecad-addon\OpenCADBridge` has no ancestor whose name is one of the
explicit scan-root names at `scripts/build_freecad_addon.py:13,33-37`; the
guard returns before traversal, so a normal staged build neither accesses nor
modifies an installed FreeCAD add-on. It also does not modify any conflict it
finds. However, M1 leaves approved backup-like layouts unguarded.

The reported packaging/loader five-test pass, two clean staged builds, and
10/10 source/staged parity are consistent with the reviewed implementation.
They do not close the untested classification cases above.

## Regression and scope verdict

Pass, subject to M1 being isolated to the newly added packaging gate. Relative
to Review 04, the production change is confined to
`scripts/build_freecad_addon.py:13,33-70`, with its focused regression at
`tests/test_addon_packaging.py:22-32`. It adds no production dependency and
does not alter the add-on payload, protocol schemas, bridge routing, prepared
completion, identity/lifecycle state, canonical encoding, evidence parser, or
real-runtime procedure.

The supplied current verification remains strong regression evidence: Ruff and
format pass; Pyright reports zero errors; full pytest reports 402 passed;
focused 006D/shared reports 85 passed; frozen 006C/shared reports 182 passed;
packaging/loader reports five passed; pending evidence parsing passes; repeated
clean staging passes; and source/staged parity is 10/10. No new static defect
was found in the protocol, runtime, evidence, or previously READY 006C/006D
surfaces.

## Real-only boundaries

No FreeCAD installation, launch, GUI observation, or real evidence was
performed in this review. After the static packaging defect is fixed and
re-reviewed, the following remain real-only:

- FreeCAD 1.1.1 discovery behavior for the installed directory and any
  filesystem link/junction layouts;
- real document/object proxy identity, lifecycle callback names and ordering,
  and GUI-thread race behavior;
- Qt responsiveness and request latency at the 500-object and 65,536-byte
  boundaries;
- real `Name`, `Label`, `TypeId`, visibility, modified-state, listener cleanup,
  observer detach, traceback, and Report View observations;
- installed/staged parity and human-recorded evidence under the approved
  runbook.

FIX BEFORE REAL GUI SMOKE
