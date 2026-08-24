# Issue G-03 Geometry Measurement and Verification

## Current gate

```text
CODE REVIEW REMEDIATED - READY FOR REAL VERIFICATION SMOKE
```

Predecessor: `22c1ccc56d4543784a1e4553dadda7c1563da8b5` (G-02, tag
`generation-backend-v0.1.0`) on branch `feat/g02-reused-generation-backend`;
implementation branch `feat/g03-geometry-verification`. Product package stays
0.8.0; the verification capability freezes as `geometry-verification-v0.1.0`.

## Gate history

| Gate | Result |
| --- | --- |
| Plan review 01 (fresh context) | `FIX PLAN BEFORE IMPLEMENTATION`; precision contract, spacing rule, failure mapping, evidence-honesty gaps closed in this plan |
| Plan re-review (fresh context) | `READY FOR IMPLEMENTATION` |
| Implementation + real smoke | verification engine, bracket benchmark, negative fixtures; smoke 8/8 including wrong-spacing FAIL proof |
| Code review 01 (fresh context) | `FIX BEFORE REAL VERIFICATION SMOKE`: HIGH swallowed find_holes failures masquerading as geometric fails; MEDIUM unimplemented VERIFICATION_INFRASTRUCTURE_FAILED state and broken runbook reference; LOW findings |
| Code review 01 remediation | snippet emits a holes_error flag mapped to not_evaluable for every hole assertion (no partial-list masquerade); VERIFICATION_INFRASTRUCTURE_FAILED code added and observe-phase transport errors wrapped; runbook redirected to the g03 runner; volume tolerance floor serialized into reports; kernel payload parse errors typed; thickness-target guard for component-less specs; census evidence label made honest (`registry_targets_census`); run-name collision probe generalized per assembly target; dead test helper removed |

## Report warnings note

Report `warnings` carry not_evaluable reasons; the upstream validity gate
note lives verbatim in `measurement_provenance.validity_note`.

## Objective

Assertions become contracts: CADForge numerically proves whether generated
geometry satisfies DesignSpec requirements and deliberately rejects wrong
geometry. Correct geometry must PASS; intentionally incorrect geometry must
FAIL with expected/actual/tolerance/deviation evidence.

## Core decision: no second assertion document

G-01's existing closed assertion set already covers this milestone:
`bounding_box`, `wall_thickness`, `hole_count`, `hole_diameter`,
`hole_spacing`, plus one additive discriminator extension `component_count`
(name prefix + integer count) needed for semantic leg/component counting.
That is the only DesignSpec change; fully backward compatible (new
discriminator, old fixtures untouched). Discriminator additions do NOT bump
`cadforge.design-spec/0.1`. B-Rep validity remains an infrastructure-level
check recorded in every report; volume equality remains the service-level
analytic benchmark exactly as frozen in G-02.

## Precision contract for hole observations

The measurement snippet serializes UNROUNDED float values from the raw
`find_holes()` records produced inside the execute session. The upstream
MCP `find_holes` TOOL rounds every value to four decimals and must never be
used as the observation source under the ±1e-6 mm tolerance policy.
A regression test with a diameter not representable at four decimals
(e.g. 5.00003) pins this contract.

## Hole-spacing semantics

`hole_spacing` is defined ONLY for exactly two detected holes in the
asserted target (center-to-center Euclidean distance). Any other count makes
the spacing assertion `not_evaluable` rather than guessing a pairing rule.

## Infrastructure versus geometric failure mapping

- Missing named target / missing holes when required / malformed observation:
  affected assertions become `not_evaluable` (overall `not_verified`);
  census-style absence during generation keeps its existing typed errors.
- Sidecar death/timeout during verification: new
  `VERIFICATION_INFRASTRUCTURE_FAILED` result state backed by a new
  GenerationErrorCode; never reported as geometric mismatch.
- The G-02 legacy hard-abort path (`DIMENSION_MISMATCH` raised from the
  service for table checks) is RETIRED for table: mismatches now produce a
  FAIL report and `GENERATED_BUT_VERIFICATION_FAILED`; artifacts are kept.
  The analytic volume equality check moves into the report as a benchmark
  assertion evaluated like any other (status fail on deviation).

## Evidence-source honesty

Each assertion result records the actual observation kind used (for example,
wall thickness is evaluated from the deduplicated bounding-box Z-span of the
named target, recorded as such) so reports never imply measurements that did
not happen. Observed values are guarded finite and negative zero is
normalized to zero for deterministic serialization.

## Architecture (three separate responsibilities)

- **Measurement** (`observations.py`, backend adapter): what geometry exists.
  One bounded observation pass per generation, deduplicated: a single bbox
  observation on a named target serves length/width/thickness assertions;
  hole observations come once per part from upstream's own kernel-backed
  `find_holes()` analysis primitive executed inside the sandboxed session via
  a fixed server-authored measurement snippet (`json`/`math` are allowlisted
  imports; verified against pin af2abe9). No source-value masquerading:
  everything is measured from produced B-Rep.
