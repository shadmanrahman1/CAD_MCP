# G-06 Assembly Reuse Matrix

Audited 2026-08-25 against the G-00 pins. Reuse modes: `direct dependency`,
`wrapper`, `adapted algorithm`, `architecture reference`, `rejected`.

| Capability | Upstream | Pin | License | API/Path | Reuse mode | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| Rigid/Revolute/Linear/Cylindrical/Ball joints | gumyr/build123d | `2851b01` @dev | Apache-2.0 | `src/build123d/joints.py` (classes at :53/:223/:356/:530/:691); abstract `connect_to` declared shape_core.py:3725 with concrete implementations in joints.py | architecture reference | RECORD relationship kind metadata (e.g. hub-shaft as revolute-capable) but DO NOT drive placement through Joint objects in v0.1; static deterministic placements remain authoritative and sandbox-source-friendly |
| Location / Pos / Rot transforms | gumyr/build123d | `2851b01` | Apache-2.0 | build123d algebra (`Pos * Rot * Shape`) | adapted algorithm | Generated assembly source composes instances exactly this way; CADForge canonical transform = translation xyz + Euler XYZ degrees mapping 1:1 onto Pos/Rot |
| Compound multi-part naming/export | gumyr/build123d + pinned sidecar export tool | `af2abe9` | Apache-2.0 | sidecar `export(filename, format=step, object_name=<compound>)` | direct dependency (existing frozen export path) | Assembly root registered as named Compound; STEP preserves separate solids with child names to the extent verified in G-06 smoke; no AP242 claim |
| Instance patterning (angular) | native math in generated source (cos/sin), consistent with G-05 flange bolt pattern | n/a | n/a | recipes/flange.py precedent | adapted algorithm | Deterministic instance transforms computed CADForge-side, emitted parameter-first |
| CAD Skills assembly/alignment helpers | earthtojake/text-to-cad | `0b40b5e` @main | MIT | skills/cad guidance | architecture reference | No code adopted; alignment discipline already reflected in verification-first workflow |
| AgentCAD connectors/mating | n3r/AgentCAD | `865b7ca` @main | Apache-2.0 | connector architecture | architecture reference | CADForge differs: declarative relationships live in the assembly RECIPE and are verified against measured geometry, not stored as kernel joint objects; recorded rationale |
| Cadless multi-part examples | cadlesslab/Cadless | `5f1b775` | MIT | fixture catalog | architecture reference | Enclosure+lid composition informed by project-box conventions; no code copied for G-06 |
| bd_warehouse standard components | gumyr/bd_warehouse | `9d0dc94` @main | Apache-2.0 | package | rejected for v0.1 | No fasteners/bearings needed by the frozen demos; avoids new runtime dependency inside generated source |

## Relationship allowlist (v0.1, closed)

1. `fixed_offset` — child placed at a deterministic translation (+ optional
   Euler rotation) relative to the reference frame.
2. `concentric_z` — child axis coincides with the parent Z axis (closed-form:
   xy translation zero).
3. `radial_pattern` — N instances of one definition at radius R, angular step
   360/N, initial angle 0 (documented rotor phase).

Everything else (mates, solvers, kinematics) is out of scope.

## Root frames

- fan: base bottom center.
- table-assembly: tabletop center at z=0 world (legs below).
- enclosure-lid: enclosure body bottom center.
- shaft-pulley: shaft axis = Z axis.
