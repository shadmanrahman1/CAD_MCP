# Parametric Recipe Library v0.1.0

Milestone G-05 expands CADForge from a two-object demonstration into a
validated nine-family parametric CAD library, aggressively reusing audited
open-source work while keeping verification, provenance, and safety intact.

## Validated recipes (9)

| Recipe | Family | Origin | Verified dimensions |
| --- | --- | --- | --- |
| table/0.1 | table | native | bbox 3-axis, top thickness, leg census, volume |
| bracket/0.1 | bracket | native | bbox, thickness, hole count/diameter/spacing, volume |
| spacer-adapter/0.1 | spacer_adapter | native | OD bbox, bore cylinder diameter, wall via volume |
| mounting-plate/0.1 | mounting_plate | Cadless panel-mount-plate (MIT, adapted) | bbox, thickness, 4-hole count/diameter, volume |
| flange/0.1 | flange | native | OD bbox, bore + bolt-hole cylinder diameters, bolt-circle radius (bore excluded), hole census incl. bore, volume |
| pulley/0.1 | pulley | native | OD bbox, bore diameter, groove via volume |
| device-stand/0.1 | device_stand | native axis-aligned variant | base bbox, full-stand volume (slot included), validity; lean/slot angle NOT asserted |
| electronics-enclosure/0.1 | electronics_enclosure | Cadless project-box (MIT, adapted: hollow-from-top) | outer bbox, cavity cutter bbox, volume; bosses/pilot holes deferred to G-06 |
| phone-case/0.1 | phone_case | native recessed-pocket lip technique | outer bbox, pocket cutter bbox, camera cutout bbox, volume, validity |

## Engine additions (generic, reviewed)

- Kernel-backed per-part cylinder-face census in the observation pass
  (numeric sort, 32-entry cap) powering
  `cylindrical_diameter_present` assertions.
- `hole_center_radius` assertions with optional `minimum_radius_mm` bore
  exclusion for radial patterns.
- `bounding_box` optional `target_component` for named-part/cutter
  verification.
- Registry/catalog with version, license, and provenance metadata;
  deterministic discovery; family-ownership migration pinned by tests.

## Benchmark proof

18 real cases (9 families x canonical/alternate) through ONE warm sidecar
lifecycle: 100% GENERATED_AND_VERIFIED, zero repairs, manifest/report hash
consistency, process tree cleaned. Evidence:
`tests/evidence/generation-backend/g05-benchmark.json`.

## Honest limitations

Phone case is a generic parametric shell (no guarantee of fit without exact
user dimensions); enclosure has no snap-fit/fastener automation; pulley is
basic geometry, not a belt-drive calculator; device stand uses an
axis-aligned back (inclined variant deferred); hole observations cover the
assembly target only. Nothing here is engineering certification.

Product version stays 0.8.0; library freezes as `recipe-library-v0.1.0`.
Next: G-06 Assemblies and Component Relationships.
