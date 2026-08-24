# Generation Track ExecPlan

Owner priority (2026-08-24): the generation track is P0 immediately after the
006G freeze (`targeted-object-inspection-v0.8.0`, commit `107c317`). Goal:
CADForge visibly creates useful, exact, parameter-driven CAD by reusing mature
open-source infrastructure instead of rebuilding it.

## Product contract for the first alpha

Natural language in; verified parametric CAD out:

```text
user brief
  -> CADForge DesignSpec v0.1 (structured, model-agnostic)
  -> generation orchestrator
  -> build123d-mcp sidecar (local stdio, sandboxed execute)
  -> build123d/OCP B-Rep
  -> validate -> measure -> compare against DesignSpec assertions
  -> preview snapshot
  -> repair loop (bounded)
  -> STEP (+ optional STL) + editable source + artifact manifest
```

The kernel is the geometric authority; LLMs improve interpretation and repair
reasoning but never prove dimensions. Demo acceptance families: table,
bracket, phone case, enclosure, flange/adapter.

## Reused directly

- `build123d` (Apache-2.0): all solid modeling. CADForge writes zero
  box/extrude/boolean/fillet kernels.
- `build123d-mcp` @ `af2abe9` (Apache-2.0) as local stdio sidecar: sandboxed
  execution (AST + restricted builtins + import allowlist), `measure`,
  `validate`, `export` STEP/STL/SVG, `render_view`, `repair_advice`,
  snapshots, session state.
- Workflow discipline from CAD Skills (MIT, adapted with attribution):
  named parameters first, measure-not-look verification, mandatory post-build
  inspection before claiming success.

## Remains external

- Viewer candidates stay external until G-04 picks one path
  (three-cad-viewer vs CAD Skills viewer stack). Localhost-only.
- Cadless catalog stays an upstream source of recipe seeds with provenance;
  entries are ported into CADForge recipe format only when a family is needed.
- PartCAD/build123d-portable remain studies for G-09 packaging.

## CADForge implements (unique layers)

1. **G-01 DesignSpec v0.1**: strict typed schema — design id, units, family,
   named parameters with bounds/description, component list with feature
   intent, dimensional assertions (expected bbox, hole count/diameter/
   spacing, wall thickness), output requirements. Narrowest useful version;
   families: table, shelf, bracket, mounting plate, spacer, phone case,
   enclosure, flange, adapter, pulley.
2. **Generation orchestrator**: DesignSpec -> deterministic recipe source ->
   sidecar session lifecycle (spawn stdio `--in-process` on Windows initially,
   warm-up import ~4 s, bounded per-call timeouts owned by the orchestrator,
   explicit workspace artifact paths, teardown + process-liveness check).
3. **Verifier**: runs validation hierarchy — schema check; static source
   safety (sidecar refusal classes); execution success; B-Rep validity
   (sidecar `validate`); numeric measurement comparison against DesignSpec
   assertions via sidecar `measure`; relationship checks (leg inset, bolt
   circle); visual snapshot last. Before implementing assertion machinery,
   evaluate upstream `verify_spec`/`suggest_spec` as a wrapped substrate for
   envelope/volume/hole-pattern conformance so CADForge owns the report
   schema without duplicating kernel-level checking. Verification reports
   record observed gate depth and skipped check classes (in-process mode may
   skip mesh-level checks on complex parts). Produces the deterministic
   verification report embedded in the artifact manifest.
4. **Bounded repair loop**: classify failure (syntax / security refusal /
   exec timeout / invalid B-Rep / assertion mismatch) -> smallest targeted
   source edit (parameter or construction fix, guided by sidecar
   `repair_advice` hints) -> rerun failed checks only -> full re-verify on
   green. Hard cap: 3 repair iterations per design; no infinite loops.
5. **Recipe library**: family id, parameter definitions with bounds and
   units, defaults, deterministic build function, validation assertions,
   provenance/license metadata, supported exports. Seeds ported from Cadless
   where licensed MIT with provenance records.
6. **Artifact manifest**: spec/source/backend/pins/params/hashes/timestamps
   under approved workspace root only.

