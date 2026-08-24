# Generation G-04 code review 01 and remediation

## Review

A fresh independent reviewer context (no authorship exposure) reviewed the
full G-04 tree: preview adapter and records, attempt lineage, RepairContext/
RepairProposal, the bounded coordinator, and the real smoke evidence —
cross-checked against upstream `render_view` semantics and repo security
boundaries.

Final recommendation:

```text
FIX BEFORE REAL PREVIEW/REPAIR SMOKE
```

## Findings and remediation

1. MEDIUM - the replacement-source size ceiling was enforced only in
   `RepairProposal.model_validate`, not in the workflow's fail-closed guard,
   so a directly-constructed oversized proposal passed validation; and a
   provider that raised ProtocolValidationError crashed `run_with_repair`.
   Remediation: the size ceiling is re-checked in
   `validate_proposal_for_context`; `provide()` is wrapped so
   ProtocolValidationError and any other provider exception become a
   terminal `REPAIR_PROPOSAL_REJECTED` (no slot consumed).
2. MEDIUM - an attempt failing at execution time was absent from the on-disk
   lineage (source file orphaned, index under-reported). Remediation: a
   failed repair slot now writes a full `GENERATION_FAILED` AttemptRecord
   with source path/hash and `failure_classification=REPAIR_EXECUTION_FAILURE`
   into `attempts/` and the index before terminating.
3. LOW - `render()` accepted any pre-existing candidate file, risking stale
   preview reuse. Remediation: stale candidate files are unlinked before
   `render_view`; `_render_previews` now degrades OSError/ValueError to a
   PREVIEW_FAILURE warning instead of aborting the attempt.
4. LOW - class-level mutable state was not thread-safe. Promoted to instance
   state guarded by a lock.
5. SUGGESTION - proposals were not persisted. Added `proposals/<attempt>.json`
   written in canonical compact form so its bytes hash matches the recorded
   `repair_proposal_sha256`.
6. SUGGESTION - no REPAIR_EXECUTION_FAILURE coverage. Added
   `test_repair_execution_failure_records_lineage` and
   `test_oversized_proposal_rejected_by_workflow`.

A fresh code re-review verified all six remediations (zero findings) and
returned `READY FOR REAL PREVIEW/REPAIR SMOKE`. The real smoke ran PASS on
that code. A subsequent fresh freeze review returned `READY TO FREEZE G-04`
with only non-blocking hardening notes (thread-safety under a lock, preview
exception-exhaustiveness, proposal-hash representation, initial-attempt
lineage note), all applied in the same pass. Final tree: 881 tests passed,
4 skipped; smoke 5/5 demos; gates green.
