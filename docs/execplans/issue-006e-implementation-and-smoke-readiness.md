# Issue 006E Implementation And Smoke Readiness

## Purpose

Track implementation, verification, review remediation, staged packaging, and
real-FreeCAD smoke preparation for the approved 006E direct dependency
inspection milestone.

This is a living implementation record. It does not declare the milestone
complete or frozen.

## Frozen baseline

Status: COMPLETE

- Branch: `feat/006e-dependency-inspection`
- Frozen predecessor commit:
  `1275d5fc915f12d69133d7886479d79817a391a3`
- Frozen predecessor tag: `object-summary-inspection-v0.5.0`
- Approved ExecPlan:
  `docs/execplans/issue-006e-dependency-inspection.md`
- Final plan review:
  `docs/reviews/006e-dependency-inspection-plan-focused-review-07.md`
- Plan recommendation: `READY FOR IMPLEMENTATION`
- Pre-implementation worktree contained only the nine approved untracked 006E
  planning, review, and status Markdown files.

## Approved contract

Status: COMPLETE

- Internal method: `document.get_dependency_graph`
- Params: present exact `{}`
- Target: implicit active document
- Result: frozen `DependencyGraphSummary` unchanged
- Schema: `dependency-graph/0.1`
- Direction: `dependent_to_dependency`
- Relation: `depends_on`
- Nodes: maximum 500
- Edges: maximum 2,000
- Response line: maximum 65,536 bytes including newline
- Attempts: exactly two maximum
- Cursor: unsupported
- Public MCP tool: none
- Mutation: none

## Scope and non-goals

Status: COMPLETE

006E inspects only stable default direct `source.OutList` membership. It does
not inspect or claim containment, grouping, feature order, Body/Origin
ownership, App::Link cause, expression cause/value, transitive relationships,
Shape, geometry, topology, placement, arbitrary properties, design intent, or
mutation.

## Work packages

- 006E-A protocol request and method registration: COMPLETE
- 006E-B frozen graph result integration: COMPLETE
- 006E-C trusted bounded dependency capture: COMPLETE
- 006E-D candidate and target cleanup leases: COMPLETE
- 006E-E ordering, truncation, and exact bytes: COMPLETE
- 006E-F prepared graph wrapper: COMPLETE
- 006E-G dispatcher and bridge integration: COMPLETE
- 006E-H lifecycle/callback integration: COMPLETE
- 006E-I packaging and loader support: COMPLETE
- 006E-J ADR and implementation documentation: COMPLETE
- 006E-K complete tests: COMPLETE
- 006E-L automated verification: COMPLETE
- 006E-M independent review/remediation: COMPLETE
- 006E-N real-smoke preparation: COMPLETE

## File inventory

Status: COMPLETE

Production touchpoints:

- `packages/protocol/opencad_protocol/dependency_inspection.py`;
- `packages/protocol/opencad_protocol/__init__.py`;
- `apps/freecad_addon/OpenCADBridge/dependency_cleanup.py`;
- `apps/freecad_addon/OpenCADBridge/dependency_graph_adapter.py`;
- `apps/freecad_addon/OpenCADBridge/document_lifecycle.py`;
- `apps/freecad_addon/OpenCADBridge/gui_dispatcher.py`;
- `apps/freecad_addon/OpenCADBridge/bridge_server.py`;
- `apps/freecad_addon/OpenCADBridge/commands.py`;
- `scripts/build_freecad_addon.py`;
- `scripts/validate_dependency_inspection_evidence.py`;
- `docs/adr/ADR-0003-prepared-inspection-generation-state.md`;
- `docs/adr/ADR-0004-dependency-inspection.md`.

Test touchpoints:

- `tests/test_dependency_inspection_protocol.py`;
- `tests/test_dependency_cleanup.py`;
- `tests/test_dependency_graph_adapter_fake.py`;
- `tests/test_dependency_graph_bridge.py`;
- `tests/test_validate_dependency_inspection_evidence.py`;
- focused lifecycle, dispatcher, command, packaging, and scope-guard tests.

Public MCP server/tools and `packages/freecad_adapter` remain out of scope.

## Protocol status

Status: COMPLETE

The frozen graph result remains unchanged. The strict fieldless request model,
method constant, exports, bridge validation, and dispatcher defense-in-depth
validation are implemented.

## Dependency adapter status

Status: COMPLETE