## Boundaries

- Generated Python never executes inside OpenCADBridge; the trusted FreeCAD
  bridge remains untouched by this track until the transaction kernel (007A).
- Sidecar HTTP transport prohibited; stdio only.
- No direct OCP code unless a requirement cannot be expressed through
  build123d.
- No GPU requirement; CPU OCCT geometry; FreeCAD NOT required for generation.
- First release excludes freeform surfacing, CAM/FEA, cloud services, native
  FreeCAD feature-history authoring.

## Pins and licenses

Recorded in `docs/architecture/generation-open-source-reuse-matrix.md` and
`docs/security/generation-supply-chain.md` (11 upstreams pinned 2026-08-24;
Apache-2.0/MIT only; OCCT LGPL-exception noted as transitive binary).

## Known integration constraint (from the 2026-08-24 spike)

Windows default worker-subprocess mode hangs on first sandboxed import
(>=900 s observed; direct import 3.9 s; `--in-process` 4.0 s, spike suite
15/15). Mitigation until fixed upstream: launch `--in-process`, orchestrator-
owned bounded timeouts, explicit artifact paths, session-fatal crash policy
with deterministic rebuild. Track upstream worker-spawn fix; prefer
contributing the Windows fix upstream.

## Milestone order and gates

| Step | Scope | Gate |
| --- | --- | --- |
| G-00 (this plan) | reuse matrix, supply chain, sidecar spike, architecture decision | docs committed; spike evidence recorded |
| G-01 | DesignSpec v0.1 schema + fixtures + round-trip tests | Ruff/format/Pyright/pytest green; strict unknown-field rejection tests |
| G-02 | orchestrator + sidecar lifecycle + table demo end-to-end | real sidecar run builds table, exports STEP+STL, manifest written |
| G-03 | verifier: measurement/assertion engine + bracket demo | exact numeric report (dims, holes, spacing) passes/fails deterministically |
| G-04 | preview snapshot + bounded repair loop + phone-case demo | snapshot artifact produced; seeded-fault repaired within cap |
| G-05 | recipe library + enclosure/flange demos | >=10 recipes with bounds/provenance; robustness perturbations pass |
| G-06 | assemblies (separate solids, relationships) | table-with-parts style fixture; interference check where applicable |
| G-07 | parametric robustness harness | +/-5% dimension sweeps keep validity + assertions scaling |
| G-08 | artifact manifest hardening + export policy | hash-stable manifests; path confinement enforced |
| G-09 | cross-platform engine packaging | Windows x64 verified first; Linux/macOS when evidenced |

Each step follows repository standards: tests first where practical, Ruff,
format, Pyright, pytest, Bandit on production code, pip-audit on new
environments, deterministic fixtures, recorded commands/counts/durations.

## Integration test inventory (minimum)

- DesignSpec: schema accept/reject matrix, unknown-field rejection, bounds
  violations, unit enforcement.
- Orchestrator: spawn/warm-up/execute/teardown lifecycle against the real
  sidecar executable; timeout kill of the ENTIRE process tree; double-start
  protection; process-liveness after close; sidecar CWD pinned to the
  workspace root with a relative-path confinement test; negative test that
  the launcher rejects HTTP transport configuration.
- Verifier: golden fixture models with known-good and known-bad measurements
  (bracket with wrong hole spacing must FAIL numerically); gate-depth/skipped-
  check reporting.
- Repair loop: seeded syntax fault, seeded assertion mismatch; both recover
  within cap; unfixable case terminates with typed failure.
- Sandbox: reuse spike refusal set as regression (open/subprocess/socket/
  eval/syntax) plus dunder-access and `getattr` bypass vectors, plus
  workspace-path confinement.
- Manifest: hash stability across two identical generations; rejection of
  paths escaping the workspace root.

## Explicit non-goals for the first alpha

Freeform surfaces; arbitrary topology editing; every CAD format; CAM/FEA;
cloud; multi-user; custom Three.js renderer; executing generated code inside
the FreeCAD bridge; network-exposed sidecar modes.
