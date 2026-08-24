# Issue G-05 Parametric Recipe Library

## Current gate

```text
ALL GATES PASSED - READY TO FREEZE G-05
```

## Gate history

| Gate | Result |
| --- | --- |
| Plan review 01 (fresh context) | `FIX PLAN BEFORE IMPLEMENTATION`: mounting_plate family collision, under-cited Cadless steps/05.py, spacer family naming |
| Plan re-review (fresh context) | `READY FOR IMPLEMENTATION` |
| Implementation + real benchmark | 9 families; first runs exposed fixture/recipe defects fixed iteratively; final run 18/18 PASS |
| Code review 01 (fresh context) | `FIX BEFORE REAL RECIPE SMOKE`: HIGH enclosure boss claims without geometry; stand slot guard; census sort; registry eagerness; cleanup |
| Code review remediation + re-run | all applied; re-review caught three stale-doc/harness gaps -> remediated; smoke re-run PASS 18/18 on final code |
| Freeze review (fresh context) | `READY TO FREEZE G-05` with only LOW/SUGGESTION notes |

Predecessor: `311ec3e6954e9b20dd5bc7b6244d3e614e1e00af` (G-04, tag
`preview-repair-v0.1.0`); implementation branch
`feat/g05-parametric-recipe-library`. Product stays 0.8.0; freeze tag
`recipe-library-v0.1.0`.

## Objective

Expand from two demo recipes to a curated, validated library of NINE
parametric families — every recipe parameter-first, kernel-verified,
previewed, provenance-tracked, and benchmarked with canonical + alternate
parameter sets through the real pinned sidecar.

## Validated library target (9 total)

| Recipe ID | Family | Origin | Key verified dimensions |
| --- | --- | --- | --- |
| table/0.1 (existing) | table | native | bbox 3-axis, thickness, leg census, volume |
| bracket/0.1 (existing) | bracket | native | bbox, thickness, hole count/diameter/spacing, volume |
| spacer-adapter/0.1 | spacer_adapter | native tube | OD bbox, bore cylinder diameter, wall via volume, length |
| mounting-plate/0.1 | mounting_plate | Cadless panel-mount-plate (MIT, adapted source incl. steps/05.py corner-hole pattern) | bbox, thickness, 4-hole count+dia, volume |
| flange/0.1 | flange | native | OD bbox, bore cylinder dia, bolt hole count/dia, bolt-circle radius, thickness, volume |
| pulley/0.1 | pulley | native | OD bbox, width, bore dia, groove via volume, validity |
| device-stand/0.1 | device_stand | native | base bbox, panel bbox, slot cutter bbox, volume, validity; lean angle NOT numerically asserted in v0.1 (documented) |
| electronics-enclosure/0.1 | electronics_enclosure | Cadless project-box (MIT, adapted source: hollow-from-top) | outer bbox, cavity cutter bbox, volume; bosses and pilot holes deferred to G-06 |
| phone-case/0.1 | phone_case | native recessed-pocket lip | outer bbox, pocket cutter bbox, camera cutter bbox, volume, validity |

## DesignSpec additive extensions (minimal, reviewed)

1. `bounding_box` assertion gains OPTIONAL `target_component: str` — absent
   means assembly target exactly as today (backward compatible). Enables
   verifying registered semantic cutters/parts by name.
2. New generic assertion kind `cylindrical_diameter_present`
   `{target_component, diameter_mm, minimum_count}` — kernel-backed presence
   of cylindrical faces of a given diameter on a named part. Justified by
   three families (spacer bore, flange bore+bolt holes, pulley bore).
3. New generic assertion kind `hole_center_radius`
   `{target_component, radius_mm}` — all detected holes on the target lie
   within tolerance of the given radius about the Z axis (flange bolt
   circle; future radial patterns).
4. FAMILIES vocabulary additions: `device_stand`, `electronics_enclosure`,
   `spacer_adapter` (additive).

