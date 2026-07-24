# Issue 006C Code-review Remediation And Smoke Readiness

## 1. Purpose

Take the uncommitted 006C active-document inspection implementation from
`FIX BEFORE REAL GUI SMOKE` to `READY FOR REAL GUI SMOKE` by correcting only
the five confirmed review findings, independently verifying the resulting
diff, rebuilding the staged add-on, and preparing but not executing the real
FreeCAD smoke.

Plan status: `COMPLETE`

## 2. Current Verified Baseline

- Branch: `feat/006c-active-document-inspection`
- HEAD and frozen 006B base: `16b845dd466593b1f0e2d09899489fc5c0304653`
- Frozen tag: `read-only-schemas-v0.3.0`
- 006C implementation: uncommitted local diff
- Original code review:
  `docs/reviews/006c-active-document-inspection-code-review-01.md`
- Original recommendation: `FIX BEFORE REAL GUI SMOKE`
- Historical automated baseline: 300 full tests and 90 focused tests passed
- Real FreeCAD smoke: `COMPLETE / PASS`
- Installed add-on replacement: `COMPLETE`
- Commit/tag: `IN PROGRESS`

Initial inspection on 2026-07-24 confirmed the expected branch, base commit,
tag, review files, and uncommitted 006C-only diff. No unrelated destructive
changes were found.

## 3. Authority Hierarchy

1. Repository code and tests
2. Frozen protocol schemas
3. Commit `16b845d` and tag `read-only-schemas-v0.3.0`
4. Approved 006C ExecPlan
5. Independent plan/code reviews
6. Real test evidence
7. External Work artifacts
8. Discussion summaries

## 4. Confirmed Review Findings

| Finding | Status | Required outcome |
| --- | --- | --- |
| H1 same-proxy close/reopen revives stale ID | `COMPLETE` | Close/removal permanently invalidates the old lifecycle entry |
| H2 omitted params can dispatch | `COMPLETE` | Literal `"params": {}` required before dispatcher access |
| H3 stale attempt-one disappearance wins | `COMPLETE` | Terminal attempt exclusively determines final classification |
| M1 malformed-envelope precedence | `COMPLETE` | Generic envelope validity precedes method-specific params handling |
| M2 non-atomic/non-normalized ID generation | `COMPLETE` | Candidate generation is normalized and committed atomically |

## 5. Scope

- One internal method: `document.get_active`
- Minimal generation-owned document lifecycle tracker and observer binding
- Method-specific request validation
- Two-attempt read-only capture correction
- Atomic in-memory document/snapshot identity allocation
- Lifecycle/start/stop packaging and regression tests
- Independent focused re-review
- Staged build and real-smoke preparation

## 6. Non-goals

No public MCP document tool, object listing, object IDs, dependency traversal,
arbitrary property inspection, mutation, create/save/open/export/recompute,
selection changes, filesystem document access, arbitrary Python/shell,
transactions, persistence, graph memory, CAD-IR, RAG, or screenshots.

`ResponseEnvelope.error` remains `ErrorDetails`. Inspection-domain outcomes
remain top-level `InspectionResultEnvelope`.

## 7. Finding-to-fix Matrix

| Finding | Narrow fix | Regression evidence |
| --- | --- | --- |
| H1 | Add GUI-thread-owned lifecycle epochs and a FreeCAD document-observer binding; identity entries match proxy plus live epoch | Same-object close/reopen, duplicate/unknown close, stale callback, Stop/Start |
| H2 | Require the raw `params` member after generic envelope validation and before method dispatch | Socket request with omitted member and zero dispatcher/runtime/identity effects |
| H3 | Remove cross-attempt disappearance state; classify from attempt two | Disappearance then getter failure/instability/no-active and switch-then-success |
| M1 | Parse and validate the generic request before method-specific params classification while preserving auth/version rules | Missing-field x invalid-param matrix and existing bridge behavior |
| M2 | Generate validated uncommitted candidates, then atomically commit IDs/entry; normalize all provider/validation failures | Provider raises, invalid candidate, collision, entry failure, clean retry |

