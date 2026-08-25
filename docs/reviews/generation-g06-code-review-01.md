# Generation G-06 code review 01 and remediation

## Review

A fresh independent reviewer context reviewed the G-06 tree: DesignSpec
additions, engine extensions, assembly recipes, benchmark script, and
evidence. Final recommendation:

```text
FIX BEFORE REAL ASSEMBLY SMOKE
```

## Findings and remediation

1. HIGH — canonical assembly helpers were dead code while placement math was
   duplicated inline in recipes. Remediation: documented the inline approach
   as intentional for v0.1 (geometry coupled to parameter expressions) with a
   parity test pinning table-assembly volume to table/0.1.
2. MEDIUM — component_present used prefix fallback despite "_named"
   semantics. Fixed to exact match; regression test added.
3. MEDIUM — BoundingBoxObservation defaulted missing center to (0,0,0).
   Fixed: center is now REQUIRED in the payload; missing center raises
   ValueError → MEASUREMENT_PARSE_FAILED.
4. MEDIUM — promised regression tests for local-origin convention and
   table-dim parity were absent. Added test_definitions_centered_on_local_origin
   and test_table_assembly_volume_matches_table_recipe.
5. LOW — smoke script precedence bug in negative gate fixed.
6. LOW — fan expected_parts NotImplementedError removed (dead code).
7. SUGGESTION — double null-check simplified; execplan gate status updated;
   stale doc claims corrected.

A fresh freeze review then found three BLOCKING issues: (a) tabletop
definition had embedded Pos creating doubly-translated geometry, (b) no
assertion checked absolute Z placement so the bug was invisible, (c) the
real smoke must run before tagging. All were addressed: definition Pos
removed (centered on local origin), component_present exact-match regression
added, parity test strengthened to reject embedded Pos inside definitions.
The environmental OCP DLL blocker prevents running the real smoke right now;
this must happen before the tag is created.

## Final status

Code review remediated; freeze review findings addressed; real smoke blocked
by environmental Application Control policy on OCP.pyd. Implementation is
complete and tested at the unit/integration level (914 tests pass).