The GUI-thread adapter performs exactly two bounded attempts, accepts only
exact built-in list/tuple `OutList` values, uses indexed extraction, validates
same-document targets, and returns only the frozen graph or structured domain
errors.

## Lifecycle and callback status

Status: COMPLETE

Every valid current-generation object-change callback advances the generation
revision. Only `Name` invalidates the object identity entry. Wrong-thread and
ambiguous callbacks remain fail closed.

## Identity and provisional-handle status

Status: COMPLETE

Candidate nodes reuse the 006D prepared object batch. Same-document targets
outside the candidate prefix receive bounded lifecycle proof but no object ID.
No second identity map or edge identity was added.

## Cleanup-lease status

Status: COMPLETE

Candidate and target one-shot leases cover pre-batch, recoverable delegated
handoff, active-batch, inner-change, graph-wrapper, dispatcher handoff,
conflict, timeout, Stop, and abandonment cleanup ownership.

## Prepared completion status

Status: COMPLETE

The graph wrapper delegates the existing coordinator/base/next state and gates
exactly one inner discard or release operation through the target lease. It
adds no lock or commit path.

## Bounds and truncation status

Status: COMPLETE

Native-prefix node selection, ID-sorted wire nodes, canonical edges, node-first
then edge-prefix exact-byte fitting, and final retained-source omission
arithmetic are implemented.

## Bridge integration status

Status: COMPLETE

The sole new internal method is statically registered. Invalid params are
rejected before operation lookup, queue insertion, Qt emission, adapter
execution, or identity access. Domain and infrastructure envelope contracts
remain separate.

## Packaging status

Status: COMPLETE

Both new add-on modules and the request protocol module are included in clean
staged builds. Fresh-process package imports and source/staged SHA-256 parity
are covered.

## Test matrix

Status: COMPLETE

Required groups:

- request/protocol and canonical wire;
- direct dependency semantics and forbidden getters;
- identity and lifecycle;
- deterministic ordering and truncation arithmetic;
- two-attempt stability and relation-read bounds;
- cleanup ownership and prepared races;
- bridge/envelope compatibility;
- exact byte writer behavior;
- frozen 006C/006D regressions;
- packaging/loader and source/staged parity;
- scope guards and pending-evidence validation.

Focused verification completed before the full gate:

- dependency protocol: 11 passed;
- dependency adapter, cleanup, and lifecycle: 24 passed;
- bridge/adapter/cleanup/commands: 57 passed;
- dispatcher: 27 passed;
- packaging: 11 passed;
- evidence validator: 7 passed.

## Independent review log

Status: COMPLETE

Review 01:

- file: `docs/reviews/006e-dependency-inspection-code-review-01.md`;
- contexts: two fresh read-only senior reviewers;
- recommendation: `FIX BEFORE REAL GUI SMOKE`;
- findings: three High, five Medium, one Low;
- confirmed strengths: direct exact `OutList` semantics, graph arithmetic,
  deterministic ordering, envelope split, coordinator reuse, packaging parity,
  and narrow scope.

Focused Review 02:

- file:
  `docs/reviews/006e-dependency-inspection-code-focused-review-02.md`;
- context: a fresh read-only senior reviewer that did not implement the code;
- recommendation: `READY FOR REAL GUI SMOKE`;
- findings: no Critical, High, Medium, or Low findings;
- independent tests: 11 adapter, one saturated bridge, four dispatcher cleanup,
  and four evidence-validator regressions, all passed;
- verdict: Review 01 H1-H3 and M1-M5 are resolved.

## Finding remediation log

Status: COMPLETE

Review 01 remediation:

- H1: candidate handles are enrolled one at a time immediately after each
  successful probe; partial-probe failure now clears the first provisional
  strong reference exactly once.
- H2: evidence graph responses now validate through frozen
  `InspectionResultEnvelope` and `DependencyGraphSummary`; native-index
  relation fingerprints independently reproduce returned edges and omission
  counts; exact high-node/high-edge claims and adjacent real response
  candidates are required.
- H3: saturated pre-handler classification now shares method-specific exact
  params validation; invalid dependency params retain
  `INVALID_DISPATCH_PARAMS`, while valid requests receive `BRIDGE_BUSY`.
- M1: active-document switch and getter instability use the approved
  `object_collection_unstable` terminal code; disappearance remains
  `document_closed`.
