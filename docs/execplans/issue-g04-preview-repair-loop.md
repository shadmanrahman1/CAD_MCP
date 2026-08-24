# Issue G-04 Preview and Repair Loop

## Current gate

```text
PLAN REVIEW 01 REMEDIATED - FOCUSED RE-REVIEW PENDING
```

Predecessor: `3fc812a14efcf6937be0176fabb2f0c8630d925c` (G-03, tag
`geometry-verification-v0.1.0`); implementation branch
`feat/g04-preview-repair-loop`. Product stays 0.8.0; freeze tag
`preview-repair-v0.1.0`.

## Objective

One workflow, fully auditable:

```text
DesignSpec -> generate -> verify -> preview -> (fail?) diagnose
  -> bounded repair attempt(s) via the SAME secured generation path
  -> re-verify -> VERIFIED or honest terminal failure with lineage.
```

## Frozen invariants

DesignSpec is immutable during automatic repair — proposals carry source
text only and structurally cannot express intent changes; G-03 numeric
verification remains the sole geometric authority; the sidecar lifecycle,
sandbox, deadlines, tree-kill, and confinement are reused untouched; HTTP
prohibited; no LLM/vision provider inside Core; no public MCP change;
package version unchanged.

## Viewer/render reuse decision (G-00 candidates re-evaluated)

REUSE CURRENT RENDER ONLY. The pinned build123d-mcp `render_view`
(direction: top/front/side/iso; format png with documented headless SVG
fallback; save_to under the confined workspace; fit-to-view built in) is
already audited at `af2abe9`, needs no new dependency, process, or viewer
bundle. three-cad-viewer / CAD Skills viewer / vscode-ocp-cad-viewer stay
deferred to a future interactive milestone; integrating none of them now.

## Preview design

- Adapter method renders one named target into
  `<workspace>/previews/<run>_<view>` for views {isometric->iso,
  front->front, top->top, right->side} (CADForge names mapped to upstream
  presets; no arbitrary camera API).
- Recorded upstream behavior at the pin (binding for the adapter): save_to
  strips a trailing image extension and appends the suffix of each
  actually-produced format, so a png request that falls back headlessly
  yields only `<path>.svg`; `_RenderBudgetExceeded` deliberately skips the
  svg fallback and surfaces as a tool error, which maps to PREVIEW_FAILURE;
  responses may carry base64 image content and `[SEND: <abs path>]` markers
  that the adapter must ignore except for existence checks; upstream
  `safe_output_path` confinement inherits the sidecar working directory,
  which CADForge pins to the workspace root.
- Format policy: request png; accept the produced `.png`, else the
  fallback `.svg`; record the actual produced format and bytes.
- Record per preview: view, format, relative path, size, sha256, backend
  pin/versions. Deterministic metadata; no pixel-determinism claim.
- Preview failure is recorded as PREVIEW_FAILURE on the attempt and never
  alters verification truth; the G-04 demo requires previews to succeed.

## Canonical hashing rule

`design_spec_sha256` and all source hashes are
`sha256` over canonical UTF-8 JSON (`sort_keys=True`,
`ensure_ascii=True`, separators `(",", ":")`). The DesignSpec hash MUST be
computed through `DesignSpec.model_dump()` so injected fields (units) and
the frozen schema version are included identically on every attempt.

## Service seam (named)

`GenerationService` gains an internal generation route that accepts
approved replacement source text in place of recipe-built source while
reusing every other step unchanged (sandboxed run_source, census, observe,
plan compile from the ORIGINAL spec, evaluation, report, manifest). This
seam is the single new mechanism enabling agent-proposed repair through the
frozen trust boundary. `GenerationResult` additionally exposes
`source_relative_path` and `source_sha256` so attempt records need no
manifest re-parsing.

## Attempt storage

`attempts/` joins WORKSPACE_DIRECTORIES; per-attempt records live at
`attempts/<attempt_id>.json`.

## Budget-consumption policy (pinned)

