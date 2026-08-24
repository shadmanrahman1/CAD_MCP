# Preview and Repair Loop v0.1.0

Milestone G-04 completes the product loop: generate -> verify -> preview ->
diagnose -> bounded repair -> regenerate -> re-verify, preserving the original
DesignSpec as authoritative and retaining full attempt lineage.

## Preview (reuse, no new dependency)

Reuses the pinned build123d-mcp `render_view` (pin
`af2abe9a11831bb37fba5bb99577d7435f7194f3`, Apache-2.0) via a narrow adapter.
Four named views (isometric/front/top/right mapped to iso/front/top/side),
PNG with documented headless SVG fallback, fit-to-view built in. Each preview
is a hashed `PreviewRecord` (view/format/relative_path/size/sha256) tied to
its exact attempt; stale files are unlinked before each render so a preview
can never be re-associated with a later attempt. Preview failure degrades to
a warning and never alters verification truth.

## Repair orchestration (model-agnostic)

- RepairContext: bounded, sanitized structured diagnostics (design id, spec
  hash, recipe, attempt id, failed assertions with expected/actual/tolerance/
  deviation, source + hash, preview refs, backend versions). No credentials,
  env, machine paths, or tracebacks.
- RepairProposal: strict schema carrying ONLY replacement source, bound to
  the exact attempt via attempt_id + design_spec_sha256 + parent_source_sha256,
  with a 64 KiB ceiling. Stale, no-op, and spec-hash mismatches are rejected
  before any execution. DesignSpec intent cannot be expressed by a proposal
  and is structurally immutable; verification always recompiles the original
  spec.
- RepairProvider is an internal interface; Core ships only deterministic test
  strategies, no vendor LLM clients.
- RepairCoordinator (inside GenerationService.run_with_repair): bounded to
  initial generation plus at most two repairs, each traversing the SAME
  secured generation path and deadlines; rejected/stale/no-op proposals
  consume no slot.

## Lineage

Every attempt writes `attempts/<id>.json` (cadforge.attempt-record/0.1)
with parent linkage, source/artifact/report/preview hashes; a
`attempts/index.json` records the ordered lineage; accepted proposals persist
to `proposals/<attempt>.json`; the final manifest gains an additive
`attempt_index` block. Failed attempts are never overwritten.

## Terminal states

VERIFIED_FIRST_ATTEMPT, VERIFIED_AFTER_REPAIR, REPAIR_BUDGET_EXHAUSTED,
REPAIR_NO_PROPOSAL, REPAIR_PROPOSAL_REJECTED, REPAIR_EXECUTION_FAILURE.

## Defining proof (real smoke, g04-smoke.json)

1. Correct bracket -> VERIFIED_FIRST_ATTEMPT, 4 hashed PNG previews.
2. Bracket A1 spacing 68 vs spec 70 -> FAIL -> repair -> A2 70 -> PASS;
   design-spec hash identical across A1/A2, parent linkage correct.
3. Drifting wrong repairs -> REPAIR_BUDGET_EXHAUSTED (3 attempts, no fake
   success).
4. Stale proposal -> REPAIR_PROPOSAL_REJECTED, no geometry executed.
5. Repair/any source still refused open/subprocess/socket/eval; process tree
   gone after close.

## Honest limitations

General repair quality depends on the external model/agent proposing a
correct safe repair; CADForge guarantees structured diagnostics, geometric
truth, bounded attempts, safety, and provenance — not universal auto-repair.
Preview is supplementary to G-03 numeric verification, never a substitute.

Product version stays 0.8.0; this milestone freezes as
`preview-repair-v0.1.0`. Next: G-05 Parametric Recipe Library.
