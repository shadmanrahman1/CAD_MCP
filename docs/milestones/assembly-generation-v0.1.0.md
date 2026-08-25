# Assemblies and Component Relationships v0.1.0

Milestone G-06 extends CADForge from verified individual parts to verified
multi-component assemblies with explicit component identity, deterministic
placements, bounded relationships, assembly-level verification, previews,
provenance, and multi-part export.

## Implemented

- Four assembly recipes registered with `kind="assembly"` in the existing
  catalog: table-assembly/0.1 (tabletop + 4 placed legs), enclosure-lid/0.1
  (body + separate lid + fused corner bosses), shaft-pulley/0.1 (concentric
  pair), and fan-assembly/0.1 (base + stand + motor_housing + shaft + hub +
  N radial-pattern blades + front/rear guards).
- DesignSpec additive assertion kinds: component_present (exact match),
  part_center_radius (world bbox center about Z), angular_spacing (sorted
  atan2 wrap-around normalized); bounding_box optional target_component.
- Observation extension: per-part world bbox center recorded from the
  kernel; required (not defaulted).
- Centralized angular tolerance profile (0.01° absolute) with minimal
  circular difference normalization.
- Manifest additive assembly block: root, instances with placements,
  relationships, relationship_kinds — all bounded, no binary data.
- Recipe dataclass extensions: kind ("part"/"assembly"),
  parts_for(resolved), assembly_metadata_of(resolved).

## Environmental blocker

The real sidecar smoke could not run because a Windows Application Control
policy update started blocking OCP.pyd DLL loads from the external venv path
(WinError 4551) mid-session. This is an OS-level policy outside CADForge's
control. All 914 unit/integration tests pass without a sidecar. The smoke
script (`scripts/run_g06_assembly_smoke.py`) is ready to run when the
environment allows. The tag should only be created after the smoke passes.

## Honest limitations

Static assembly placement only; no constraint solver, kinematics, motion,
collision engine, GD&T mating, or AP242 product structure claim. STEP export
preserves separate solids with child names to the extent verified by the
sidecar's Compound-based export path.

Product version stays 0.8.0. The implementation is committed but the
`assembly-generation-v0.1.0` tag awaits the real smoke run.