## 8. Expected Files

Production:

- `apps/freecad_addon/OpenCADBridge/document_lifecycle.py` - new
- `apps/freecad_addon/OpenCADBridge/identity_session.py`
- `apps/freecad_addon/OpenCADBridge/readonly_adapter.py`
- `apps/freecad_addon/OpenCADBridge/bridge_server.py`
- `apps/freecad_addon/OpenCADBridge/commands.py`
- `scripts/build_freecad_addon.py`

Tests:

- `tests/test_active_document_identity.py`
- `tests/test_active_document_adapter_fake.py`
- `tests/test_document_get_active_bridge.py`
- `tests/test_addon_commands.py`
- `tests/test_addon_packaging.py`
- affected scope/dispatcher tests only if required

Documentation:

- this living plan
- focused review output
- smoke runbook
- project-control smoke-readiness status
- pending real-evidence templates

## 9. Test Matrix

- Lifecycle: same proxy, new proxy, duplicate close, unknown close, clear,
  stale callbacks, owner-thread enforcement, no serialization
- Params/precedence: omitted/null/scalar/list/non-empty; missing generic fields;
  wrong token; wrong protocol; forbidden and unknown methods
- Capture: terminal getter/instability/disappearance, switch then success, no
  discarded ID allocation
- Allocation: random exception, invalid bytes/type, collisions, partial
  document/snapshot failure, entry-construction failure, clean retry
- Lifecycle wiring: observer attach/detach, unavailable observer fail-closed,
  partial Start cleanup, Stop/Start generation replacement
- Regression: envelope wire shapes, dispatcher timeout/abandonment, loader
  isolation, scope guards

## 10. Review Gates

1. Automated first pass: `COMPLETE`
2. Independent focused code review 02: `COMPLETE` -
   `FIXES STILL REQUIRED`
3. Follow-up remediation: `COMPLETE` - preserved omitted
   `dispatcher.probe` params semantics and structured malformed-method errors
4. Independent focused code review 03: `COMPLETE` -
   `READY FOR REAL GUI SMOKE`

## 11. Staged Build Gate

- Clean destination rebuild: `COMPLETE`
- New lifecycle module present: `COMPLETE`
- Staged-only package imports: `COMPLETE`
- FreeCAD entry-file loader assumptions: `COMPLETE`
- Installed user add-on unchanged: `COMPLETE`

## 12. Work-artifact Reconciliation

Consulted Cycle 3:

- `project_control/PROJECT_CONTROL.md`
- `control/END_OF_RUN_REPORT.md`
- `control/CODEX_DEPENDENCIES_CYCLE_3.md`
- `security/S003_PERMISSION_AND_HUMAN_APPROVAL_MODEL.md`
- `semantics/006C_PRODUCT_SEMANTICS_SUPPORT.md`
- `project_control/SUPERSEDED_STATUS_REGISTER.md`
- `project_control/CODEX_QUEUE.md`
- `project_control/NEXT_WORK_QUEUE.md`

Useful alignment:

- 006C remains bounded read-only `M0_OBSERVE`.
- Non-mutation must be proven by before/after real evidence.
- Paths, secrets, tracebacks, and unrestricted metadata remain forbidden.

Superseded Work statements:

- 006C plan review pending
- 006C implementation not authorized or not evidenced
- implementation is still a future `P2` item

Repository reviews and the owner’s current remediation authorization supersede
those status statements. No external Work file will be modified or imported.

## 13. Smoke-readiness Outputs

- Focused independent review
- Refreshed staged add-on
- Real FreeCAD smoke runbook
- Project-control smoke-readiness status
- Empty evidence templates marked `PENDING_REAL_FREECAD_EVIDENCE`

## 14. Stop Conditions

