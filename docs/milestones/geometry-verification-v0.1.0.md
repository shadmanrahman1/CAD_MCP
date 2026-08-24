# Geometry Verification v0.1.0

Milestone G-03 turns generated CAD from "geometry was produced" into
"CADForge can numerically prove whether the geometry satisfies the DesignSpec"
— and demonstrates that deliberately incorrect geometry is rejected.

## Implemented

- Assertions are contracts: the G-01 closed assertion set
  (`bounding_box`, `wall_thickness`, `hole_count`, `hole_diameter`,
  `hole_spacing`) plus one additive discriminator (`component_count`)
  compiles into a deduplicated VerificationPlan; no second assertion
  document exists and old fixtures remain valid.
- Centralized tolerance policy with two reviewed profiles only:
  `kernel_constructed_dimension` (absolute ±1e-6 mm, inclusive boundary)
  and `discrete_exact`. No tolerance literals scattered in code.
- Three separated responsibilities — measurement (one bounded kernel
  observation pass per generation, deduplicated by target+kind),
  assertion (declarative DesignSpec), evaluation (typed pass/fail/
  not_evaluable results with expected/actual/tolerance/deviation/
  evidence_source).
- Backend-neutral observation types over the pinned build123d-mcp sidecar:
  bounding boxes, volumes, and hole records from upstream's own kernel-backed
  `find_holes()` primitive executed in-session with unrounded serialization;
  a `holes_error` flag makes detector failures `not_evaluable` instead of
  masquerading as geometric failures.
- Deterministic `cadforge.verification-report/0.1` (sorted assertions, no
  timestamps) written as an artifact and linked additively from the frozen
  generation manifest via path/SHA-256/schema/overall-status.
- GenerationResult states: GENERATED_AND_VERIFIED,
  GENERATED_BUT_VERIFICATION_FAILED, GENERATED_BUT_VERIFICATION_INCOMPLETE;
  sidecar death during verification raises the typed
  VERIFICATION_INFRASTRUCTURE_FAILED error and never masquerades as a
  geometric mismatch.
- BRACKET v0.1 benchmark (100×60×10 plate, two Ø5 through-holes at 70 mm
  centers) proving the engine beyond bounding boxes.

## The defining proof

Real runtime evidence (`tests/evidence/generation-backend/g03-smoke.json`):
correct bracket PASSES all eight assertions; an otherwise identical build
with holes at 68 mm against a 70 mm requirement FAILS with
`hole_center_spacing expected {value_mm: 70.0} actual {value_mm: 68.0}
absolute_error 2.0`; both G-02 table parameter sets still PASS through the
generic engine; unsupported assertion kinds are rejected at the DesignSpec
schema boundary; three repeated generations verify deterministically; the
owned process tree was gone after close.

## Honest limitations

Wall thickness is evaluated from the named target's bounding-box Z-span
(recorded as such), not wall analysis. Hole spacing is defined for exactly
two detected holes; other counts are not_evaluable. Volume equality uses the
frozen analytic benchmark with a relative tolerance plus absolute floor.
No GD&T, topology DSLs, interference, assembly semantics, visual review, or
repair loop — those remain deferred to later milestones.

Product version stays 0.8.0; verification freezes as
`geometry-verification-v0.1.0`.