- **Assertion** (G-01 spec + `plan.py` compiler): what was required. The
  compiler maps each declarative assertion to required observations
  (deduplicated by target+kind) without embedding policy in recipes.
- **Evaluation** (`evaluator.py`): whether actual satisfies expected under
  the centralized tolerance model, producing typed per-assertion results.

## Centralized tolerance policy (`tolerance.py`)

Two reviewed profiles; nothing else:

- `kernel_constructed_dimension`: absolute ±1e-6 mm for directly constructed
  dimensions measured from B-Rep (bbox spans, thickness, diameters,
  center-to-center spacing). Boundary semantics documented: |error| <= T
  passes (inclusive); |error| > T fails.
- `discrete_exact`: counts and validity (integer equality).

No relative tolerances in G-03. No tolerance literals scattered in code.

## Status vocabulary and fail-closed aggregation

Assertion status: `pass` | `fail` | `not_evaluable`.
Report overall status: `pass` only when every compiled assertion passes;
any `fail` -> overall `fail`; any `not_evaluable` (missing/malformed/
unsupported observation) -> overall `not_verified`. Infrastructure failures
(sidecar death during verification) raise typed VERIFICATION_INFRASTRUCTURE
errors and never masquerade as geometric mismatch. GenerationResult gains
explicit states: GENERATED_AND_VERIFIED, GENERATED_BUT_VERIFICATION_FAILED,
VERIFICATION_INFRASTRUCTURE_FAILED (GENERATION_FAILED unchanged).

## Verification report contract

`cadforge.verification-report/0.1`, deterministic content: schema version,
design id, recipe id, ordered assertion results (assertion_id derived from
kind+index), each with kind/target/expected{value,unit}/actual/tolerance/
absolute_error/status/evidence_source; summary counts; warnings (verbatim
upstream gate notes); measurement provenance (backend name/pin,
build123d/OCP versions, mesh_check note). No timestamps inside the
deterministic body; the manifest records the report artifact path, SHA-256,
schema version, and overall status as an ADDITIVE field on the existing
`cadforge.generation-manifest/0.1` (option A: referenced artifact; old
manifests remain valid). Units: canonical millimetre internally, explicit
unit fields serialized; incompatible units are a compile-time rejection.

## Bracket benchmark (family `bracket`, recipe v0.1)

Plate Box(length, width, thickness) minus two symmetric cylinders along the X
centerline at +/-spacing/2. Parameters: length, width, thickness,
hole_diameter, hole_center_spacing (defaults 100/60/10/5/70). Required
assertions exercised end-to-end: bounding_box, wall_thickness(=thickness),
hole_count=2, hole_diameter=5, hole_spacing=70, all through the generic
engine. Negative fixture uses identical recipe values but a spec expecting
70 mm spacing against 68 mm geometry: must FAIL with deviation evidence.
Additional synthetic negative evaluation tests cover wrong size/diameter/
count/unsupported-kind without corrupting production recipes.

## Reuse decisions

- Upstream `find_holes()` recognition: REUSED (kernel truth, no duplicate
  cylinder-scanning logic).
- Upstream `measure` tool: REUSED for bbox/volume/topology.
- Upstream `validate`: REUSED for B-Rep validity incl. honest mesh_check
  depth reporting.
- jdilla AgentCAD metrics / CAD Skills inspection helpers: NOT imported;
  upstream coverage is sufficient (recorded to prevent re-litigation).

## Explicit non-goals

No viewer/visual critique, repair loop, GD&T, face/edge selector DSLs,
interference, assembly semantics, arbitrary verification Python, LLM/vision
judgment, public MCP surface changes, sidecar-security redesign, native
FreeCAD work. Recipe coverage does not expand beyond the bracket benchmark
required to prove the engine; negative fixtures never corrupt production
recipes (assertions carry literal values, so a spec expecting 70 mm against
68 mm geometry is expressible today).

## Work packages

A assertion extension (`component_count`) - B tolerance policy -
C plan compiler - D observation types - E adapter hole/bbox observation -
F evaluator - G report - H service integration + result states -
I manifest additive field - J table migration onto the engine -
K bracket fixture - L negative fixtures - M smoke harness + strict evidence -
N docs/reviews.

## Freeze conditions

Full automated gates green; fresh code review `READY FOR REAL VERIFICATION
SMOKE`; real positive+negative smoke through the pinned sidecar (table
default/alt PASS, correct bracket PASS, wrong-spacing bracket FAIL with
evidence; unsupported assertion kinds are rejected at the DesignSpec schema
boundary — the evaluator's unsupported-kind branch remains fail-closed
defense in depth); strict evidence validated; fresh freeze review
`READY TO FREEZE G-03`; commit `feat(verify): add geometry assertion engine`;
tag `geometry-verification-v0.1.0`; clean tree; no push.