Stop only at:

- `READY FOR REAL GUI SMOKE`; or
- a documented hard blocker that cannot be safely resolved within frozen 006C.

Do not install the add-on, launch FreeCAD, execute real smoke, commit, tag,
release, or freeze 006C.

## 15. Progress Checklist

- [x] `COMPLETE` Initial repository inspection
- [x] `COMPLETE` Relevant Work-artifact reconciliation
- [x] `COMPLETE` H1 lifecycle-safe identity
- [x] `COMPLETE` H2 explicit params presence
- [x] `COMPLETE` H3 terminal-attempt classification
- [x] `COMPLETE` M1 envelope precedence
- [x] `COMPLETE` M2 atomic ID allocation
- [x] `COMPLETE` Automated verification
- [x] `COMPLETE` Focused independent re-review
- [x] `COMPLETE` Final staged build
- [x] `COMPLETE` Smoke preparation
- [x] `COMPLETE / PASS` Real FreeCAD smoke
- [x] `COMPLETE` Evidence validation and sensitive-output scan
- [x] `COMPLETE` Milestone closeout
- [ ] `IN PROGRESS` Commit/tag

## 16. Decision Log

### D1 - Preserve generic envelope semantics

Method-specific raw-member presence will be enforced by the bridge handler.
The frozen generic `RequestEnvelope` default will not be changed.

### D2 - Use the documented FreeCAD observer surface

The narrow binding will use documented `addDocumentObserver`,
`removeDocumentObserver`, and `slotDeletedDocument`. Attachment, callback, and
detach behavior in FreeCAD 1.1.1 remain explicit real-smoke checks.

### D3 - Fail closed when lifecycle observation is unavailable

An active document cannot receive an ID unless the generation-owned lifecycle
tracker is attached or an explicitly enabled fake-test tracker proves lifecycle
events. No identity fallback is permitted.

### D4 - Keep lifecycle and identity GUI-thread-owned

Observer callbacks and every operation accepting/dereferencing a document proxy
must pass the same owner-thread assertion. Handler threads receive protocol-safe
dicts only.

### D5 - Preserve existing probe defaults while tightening 006C

The literal raw `params` member requirement applies only to
`document.get_active`. `dispatcher.probe` retains the frozen generic omitted
params default. Raw method values are type-checked before dispatched-method set
membership so malformed containers receive a structured `INVALID_REQUEST`.

### D6 - Support observer-backed identity for real non-weakref proxies

Real FreeCAD 1.1.1 showed that active document proxies reject `weakref.ref`.
The lifecycle tracker now uses weak references when available and permits a
private callable strong reference only after the real document observer
attaches successfully. The close callback clears that reference immediately,
making stale identity entries unreachable. No `id()`, name, label, path, hash,
repr, or memory-address fallback is used.

## 17. Implementation Notes

- Added `document_lifecycle.py` with generation-owned lifecycle epochs, a
  documented FreeCAD document-observer binding, same-proxy close invalidation,
  owner-thread enforcement, inert stale callbacks, and fail-closed unavailable
  state.
- Reworked `IdentitySession` to use provisional lifecycle handles and
  uncommitted ID candidates. New document ID, snapshot ID, lifecycle epoch, and
  identity entry are committed together only after all validation and
  preconditions pass.
- Normalized random, encoding, validation, collision, lifecycle, and
  entry-construction failures to stable identity errors without underlying
  exception text.
- Reordered dispatched request processing so required generic envelope fields
  and authentication are established before exact method params validation.
  Omitted `document.get_active` params now returns `INVALID_DISPATCH_PARAMS`
  before submission.
- Follow-up review found and remediation corrected two regressions: omitted
  `dispatcher.probe` params continue to default to `{}`, and container-valued
  raw methods now return structured `INVALID_REQUEST`.
- Removed cross-attempt disappearance state; the terminal attempt now controls
  final adapter error classification.