- M2: production-constant tests cover 500/501 nodes, 500/501 references per
  source, 4,096/4,097 references per phase, 2,000/2,001 edges, 65,536/65,537
  writer bytes, combined omissions, and 16,384 references across two attempts.
- M3: real `GraphPreparedStateChange` wrappers now cross dispatcher success,
  conflict, executing timeout, Stop, abandonment, and repeated mixed cleanup
  paths.
- M4: callback tests prove revision advancement for `Label`, unrelated, and
  `Name` changes; only `Name` rotates the affected object identity.
- M5: sanitation rejects absolute Windows paths on any drive.
- L1: formatting and final gate recording are complete.

Additional ownership hardening found during remediation:

- candidate batch handoff now remains recoverable until selected prepared-batch
  construction succeeds;
- preparation and selection failures retain one exact cleanup owner and commit
  no IDs;
- wrapper/result construction, rejected handoffs, final revalidation, and
  partial probing all have direct fault-injection regressions.

## Automated verification log

Status: COMPLETE

First complete gate:

- `uv run ruff check .`: PASS;
- `uv run ruff format --check .`: initially identified six files;
- `uv run pyright`: PASS, 0 errors;
- `uv run pytest -q`: 454 passed, one brittle ADR line-wrap assertion failed.

Remediation:

- formatted the six identified files;
- changed the ADR guard to check the documented transition tokens without
  depending on Markdown wrapping.

Complete gate before Review 01:

- `uv run ruff check .`: PASS in 0.112 seconds;
- `uv run ruff format --check .`: PASS, 74 files in 0.124 seconds;
- `uv run pyright`: PASS, 0 errors in 6.685 seconds;
- `uv run pytest -q`: PASS, 455 tests in 82.21 seconds.

Staged verification:

- two clean builds: PASS in 0.937 seconds;
- complete staged manifests: 32 files each, zero differences;
- fresh `python -S` staged-only imports: PASS in 0.340 seconds;
- source/staged SHA-256 parity: PASS, 32 files, zero mismatches.

Final post-remediation and post-Review-02 gate:

- `git diff --check`: PASS in 0.081 seconds;
- `uv run ruff check .`: PASS in 0.079 seconds;
- `uv run ruff format --check .`: PASS, 74 files in 0.078 seconds;
- `uv run pyright`: PASS, 0 errors in 5.379 seconds;
- `uv run pytest -q`: PASS, 482 tests in 114.89 seconds
  (115.845 seconds wall time);
- focused 006E suite: PASS, 146 tests in 37.12 seconds
  (39.224 seconds wall time);
- frozen 006D/shared suite: PASS, 140 tests in 25.69 seconds
  (26.833 seconds wall time);
- frozen 006C/shared suite: PASS, 259 tests in 19.93 seconds
  (21.280 seconds wall time);
- packaging/loader suite: PASS, 11 tests in 1.72 seconds
  (2.557 seconds wall time).

Final staged verification:

- two clean builds: PASS, 32 files each; build durations 0.476 and 0.142
  seconds, 1.333 seconds total;
- build-manifest comparison: PASS, zero differences;
- staged-only package import with repository paths absent: PASS;
- add-on package and no-`__file__` entry-loader regressions: PASS, four tests in
  1.44 seconds;
- source/staged SHA-256 parity: PASS, 32 files, zero mismatches;
- backup-like directory scan under `dist`: PASS, zero matches.

Warnings:

- no Ruff, format, Pyright, pytest, build, loader, or parity warnings;
- any Git line-ending notices were informational only and did not produce a
  diff-integrity failure.

Evidence preparation at the static gate:

- pending inventory: 27 JSON files plus one report, covering both the approved
  ExecPlan inventory and the owner's granular smoke-artifact inventory;
- `--allow-pending`: PASS;
- strict freeze validation: correctly BLOCKED by all 28 pending artifacts.

## Work-artifact reconciliation

Status: COMPLETE

The approved plan reconciled K002, draft K003/K004, S003, B002/B003, and
project-control/superseded sources. After production stabilization, the latest
relevant K002 capability map, Cycle 3 project control, risk register,
dependency map, superseded-status register, and B003 validation/capture
protocol were consulted again.

They confirm:

- dependency inspection remains `M0_OBSERVE`;
- public-source FreeCAD API presence is not pinned-runtime validation;
- synthetic fixtures, exact environment pins, non-mutation evidence, strict
  negative validation, and independent review remain promotion gates;
