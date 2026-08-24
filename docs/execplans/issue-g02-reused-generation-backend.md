# Issue G-02 Reused Generation Backend

## Current gate

```text
CODE REVIEW REMEDIATED - FREEZE REVIEW FINDINGS REMEDIATED - READY TO FREEZE
```

Predecessor: `82fa8c7b29b5209f3b1fbef7d0b607c437f5e105` (G-01 DesignSpec) on
branch `feat/g00-generation-reuse-audit`; implementation branch
`feat/g02-reused-generation-backend`. Frozen predecessor tag:
`targeted-object-inspection-v0.8.0` at `107c317bf3c9d3d421df0d5bf5b9a08f66f337d4`.

## Gate history

| Gate | Result |
| --- | --- |
| Plan review 01 (fresh context) | `FIX PLAN BEFORE IMPLEMENTATION`; 4 HIGH provenance/confinement/audit gaps remediated into this plan |
| Implementation | generation package + table recipe + service + tests; real smoke 11/11 runs |
| Code review 01 (fresh context) | `FIX BEFORE REAL GENERATION SMOKE`; HIGH gate-depth key mismatch plus 6 MEDIUM and 3 LOW findings |
| Code review 01 remediation | upstream-true gate-depth recording (mesh_check/skipped/warnings), census transport-failure re-raise, prefix/= launch-flag rejection, controller-leak fix, lifecycle regressions, gen-env pip-audit evidence, fixture height correction, typed missing-parameter order, host-path sanitization, protocol edges |
| Real smoke (post-remediation code) | 11/11 generated; default table measured exactly 1200x700x750/top30/legs4 with analytic volume equality; second set 1400x800x760/top25 exact; mesh_check=exact recorded with honest disjoint-bodies warning; OCP 7.9.3.1.1 pinned in manifests; process tree gone after close |
| Freeze review (fresh context) | `FIX BEFORE FREEZE`: BLOCKING missing gate-history record plus two untested remediated behaviors and minor doc items |
| Freeze review remediation | review records added under docs/reviews/generation-g02-code-review-01.md; startup-timeout, integer-id method-not-found, and path-sanitization regressions added; dead `-t` case removed; duplicated plan bullet removed; forward-slash drive paths sanitized; STEP non-determinism note recorded |

## Goal

One reusable generation path, exercised by the first real product demo:

```text
DesignSpec (G-01)
  -> GenerationService
  -> recipe (table v0.1) -> parameterized build123d source
  -> Build123dMcpBackend over pinned build123d-mcp sidecar (local stdio)
  -> build123d/OCP B-Rep
  -> STEP + STL + measured result + backend validity
  -> CADForge artifact manifest (relative paths, sha256)
  -> sanitized GenerationResult
```

Not a one-off table script; the service must accept any registered recipe's
DesignSpec.

## Approved reuse boundary (from G-00, unchanged)

- Upstream pin `af2abe9a11831bb37fba5bb99577d7435f7194f3`
  (pzfreo/build123d-mcp @ main, Apache-2.0), installed from the audited clone.
- Sidecar launched `--in-process` per the recorded Windows worker-subprocess
  hang mitigation; HTTP transport prohibited; stdio only.
- No second sandbox; upstream AST/builtins/import restrictions are the
  execution boundary. CADForge owns lifecycle, deadlines, paths, provenance.
- FreeCAD must not be required for generation; no GPU/LLM dependencies.

## New package

`packages/generation/opencad_generation/`:

- `errors.py` - typed generation error taxonomy (sanitized externally).
- `paths.py` - workspace layout + confinement: lexical resolution under the
  workspace root; rejection of absolute paths, drive switching, `..`,
  empty segments, symlink/junction/reparse escape via realpath comparison.
  Two distinct responsibilities: (a) CADForge-side validation of *requested*
  relative artifact names (absolute input rejected here); (b) the resolved
  absolute paths CADForge itself hands to the sidecar (the sidecar receives
  absolutes under the pinned CWD; this handoff is covered by a paired
  confinement test proving both sides).
- `sidecar.py` - `SidecarProcessController`: owns one local sidecar process.
  Custom minimal MCP/stdio JSON-RPC client (newline-delimited) so CADForge
  owns process handle, deadlines, liveness, and Windows whole-process-tree
  termination (`taskkill /T /F`, Job-Object-equivalent semantics; tolerated
  exited-PID race). Client scope: initialize handshake, `tools/call`,
  best-effort error reply to server-initiated requests; notifications and
  non-JSON stdout lines skipped. Reader thread correlates responses by
  request id (out-of-order tolerant) and joins with timeout on close.
  Startup, warm-up, per-request, and shutdown timeouts; idempotent close;
  no secret exposure. Deadline sizing rule: the per-request deadline must
  exceed the sidecar's `--exec-timeout` (export re-runs the validity gate
  with a budget of at least the exec timeout; in-process mode has NO internal
  operation timeouts on Windows, so orchestrator deadlines are the only
  bound). Launch configuration rejects HTTP transport explicitly with a
  negative test pinning the rejection.