- Wired observer attach/detach and lifecycle ownership through Start/Stop and
  added the new module to staged packaging.
- Added regression coverage in:
  `test_active_document_identity.py`,
  `test_active_document_adapter_fake.py`,
  `test_document_get_active_bridge.py`,
  `test_addon_commands.py`, and
  `test_addon_packaging.py`.

## 18. Verification Log

- Tight remediation loop: 72 tests passed in 14.01s.
- Targeted Ruff: passed.
- Pyright after remediation: 0 errors, 0 warnings.
- `git diff --check`: exit 0; only nine existing LF-to-CRLF warnings.
- `uv run ruff check .`: passed.
- `uv run ruff format --check .`: 54 files already formatted.
- `uv run pyright`: 0 errors, 0 warnings, 0 informations.
- `uv run pytest`: 321 passed in 63.02s.
- `.\scripts\build-freecad-addon.ps1`: passed; output
  `F:\Skill_WORK\CODE\MCP\dist\freecad-addon\OpenCADBridge`.
- Complete focused suite: 111 passed in 16.41s.
- First full verification: `COMPLETE`.
- Focused review 02:
  `docs/reviews/006c-active-document-inspection-code-focused-review-02.md`;
  recommendation `FIXES STILL REQUIRED`.
- Follow-up regression slice: 74 passed in 40.69s.
- Follow-up full suite: 324 passed in 64.66s.
- Follow-up focused suite: 112 passed in 16.98s.
- Staged loader suite: 3 passed in 1.13s.
- Source/staged SHA-256 hashes match for the bridge, dispatcher, commands,
  lifecycle, identity, adapter, and document protocol modules.
- Focused review 03:
  `docs/reviews/006c-active-document-inspection-code-focused-review-03.md`;
  recommendation `READY FOR REAL GUI SMOKE`, no remaining blockers.
- Final verification after review 03 and readiness-document updates:
  - `git diff --check`: exit 0; ten existing LF-to-CRLF warnings.
  - `uv run ruff check .`: passed.
  - `uv run ruff format --check .`: 54 files already formatted.
  - `uv run pyright`: 0 errors, 0 warnings, 0 informations.
  - `uv run pytest`: 324 passed in 70.26s.
  - `.\scripts\build-freecad-addon.ps1`: passed; refreshed
    `F:\Skill_WORK\CODE\MCP\dist\freecad-addon\OpenCADBridge`.
  - Complete focused suite: 112 passed in 17.30s.
  - Staged fresh-process loader suite: 3 passed in 1.60s.
- Real smoke attempt 01: `FAIL` before bridge execution because a backup under
  FreeCAD's `Mod` discovery tree registered a duplicate workbench. The backup
  was moved outside `Mod`; no production change was required.
- Real smoke attempt 02: loader, commands, observer, listener, handshake,
  dispatcher probe, and no-active-document fixture passed. The first live
  document proved that FreeCAD 1.1.1 document proxies reject `weakref.ref`.
- Runtime remediation: observer-backed strong references are permitted only
  after observer attachment and are cleared by `slotDeletedDocument`.
- Runtime-remediation targeted suite: 60 passed in 6.49s.
- Focused review 04:
  `docs/reviews/006c-active-document-inspection-code-focused-review-04.md`;
  recommendation `FIXES STILL REQUIRED`. It found that an exceptional
  `server.stop()` could skip observer detach and identity clear.
- Exceptional-Stop remediation: every runtime cleanup component is attempted
  independently after global handles are cleared; any failure returns one
  sanitized cleanup result.
- Exceptional-Stop targeted suite: 61 passed in 6.52s.
- Post-remediation full suite: 327 passed in 69.20s.
- Post-remediation focused suite: 159 passed in 45.68s.
- Post-remediation staged loader suite: 3 passed in 1.03s.
- Focused review 05:
  `docs/reviews/006c-active-document-inspection-code-focused-review-05.md`;
  recommendation `READY FOR REAL GUI SMOKE`, no remaining blockers.
