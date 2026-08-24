# G-05 Parametric Recipe Library — Open-Source Reuse Matrix

Audited 2026-08-24 against the G-00 pins. Reuse modes: `adapted source`,
`adapted algorithm`, `architecture reference`, `native`.

| Family | Upstream | Exact pin | License | Source/example | Reuse mode | CADForge recipe | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| table | gumyr/build123d examples (Box/Compound patterns) | `2851b01` | Apache-2.0 | examples docs | architecture reference | table/0.1 (existing) | KEEP — native, frozen since G-02; no code taken |
| bracket | pzfreo/build123d-mcp execute docstring pattern + native | `af2abe9` | Apache-2.0 | server docstring | architecture reference | bracket/0.1 (existing) | KEEP — native, frozen since G-02 |
| spacer_adapter | native primitive (tube = cylinder minus bore); build123d Cylinder docs | `2851b01` | Apache-2.0 (docs pattern) | docs | adapted algorithm | spacer-adapter/0.1 | NATIVE — trivial primitive, nothing to copy |
| mounting_plate | cadlesslab/Cadless `catalog/fixture-catalog/panel-mount-plate` | `5f1b775` @main | MIT (InnoLingua Inc.) | steps/01.py (base-on-Z plate) + steps/05.py:49-57 (four-corner-hole rectangular pattern) | adapted source | mounting-plate/0.1 | ADAPT with provenance block (origin_path covers both files; modifications: parameter-first constants, named hole cutters, CADForge assertions; the four-corner-hole pattern itself is adapted upstream technique) |
| flange | native classic (OD/bore/bolt-circle); build123d PolarLocations docs | `2851b01` | Apache-2.0 | docs PolarLocations | adapted algorithm | flange/0.1 | NATIVE — standard construction via documented API |
| pulley | native simple groove pulley; no audited upstream belt-profile adopted | n/a | n/a | n/a | native | pulley/0.1 | NATIVE v0.1 rectangular groove; complex profiles deferred |
| device_stand | architecture reference: Cadless fixture style + native boxes/rotation | `5f1b775` | MIT (catalog style only, no code copied) | n/a | architecture reference | device-stand/0.1 | NATIVE — base + leaning panel + registered slot cutter |
| electronics_enclosure | cadlesslab/Cadless `catalog/fixture-catalog/project-box` | `5f1b775` @main | MIT (InnoLingua Inc.) | steps/03.py (hollow-from-top leaving floor/walls) | adapted source | electronics-enclosure/0.1 | ADAPT with provenance block (origin_path steps/03.py; modifications: parameter-first constants, named cavity cutter for verification; upstream corner-boss step 04.py and pilot holes DEFERRED to G-06) |
| phone_case | native (recessed-pocket lip technique); Cadless/text-to-cad reviewed, none adopted | n/a | n/a | n/a | native | phone-case/0.1 | NATIVE — outer − pocket(open front, recessed lip) − camera through-back cutter |

## Provenance blocks for adapted-source recipes

```json
{
  "origin_project": "Cadless",
  "origin_repository": "https://github.com/cadlesslab/Cadless",
  "origin_commit": "5f1b7751e1df463b2783887dd77f3a0c027ce756",
  "origin_license": "MIT",
  "origin_author": "InnoLingua Inc."
}
```

- mounting-plate: origin_path `catalog/fixture-catalog/panel-mount-plate/steps/01.py`
  plus `steps/05.py` (lines 49-57); adaptation_note: rewritten as
  parameter-first constants; the four-corner-hole rectangular pattern is an
  adapted upstream technique (steps/05.py), not a CADForge invention; hole
  cutters registered as named semantic parts; Z-base alignment retained.
- electronics-enclosure: origin_path
  `catalog/fixture-catalog/project-box/steps/03.py`;
  adaptation_note: hollow-with-floor technique adapted; parameters renamed to
  CADForge conventions; cavity cutter registered as a named semantic part;
  upstream corner-boss step (04.py) and pilot holes DEFERRED to G-06.

MIT obligations: copyright notice preservation handled at package level via
the existing LICENSE plus this matrix record; no warranty text embedded in
recipes (catalog-level attribution is the referenced notice location).

## Rejected / deferred sources

- bd_warehouse fasteners/threads: not needed by the v0.1 families above;
  deferred to avoid new runtime dependency inside generated source.
- jdilla1277/agentcad examples: reviewed; no direct reuse (different
  conventions), architecture reference only.
- n3r/AgentCAD safe helpers: not required yet — fillet use is limited to
  feasibility-guarded vertical-edge fillets in generated source; helper
  extraction deferred until duplication appears (rule of two).
- earthtojake/text-to-cad skills: workflow guidance already absorbed in
  earlier milestones; no recipe code adopted.
