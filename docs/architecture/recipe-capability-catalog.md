# CADForge Recipe Capability Catalog (G-05)

CADForge can generate, numerically verify, preview, and provenance-track the
following parametric families from a structured DesignSpec. All recipes run
through the same sandboxed generation path; every validated recipe ships two
tested parameter sets and produces STEP + STL + verification report +
manifest + hashed previews.

| Family | What it creates | Key verified dimensions | Notes |
| --- | --- | --- | --- |
| table | Table with top and four inset legs | length/width/height exact, top thickness, leg count | canonical demo |
| bracket | Two-hole mounting bracket | bbox, thickness, hole diameter/spacing/count | repair-loop demo fixture |
| spacer_adapter | Cylindrical tube spacer | OD bbox, bore diameter (kernel census), volume | strongest low-complexity regression |
| mounting_plate | Plate with four corner holes | bbox, thickness, hole count/diameter | adapted from Cadless (MIT) |
| flange | Circular flange with bore + bolt circle | OD bbox, bore/bolt diameters, bolt-circle radius | bore excluded from bolt-circle check |
| pulley | Flat-belt pulley with groove | OD bbox, bore diameter, groove via volume | basic geometry only |
| device_stand | Base + slotted vertical back support | base bbox, full-stand volume | axis-aligned variant; angle not asserted |
| electronics_enclosure | Open-top box with floor/walls | outer bbox, cavity dims, volume | bosses deferred to G-06 |
| phone_case | Case with raised lip + camera cutout | outer bbox, pocket/cutout dims, volume | generic shell; fit needs real dimensions |

Example request: "phone case for a 76 x 160 x 8 mm phone, 2 mm walls,
0.4 mm clearance, 1.2 mm lip, 26 mm camera cutout" -> CADForge builds it,
measures the produced geometry, proves the numbers, and hands back
STEP/STL/previews plus a manifest whose hashes tie every artifact to the
request.

Not yet guaranteed: visual similarity judgment, manufacturing feasibility,
GD&T, assemblies/motion, automatic repair of arbitrary failures.