- Stale fingerprints / malformed / oversized / unknown-field proposals:
  terminal REPAIR_PROPOSAL_REJECTED immediately; no execution; NO repair
  slot consumed.
- No-op replacement (hash equals parent): terminal
  REPAIR_PROPOSAL_REJECTED (no_op); no slot consumed.
- Valid proposal: executes as one attempt and consumes one of the two
  repair slots.
- Provider returns no proposal: terminal REPAIR_NO_PROPOSAL.
- Sidecar/infrastructure failure during any attempt: typed infrastructure
  error, terminal.

## Attempt model (`attempts.py`)

`cadforge.attempt-record/0.1`: attempt_id (opaque uuid4 hex12), parent id,
design_id + design_spec_sha256, recipe_id, source relative path + sha256,
artifact refs, verification report ref/sha256/overall, previews[], status,
failure classification (verification failures use the evaluator's
`absolute_error` field), repair proposal reference. Attempts live in
`attempts/<id>.json`; an `cadforge.attempt-index/0.1` lists the ordered
lineage; final manifest gains an ADDITIVE `attempt_index` block
(path+sha256) — manifest 0.1 stays compatible.

## Repair model (`repair.py`, `context.py`)

- RepairContext (bounded, sanitized): design_id, spec hash, recipe id,
  attempt id, failed assertions (kind/target/expected/actual/tolerance/
  deviation), source text + hash, preview references, backend versions,
  prior-attempt summary. No credentials/env/machine paths/tracebacks.
- RepairProposal: strict schema `{schema, proposal_version?, attempt_id,
  design_spec_sha256, parent_source_sha256, replacement_source}` with
  unknown-field rejection and a size ceiling (65536 bytes source).
- Validation guards: stale attempt/spec mismatch REJECTED; no-op
  (replacement hash == parent hash) REJECTED; intent mutation is
  structurally impossible (proposal carries no spec fields) and asserted by
  regression (spec hash identical across attempts).

## Coordinator + workflow (`workflow.py`)

GenerationService gains `run_with_repair(spec, workspace, values=None,
repair_provider, max_repairs=2)` — initial generation plus at most TWO
repairs, each attempt traversing the existing secured generate path
(recipe build OR approved replacement source through run_source sandbox),
existing deadlines/lifecycle. Terminal states:
VERIFIED_FIRST_ATTEMPT, VERIFIED_AFTER_REPAIR,
REPAIR_BUDGET_EXHAUSTED, REPAIR_NO_PROPOSAL, REPAIR_PROPOSAL_REJECTED.
RepairProvider is an internal interface `(context) -> proposal | None`;
Core ships only a deterministic test provider; no vendor clients.

## Controlled fixture (no production-recipe corruption)

Bracket workflow where A1 uses values {hole_center_spacing: 68} against a
spec asserting 70 (expressible today). Deterministic test provider reads the
failed assertion from context and emits replacement source with spacing 70.
Budget-exhaustion provider emits DISTINCT still-failing sources each round
(spacing 68 -> 68.5 -> 69; every hash differs from its parent, none
satisfies 70), consuming both repair slots before terminal exhaustion.
Stale proposal test replays C1's fingerprints against a fresh attempt.

## Security regressions

Repair-sourced text runs through the same execute sandbox; open/subprocess/
socket/eval refusal regressions re-run against repair-provided sources.
Path safety reused for all preview/report writes.

## Explicit non-goals

No interactive viewer integration, no vision model, no repair heuristics
beyond the deterministic test strategy, no G-05 recipes, no FreeCAD work.

## Freeze conditions

Full gates green; fresh code review READY FOR REAL PREVIEW/REPAIR SMOKE;
real smoke proving demos 1-5 (first-try pass, repair success with unchanged
spec hash + lineage, budget exhaustion, stale rejection, sandbox refusals)
plus preview artifacts hashed per attempt; evidence validated; fresh freeze
review READY TO FREEZE G-04; commit `feat(generate): add preview and
bounded repair loop`; tag `preview-repair-v0.1.0`.