No other schema changes; recipe-specific geometry stays in typed recipe
parameters per the frozen rule.

## Engine additions

- Observation snippet extends per-part payload with a bounded cylinder-face
  census (`"cylinders": [{"radius_mm": r, "face_count": n}, ...]`,
  deduplicated by exact float, capped at 32 entries) parsed into
  observations.
- compile_plan maps the new kinds and honours optional bounding-box targets;
  evaluator implements the two new kinds under existing tolerance profiles
  (kernel_constructed_dimension for radii/diameters, discrete for counts).
- Recipes may register semantic cutters/bosses as named parts so their
  intended dimensions are measured as produced geometry (registered cutter
  solids are consumed by booleans but remain observable named session
  objects).

## Registry/catalog (`recipes/__init__.py` extension)

Recipe gains: version, description, origin metadata block (native or the
adapted-source provenance JSON), license identifier. New `catalog()` returns
deterministically ordered typed entries exposing id/version/family/
parameters/units/description/supported outputs/provenance/license — internal
discovery only (no public MCP change). Registry tests enforce unique
ids/versions, non-empty provenance, known licenses, family membership.

## Feasibility (fail before generation)

Per-recipe deterministic guards (examples): phone case clearance/wall > 0,
camera aperture inside envelope, lip fits; enclosure wall*2 < length/width,
boss positions inside cavity; flange bore < OD, bolt circle between bore and
OD rim with hole clearance; pulley bore < OD, groove depth < (OD/2 − bore/2);
spacer bore < OD; plate holes fit inside footprint. Violations raise the
typed RECIPE_INFEASIBLE error.

## Benchmark harness

`scripts/run_g05_recipe_benchmark.py`: one warm managed sidecar lifecycle;
for each validated recipe run canonical + alternate sets end-to-end
(generate → verify → preview); record per-case status, durations
(generation/verification), artifact hashes/sizes, preview sha, repair count
(must be 0 for all canonical cases), manifest consistency; writes sanitized
`tests/evidence/generation-backend/g05-benchmark.json`. Pass criteria:
100% generation success, 100% required verification pass, previews present,
manifest consistency, zero repairs.

## Explicit non-goals

G-06 assemblies/joints/multi-part mating; G-07 perturbation platform;
public MCP generation tool; LLM/vision anything; FreeCAD; fan assembly
(blade/hub deferred if not clean); interactive viewer.

## Family-registry migration decision (pinned)

`bracket/0.1` currently registers families `{bracket, mounting_plate}`. With
the new `mounting-plate/0.1` claiming `mounting_plate`, selection would
become import-order dependent. Decision: bracket/0.1 DROPS `mounting_plate`
and keeps exactly `{bracket}`; the new recipe owns `mounting_plate`. Frozen
G-02/G-03/G-04 tests select bracket by family `bracket`, so behavior is
unchanged; a regression test pins that `select(family="mounting_plate")`
returns `mounting-plate/0.1` and `select(family="bracket")` returns
`bracket/0.1`. Spacer family is canonicalized as `spacer_adapter` (legacy
`spacer`/`adapter` vocabulary stays valid in DesignSpec FAMILIES but no
recipe claims them in G-05).

## Known engine limitation (documented)

`find_holes()` hole observations are collected for the assembly target only
(one `hole_target` per observation pass). Hole-family assertions
(`hole_count`, `hole_diameter`, `hole_spacing`, `hole_center_radius`) are
therefore evaluated against the assembly target; pointing them at other
named components yields honest `not_evaluable` results rather than hidden
passes. Generalizing per-part hole observation is deferred until a recipe
family requires it.

## Freeze conditions

Full gates green; fresh code review READY FOR REAL RECIPE SMOKE; full real
benchmark matrix PASS (18 cases minimum); strict evidence validated; fresh
freeze review READY TO FREEZE G-05; commit
`feat(generate): add validated parametric recipe library`; tag
`recipe-library-v0.1.0`; clean tree; no push.