- `backend.py` - `GenerationBackend` interface (`start/warmup/generate/
  health/close`) + `Build123dMcpBackend` mapping to upstream tools:
  `execute`, `measure`, `validate`, `export`, `version` (and `last_error`
  internally for failure classification when the execute text alone is
  ambiguous). `health()` is a liveness probe (process alive + responsive
  initialize-level ping), not the upstream capability probe. Upstream tools
  return text; the backend uses tolerant parsers (embedded-JSON extraction,
  typed error classification from `Error:` prefixes distinguishing
  SecurityError/SyntaxError/other) validated against recorded real payloads
  during smoke.
- `recipes/table.py` + registry - TABLE_V0_1 recipe: G-01 ParameterDefinition
  set exactly (length, width, height, top_thickness, leg_width, leg_depth,
  leg_inset_x, leg_inset_y); deterministic default values; source builder
  emitting parameter-first constants and semantically named parts
  (tabletop, four legs); derived leg length = height - top_thickness.
  Compound part `table` for single-STEP export; document what STEP preserves.
  Recipe-level feasibility guard with a typed infeasible error: positive
  derived leg length; `2*(inset_x+leg_width) < length`;
  `2*(inset_y+leg_depth) < width`; non-degenerate sections.
- `manifest.py` - `cadforge.generation-manifest/0.1`: manifest_version,
  designspec schema/version, design_id, recipe_id, backend name/version,
  upstream_pin, toolchain provenance (build123d version, OCP version),
  units, parameters used, source/artifact relative paths with size+sha256,
  validation (backend_valid, observed gate depth / skipped check classes so
  a shallow gate can never masquerade as full), measurements, UTC timestamp.
  Relative workspace paths only.
- `service.py` - `GenerationService`: validate DesignSpec -> select recipe ->
  feasibility check -> prepare workspace (design/source/artifacts/previews/
  manifests/temp) -> ensure warm backend -> bounded generate (execute source;
  export STEP/STL to resolved absolute paths under the pinned CWD; measure
  table + tabletop bbox; validate gate; semantic-part census via named
  measures) -> basic assertions with documented strict tolerance -> write
  manifest -> return sanitized GenerationResult -> cleanup transient state.

## Wiring and environment gates

`packages/generation` joins pyproject wheel packages, sdist include, pytest
pythonpath, and pyright extraPaths. The generation sidecar environment
re-uses the G-00 audited venv; when it is (re)created or changed at G-02,
`pip-audit` runs against its frozen requirement set and results are recorded
alongside the repository audit.

## Table demo acceptance (G-02-scoped verification only)

Default DesignSpec (1200 x 700 x 750, top 30, four square legs 60x60 inset
50/50) plus a second parameter set prove parameterization. Numeric checks:
overall bbox length/width/height exact within documented tolerance (target
1e-6 mm, confirmed against real OCP behavior during smoke); tabletop thickness
from its own bbox; leg count = 4 via named-object census; analytic volume
equality as an aggregate integrity check. Generalized assertion framework is
explicitly deferred to G-03.

## Testing

Deterministic fake-transport tests own the lifecycle matrix: startup, warmup,
warmup idempotence (twice and after restart), health/liveness, valid/invalid
generation, SyntaxError, SecurityError classification, deadline breach
triggers tree-kill (fake records; exited-PID race tolerated), process death
detection, restart, double close, use-after-close, failed-then-healthy
request, repeated sequential requests without contamination, distinct warmup
vs request deadlines, path-confinement negatives (absolute, `..`, drive
switch, empty, symlink escape), sidecar CWD pinned at launch with resolved
absolute handoff proof, HTTP-transport launch rejection. Real-sidecar
integration tests run when `CADFORGE_GENERATION_SIDECAR_EXE` is provided:
startup/warmup/generate/export/measure/validate/security refusals/cleanup on
the actual pinned executable. A smoke script records runtime evidence.

## Versioning decision

Main package stays 0.8.0: G-02 adds no public MCP tool and changes no frozen
contract; the generation capability carries its own independent version
line. Freeze artifacts: commit `feat(generate): add reused build123d
generation backend` + annotated tag `generation-backend-v0.1.0`.

## Explicit non-goals

No public MCP generation tool; no LLM client; no custom kernel code; no
generalized verifier DSL; no viewer work beyond retaining low-cost SVG
preview if free; no doctor expansion; no G-05+ recipes; no native mutation.

## Gates

Repository standard gates plus fresh plan review before implementation, fresh
code review after automated verification (`READY FOR REAL GENERATION SMOKE`),
real smoke (default + second parameter set + 10 sequential generations),
fresh runtime/freeze review (`READY TO FREEZE G-02`), then commit/tag.
