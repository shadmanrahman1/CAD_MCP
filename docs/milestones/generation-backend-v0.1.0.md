# Generation Backend v0.1.0

Milestone G-02 delivers CADForge's first reusable generation path: a G-01
DesignSpec is compiled by a registered recipe into parameter-first build123d
source, executed inside the pinned build123d-mcp sidecar over local stdio,
and verified with kernel-exact measurements before STEP/STL artifacts and a
hash-consistent manifest are produced. FreeCAD is not required at any point.

## Implemented

- `packages/generation/opencad_generation`: typed error taxonomy; workspace
  layout with lexical and realpath confinement (absolute, drive, traversal,
  empty, and symlink/junction escapes rejected); owned sidecar lifecycle
  (custom newline-delimited JSON-RPC/MCP client, initialize handshake,
  request-id correlation tolerant of out-of-order delivery, startup/warm-up/
  request/shutdown deadlines, Windows whole-process-tree termination via
  taskkill with kill fallback, idempotent close, liveness probing); the
  `Build123dMcpBackend` adapter (execute/measure/validate/export/version with
  tolerant parsers matched to upstream's real payload shapes); TABLE_V0_1 as
  the first registered recipe with feasibility guards and derived leg
  geometry; the `cadforge.generation-manifest/0.1` provenance manifest; and
  the `GenerationService` orchestrator returning sanitized results.
- Deterministic fake-transport tests own the lifecycle matrix (43 focused
  tests): deadline breaches terminate the process tree, death during a
  request fails pending requests as SIDECAR_DIED, out-of-order responses
  correlate by id, warm-up is idempotent under its own deadline, forbidden
  HTTP/unsafe launch flags are rejected in every spelling, confinement holds
  through junctions, and shallow-versus-exact gate depth can never masquerade.
- Real integration: eleven consecutive generations through one managed
  lifecycle on the pinned sidecar. The demo table measured exactly
  1200 x 700 x 750 mm with a 30 mm top and four semantic legs; the second
  parameter set measured exactly 1400 x 800 x 760 with a 25 mm top; aggregate
  volume equals the analytic value in both cases; every artifact hash matches
  its manifest; the process tree was gone after close.

## Reuse boundary

Upstream pin `af2abe9a11831bb37fba5bb99577d7435f7194f3` (Apache-2.0),
build123d 0.11.1, OCP 7.9.3.1.1. CADForge implements no modeling kernel, no
second sandbox, no STEP/STL writers, and no LLM client. The sidecar runs
`--in-process` per the recorded Windows mitigation; HTTP transport is
prohibited and launch-config rejections are test-pinned.

## Honest limitations

In-process mode has no crash containment, memory ceiling, or internal
operation timeouts; orchestrator deadlines with whole-tree termination are
the compensating controls, recorded in
`docs/security/generation-supply-chain.md`. Upstream's validity gate reports
the table compound as disjoint solids; that warning is surfaced verbatim in
every validation summary rather than hidden. STEP exports embed timestamps
and are not byte-deterministic between runs; STL output is deterministic.
Generalized dimensional verification remains deferred to G-03.

## Gates

Fresh independent plan review (`FIX PLAN BEFORE IMPLEMENTATION`, remediated),
fresh code review (`FIX BEFORE REAL GENERATION SMOKE`; HIGH gate-depth key
mismatch plus six MEDIUM and three LOW findings, all remediated), fresh
freeze review (`FIX BEFORE FREEZE`; documentation and regression gaps,
remediated). Final tree: 857 tests passed, 3 skipped; Ruff clean; format
clean (143 files); Pyright zero findings; Bandit medium/high zero; pip-audit
clean for the repository and for the frozen generation-environment requirement
set. Product version stays 0.8.0; the generation capability carries its own
v0.1.0 line via this milestone tag.
