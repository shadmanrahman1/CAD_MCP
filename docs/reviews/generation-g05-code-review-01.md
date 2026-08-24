# Generation G-05 code review 01 and remediation

## Review

A fresh independent reviewer context (no authorship exposure) reviewed the
G-05 tree: DesignSpec additions, engine census/kinds, registry refactor,
seven new recipes, benchmark harness, and the real 18/18 evidence — with
Cadless provenance cross-checked against the pinned clone.

Final recommendation:

```text
FIX BEFORE REAL RECIPE SMOKE
```

## Findings and remediation

1. HIGH — electronics_enclosure claimed corner-boss geometry in its
   docstring, ORIGIN adaptation note, catalog description, and carried a
   dead boss_width parameter plus collision guard; the generated geometry
   contains no bosses. Remediation: all boss claims removed; boss_width
   parameter and guard deleted; volume formula reduced to outer − cavity;
   ORIGIN/matrix updated to record that the upstream corner-boss step
   (04.py) is DEFERRED to G-06.
2. MEDIUM - device_stand slot guard ignored the hardcoded SLOT_BOTTOM_Z=30
   offset, permitting slots that escape the back panel. Remediation: guard
   now requires 30 + slot_height < back_height − 2.
3. LOW - cylinder census sorted lexicographically by repr before the cap;
   now sorted numerically by radius so the 32-entry cap keeps smallest
   radii deterministically.
4. LOW - phone_case stray import math/del math removed; a rejection test
   for negative minimum_radius_mm added.
5. LOW - cavity cutter registered WITH its floor offset (as-built void
   region), keeping measurement honest about what the object represents.

A fresh re-review verified items 1-6 but caught three stale-doc/harness
gaps: the execplan still advertised "boss census, mounting holes" for the
enclosure; the benchmark harness still declared boss_width; and the
hole-observation assembly-target-only limitation was undocumented. All were
remediated in the same pass (execplan row rewritten, boss_width removed from
the harness, "Known engine limitation" section added) and the real benchmark
was re-run PASS 18/18 on the final code.

A fresh freeze review then returned READY TO FREEZE G-05 with only
non-blocking notes: bare assert as eager-load guard under python -O, the
cavity-cutter naming caveat (measures the as-built cutter including floor
offset), and device_stand's native license asymmetry versus Cadless-derived
recipes.