- Real smoke attempt 03: loader, commands, observer, listener, handshake,
  dispatcher probe, no-active-document, and observer-backed strong-reference
  activation passed. The first empty-document inspection failed closed because
  neither the App document proxy nor the Gui document proxy exposed a callable
  `isModified()` in FreeCAD 1.1.1.
- Modified-state API probes:
  - `App::Document.isTouched()` remained false after label and object changes,
    so it is not an honest unsaved-document indicator.
  - The active Qt MDI subwindow's `isWindowModified()` changed from false to
    true after the same mutations.
- Runtime remediation: production command wiring now injects a GUI-thread
  modified-state reader backed by the active Qt MDI subwindow. Missing,
  ambiguous, or non-boolean UI state fails closed as a structured inspection
  failure; the read-only adapter retains its document-level fallback for fake
  and non-GUI tests.
- Focused review 06:
  `docs/reviews/006c-active-document-inspection-code-focused-review-06.md`;
  recommendation `FIXES STILL REQUIRED`. It found that the MDI modified flag
  was not proven to belong to the exact App document being summarized.
- Real view-identity probe:
  - `Gui.activeDocument().Document` was the exact active App document proxy.
  - The GUI document's `activeView().graphicsView()` was contained by the
    active MDI subwindow widget.
  - The MDI modified flag remained false before mutation and true after label
    and object mutations.
- View-identity remediation: the production reader now requires both the exact
  GUI-to-App document identity and active-view-to-MDI-widget containment before
  accepting `isWindowModified()`. Any mismatch or unavailable Qt surface fails
  closed. Direct production-reader tests cover mismatched documents, missing or
  ambiguous MDI state, mismatched views, missing APIs, raising getters, and
  non-boolean results.
- Exceptional-Stop coverage now persists simultaneous dispatcher and server
  Stop failures, verifies every other cleanup runs, and verifies repeated Stop
  remains safe.
- Focused review 07:
  `docs/reviews/006c-active-document-inspection-code-focused-review-07.md`;
  recommendation `READY FOR REAL GUI SMOKE`, with no remaining findings.
- Final real FreeCAD smoke:
  - `PASS`, 18/18 controller checks.
  - Runtime: FreeCAD 1.1.1, Python 3.11.14, OCCT 7.8.1, PySide 6.8.3,
    Qt 6.8.3, Windows x86_64.
  - Repeated inspection: 100/100 successes and 100 unique snapshot IDs.
  - Concurrent burst: 8/8 successes with correct correlation and unique
    snapshot IDs.
  - Observer callback used the exact tracked proxy, executed on the GUI thread,
    and invalidated the closed lifecycle.
  - Stop -> Start changed dispatcher generation, identity session ID, document
    ID, and snapshot ID.
  - Non-mutation comparison: all supported observations unchanged.
  - Cleanup: observer detached, listener closed, FreeCAD process exited.
- Evidence:
  `tests/evidence/active-document-inspection/`; 13 JSON files parsed and the
  recorded context-aware scan passed all 14 evidence files with zero unexpected
  matches.

## 19. Remaining-risk Log

- Exact close-during-capture and mid-capture active-switch timing were not
  deterministically reproduced because the bounded adapter capture is one
  serialized GUI-thread operation.
- View types without `activeView().graphicsView()` fail closed in 006C.
- Exact recompute state and undo/transaction state remain `not_observable`.

## 20. Final Readiness Decision

Current gate: `READY TO FREEZE 006C`

Final decision: `PASS`

Freeze gates:

- Real FreeCAD smoke: `COMPLETE / PASS`
- Latest remediated installed add-on replacement: `COMPLETE`
- Evidence scan: `COMPLETE`
- Milestone closeout: `COMPLETE`
- Commit/tag/freeze: `IN PROGRESS`