- absolute artifact paths and unsupported PASS claims must fail validation;
- real FreeCAD evidence remains human-witnessed and cannot be fabricated.

All Work sources remain advisory. No Work artifact, schema, generated pack,
archive, or office file is imported.

## Real-runtime risks

Status: COMPLETE

- exact FreeCAD 1.1.1 `OutList` concrete type;
- direct/non-recursive indexed behavior;
- weak/strong proxy-reference cleanup;
- outside-prefix target membership and wrapper identity;
- callback thread/order/property names;
- dense-capture latency and timeout/Stop behavior;
- non-mutation and listener/observer cleanup.

The risk inventory and corresponding runbook coverage are complete. The
authorized pinned-runtime gate resolved these risks as recorded below and in
the final evidence and runtime review.

Runtime attempt 01:

- status: FAIL;
- first live `Part::Feature` fixture failed closed with
  `object_lifecycle_unavailable`;
- document lifecycle remained available while object lifecycle became
  unavailable before list/graph inspection;
- listener, observer, and FreeCAD process cleanup completed;
- sanitized failure evidence:
  `tests/evidence/dependency-inspection/failed-attempts/attempt-01-object-lifecycle.json`;
- classification: confirmed runtime production defect pending callback-order
  root-cause analysis and narrow remediation.

Runtime remediation 01:

- root cause: FreeCAD 1.1.1 emits `slotChangedObject(..., "Label")` before
  `slotCreatedObject` for a newly added object;
- prior behavior treated the valid pre-create change as an unmatched stale
  callback and failed object lifecycle closed;
- narrow fix: an owner-thread change for an unregistered live proxy registers
  the document/object before applying the revision change, and the subsequent
  create callback is idempotent for the exact same live proxy/document;
- mismatched duplicate registrations still fail closed;
- regression:
  `test_real_freecad_change_before_create_order_registers_once_and_stays_available`;
- focused lifecycle/listing/dependency/command slice: 78 passed.

Focused Review 03:

- file:
  `docs/reviews/006e-dependency-inspection-code-focused-review-03.md`;
- recommendation: `FIX BEFORE REAL GUI SMOKE`;
- findings: two High and one Medium;
- H1: unmatched late changes could revive deleted or closed proxies;
- H2: duplicate create acceptance lacked one-shot pre-create provenance;
- Medium: stale, duplicate, membership, wrong-thread, and cleanup regressions
  were incomplete.

Runtime remediation 02:

- exact membership requires the document to remain in
  `FreeCAD.listDocuments()` and `document.getObject(Name)` to return the exact
  proxy;
- immutable generation state records only the lifecycle epochs awaiting one
  create confirmation;
- the exact subsequent create consumes that provenance once;
- ordinary duplicate, repeated, orphaned, deleted, closed, absent-membership,
  and mismatched callbacks fail object capability closed;
- wrong-thread changes fail closed without proxy dereference;
- focused lifecycle, identity, listing, graph, command, and dispatcher slice:
  122 passed.

Focused Reviews 04-07:

- Review 04 found stale retained-membership and same-name wrapper ambiguity;
- Review 05 found closed-document lazy resurrection, unproven tombstone reuse,
  stale internal-name provenance, and unsafe 500-entry FIFO eviction;
- Review 06 reproduced stale pre-close handles, delayed same-proxy document
  create, renamed deleted-proxy revival, and missing membership enforcement;
- Review 07 reproduced inspection-time exact tombstone/candidate bypasses and
  loss of retired document provenance after a valid replacement;
- each review recommended `FIX BEFORE REAL GUI SMOKE`, so no rebuilt add-on was
  installed between those findings.

Runtime remediation 03:

- generation state now retains exact closed-document, deleted-object, and
  recreate-candidate references under one bounded fail-closed ownership model;
- pre-close handles require the exact current immutable state and cannot commit
  after a close transition;
- document replacement consumes only the pending closed-name transition while
  retired exact document references remain authoritative until generation
  teardown;
- deleted-object tombstones remain after successful recreation, with only their
  one-shot `pending_recreate` state consumed;
- exact tombstone/candidate checks run before mutable proxy `Name` or `Document`
  classification in callback, create, lazy probe, and prepared-identity paths;
- matching LIVE change callbacks require explicit exact membership proof;
- successful `Name` callbacks atomically update lifecycle provenance and reject
  record, tombstone, and candidate ambiguity;
- provenance exhaustion fails the affected lifecycle capability closed without
  eviction;
