# Issue G-06 Assemblies and Component Relationships

## Current gate

```text
CODE REVIEW REMEDIATED - AWAITING REAL ASSEMBLY SMOKE (ENVIRONMENTAL BLOCKER)
```

Predecessor: `3975afa2a1c7370de876478cb6a70983a5ea5f28` (G-05, tag
`recipe-library-v0.1.0`); implementation branch
`feat/g06-assemblies-component-relationships`. Product stays 0.8.0; freeze tag
`assembly-generation-v0.1.0`.

## Objective

PART ≠ ASSEMBLY. Extend the frozen generation stack so assemblies are built
from component instances with deterministic placements, a small closed
relationship allowlist, assembly-level verification, previews, provenance,
and multi-part export — without a constraint solver, kinematics, or collision
engine.

## Architecture (extends, does not replace)

- **Assembly recipes** register in the EXISTING registry with new metadata:
  `kind="assembly"` plus `components()`/`relationships()`/`assertions`
  expressed through the same build_source pattern (generated source composes
  child part builders and places instances via `Pos * Rot`, one warm sidecar
  session).
- **Definitions vs instances**: one definition per unique component (e.g.
  blade shape) emitted once in generated source; N placed instances
  registered under deterministic names (`blade_01`...). Attempt records and
  the manifest distinguish definition hashes from instance placements.
- **Canonical transform** (v0.1, single form): translation x/y/z mm +
  Euler XYZ degrees; maps 1:1 onto build123d `Pos(...) * Rot(X=..,Y=..,Z=..)`.
- **Relationship allowlist (closed)**: `fixed_offset`, `concentric_z`,
  `radial_pattern`. Declared by the assembly recipe as INTENT with full
  parameter detail; resolved to closed-form placements deterministically;
  then VERIFIED against measured geometry via new generic assertions.
  Direction: child relative_to parent/root. Root frame fixed per assembly
  (documented per recipe).
- **No solver**: placements are closed-form; relationships are never "solved"
  iteratively.

## DesignSpec additive extensions (minimal)

1. New assertion kinds (all fail-closed, tolerance-profile driven):
   - `component_present {target_component}` — named instance exists in the
     observed assembly.
   - `part_center_radius {target_component, radius_mm}` — bbox CENTER of the
     named instance lies at radius about the Z axis (0 = centered on axis).
     Honestly labeled bbox-center concentricity, NOT GD&T concentricity.
   - `angular_spacing {target_prefix, degrees}` — instances whose names share
     the prefix, ordered by atan2 angle about Z, have consecutive spacing
     equal to 360/N within the angular tolerance (wrap-around normalized to
     minimal circular difference). Fewer than two matching instances ->
     not_evaluable; N=1 -> not_evaluable.
2. FAMILIES additions: `fan`, `table_assembly`, `enclosure_lid`,
   `shaft_pulley` (additive).
3. COMPONENT_KINDS additions for assembly semantics (additive): `blade`,
   `leg`, `lid`, `guard`, `shaft`, `hub`, `motor_housing`, `base`.
   Convention: assembly DesignSpecs declare their semantic components using
   these kinds; single-part recipes are unaffected.
4. Registry count note: G-05 registry test pins 9 recipes; G-06 adds four
   assembly recipes (total 13) and updates that pin.

Angular tolerance: new centralized profile `ANGULAR_TOLERANCE_DEG =
AbsoluteTolerance-on-degrees value 0.01` implemented as a dedicated angular
comparator (normalize to [0,360), minimal circular difference). No raw
un-normalized comparisons.

## Assembly verification observations

The observation snippet and observation model are EXTENDED (not reused
unchanged): each part payload gains its world bounding-box center
(`build123d BoundBox.center`, geometry.py:1155 at pin 2851b01) serialized as
`center` and carried on `BoundingBoxObservation` as center_x/y/z_mm. Placed
instances are observed at their WORLD placement, so bbox centers are world
placement evidence. Blade/pattern centers derive from these bbox centers;
the pitch tilt keeps the XY center on the radial line BECAUSE every component
definition is modeled centered on its own local origin (pinned convention
with a regression test). Existing hole/volume/cylinder observations remain
unchanged; find_holes stays on the assembly root only.

## Result states

Reused vocabulary with assembly flavor documented in the catalog entry:
GENERATED_AND_VERIFIED / GENERATED_BUT_VERIFICATION_FAILED /
GENERATED_BUT_VERIFICATION_INCOMPLETE remain authoritative; component or
export failures surface as typed GenerationErrors exactly as today. No new
boolean soup.

## Manifest evolution

Additive optional block on cadforge.generation-manifest/0.1:

```text
assembly: {
  kind: "assembly",
  root: "<instance name>",
  definitions: [{definition_key, recipe_id, version, param_sha256, source_sha256}],
  instances: [{instance_id, definition_key, placement{x,y,z,rx,ry,rz}}],
  relationships: [{kind, ...params}]   # declared intent, bounded count <= 64
}
```

Old manifests stay valid (option A precedent from G-03).

## Showcases (frozen)

1. fan-assembly/0.1 (family `fan`): base, stand column, motor_housing, shaft,
   hub, blade_01..N (radial_pattern), rear_guard ring+spokes, front_guard
   ring+spokes. Rotor axis = Z (axial-up desk fan); initial rotor phase 0°.
   Complexity bounds: blades 3..8, guard rings ≤3, spokes ≤8, total instances
   ≤ 24, relationships ≤ 64.
2. table-assembly/0.1 (`table_assembly`): tabletop + 4 legs as true placed
   instances (fixed_offset), replacing the fused single-part rendering while
   keeping identical external dimensions (regression-pinned).
3. enclosure-lid/0.1 (`enclosure_lid`): body + separate lid plate + corner
   bosses fused into body + lid pilot holes; lid planar offset verified.
4. shaft-pulley/0.1 (`shaft_pulley`): shaft cylinder + pulley concentric
   (concentric_z) — precision mechanical control case.

All four get canonical + alternate real benchmark cases (8 total) plus
deterministic negative tests (missing blade, wrong spacing, misaligned hub,
wrong lid offset, unknown relationship reference).

## Export semantics

Assembly STEP exported through the frozen export path from the root compound;
multi-solid with named children to the extent verified during smoke (recorded
honestly, no AP242 claim). STL explicitly documented as structure-less;
per-component STL omitted in v0.1.

## Explicit non-goals

Constraint solver, kinematics/motion, physics, general collision engine,
GD&T mating, BOM/ERP anything, public MCP changes, LLM/vision, FreeCAD,
G-07 perturbation sweeps.

## Freeze conditions

Gates green; fresh code review READY FOR REAL ASSEMBLY SMOKE; real smoke:
8 positive cases + >=1 controlled negative relationship FAIL through the
real verification path; strict evidence validated (blade count, angular
spacing, concentricity, lid offset, negative FAIL, cleanup); fresh freeze
review READY TO FREEZE G-06; commit `feat(generate): add verified assembly
relationships`; tag `assembly-generation-v0.1.0`; no push.