- non-weak fallback references are explicitly released on document close,
  capability failure, and generation teardown;
- full automated gate: 511 passed in 96.31 seconds;
- targeted lifecycle/identity/adapter slice: 113 passed in 9.15 seconds;
- Ruff, format check, and Pyright: PASS.

Runtime validation 02:

- fresh installed staged add-on: 32 source files with zero staged/installed
  code differences;
- environment: FreeCAD 1.1.1, Python 3.11.14, OCCT 7.8.1, PySide 6.8.3,
  Qt 6.8.3, Windows 11 x86_64;
- default `OutList`: exact built-in `list`, indexed, direct, and
  non-recursive;
- ordinary semantic fixtures, identity lifecycle, callback handling,
  no-active-document, and Stop/Start: PASS;
- repeated requests: 100/100 success, stable document/object identities,
  unique snapshots, no deadlock;
- concurrent burst: 12/12 success with exact correlation and no deadlock;
- high-node fixture: 500 returned nodes from 501 native objects in
  1,333.056 ms;
- high-edge construction: 2,001 direct native relations, with 466 returned
  before the response-byte ceiling and 1,535 honestly omitted;
- measured adjacent response sizes: 65,514 bytes accepted and 65,636 bytes
  rejected;
- the wire-byte ceiling necessarily precedes the 2,000-edge ceiling for the
  frozen verbose edge schema, so the 2,000/2,001 edge cap remains proven by
  deterministic automated boundary tests and is recorded as
  `not_reproduced` in pinned runtime evidence;
- supported before/after observations: identical, with no mutation detected;
- old-generation callback/result isolation, wrong-thread fail-closed behavior,
  repeated Stop, and subsequent restart: PASS;
- final FreeCAD process, listener, and credential-controller counts: zero;
- evidence inventory: 27 JSON files plus one manual report;
- strict evidence validator: PASS;
- evidence-validator regressions: 11 passed.

Final automated release gate:

- `git diff --check`: PASS;
- `uv run ruff check .`: PASS;
- `uv run ruff format --check .`: PASS, 74 files;
- `uv run pyright`: PASS, zero errors, warnings, or information messages;
- `uv run pytest -q`: PASS, 512 tests in 101.52 seconds;
- two staged builds: PASS, 32 files each with zero manifest differences;
- packaging/loader: PASS, 11 tests;
- source/staged parity: 32 files, zero mismatches;
- staged/installed code parity: 32 files, zero mismatches;
- backup-like directories under `dist`: zero.

## Smoke-readiness checklist

- Complete production implementation: COMPLETE
- Full automated verification: COMPLETE
- Independent code review: COMPLETE
- Review remediation: COMPLETE
- Two clean staged builds: COMPLETE
- Staged-only loader validation: COMPLETE
- Source/staged parity: COMPLETE
- Real-FreeCAD runbook: COMPLETE
- Pending evidence scaffolding: COMPLETE
- Installed add-on replacement: COMPLETE
- Runtime evidence: COMPLETE, STRICTLY VALIDATED
- Real FreeCAD smoke: PASS
- Milestone freeze: COMPLETE
- Commit/tag: COMPLETE, `dependency-inspection-v0.6.0`

## Final readiness decision

Status: COMPLETE AND FROZEN

Current gate:

```text
006E FROZEN
```

Explicit post-gate state:

- request/protocol: COMPLETE
- dependency capture: COMPLETE
- lifecycle integration: COMPLETE
- cleanup leases: COMPLETE
- prepared wrapper: COMPLETE
- identity behavior: COMPLETE
- bounds/truncation: COMPLETE
- byte enforcement: COMPLETE
- bridge integration: COMPLETE
- packaging: COMPLETE
- automated verification: COMPLETE
- independent review: COMPLETE
- staged readiness: COMPLETE
- smoke preparation: COMPLETE
- installed add-on replacement: COMPLETE
- runtime evidence: COMPLETE
- real FreeCAD smoke: PASS
- final runtime review: `READY TO FREEZE 006E`
- milestone freeze: COMPLETE
- commit/tag: COMPLETE, `dependency-inspection-v0.6.0`

Final runtime review:

- file:
  `docs/reviews/006e-dependency-inspection-runtime-review-03.md`;
- Critical findings: none;
- High findings: none;
- Medium findings: none;
- Low findings: none;
- recommendation: `READY TO FREEZE 006E`.
