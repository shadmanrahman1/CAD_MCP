# Generation G-02 code review 01 and remediation

## Review

A fresh independent reviewer context (no authorship exposure) reviewed the
full G-02 working tree: the generation package
(`packages/generation/opencad_generation/`), the smoke script, five test
files, packaging wiring, the plan's remediated state, upstream tool sources
at pin `af2abe9a11831bb37fba5bb99577d7435f7194f3`, and the real smoke
evidence. The reviewer independently re-ran ruff, pyright, and the fake-layer
test suite.

Final recommendation:

```text
FIX BEFORE REAL GENERATION SMOKE
```

## Findings and remediation

1. HIGH - gate-depth recording read `skipped`/`skipped_checks`, keys the
   pinned upstream never emits; its gate reports `mesh_check`
   (`exact-subprocess`/`exact`/`fast`/`skipped`) plus a `warnings` list, so a
   shallow in-process gate could masquerade as full. Remediation: the parser
   now records `gate_passes_gate`, `mesh_check`, any skipped payload, and up
   to five warnings into the validation summary carried by every manifest.
   Regressions use realistic upstream payloads including a
   `mesh_check=skipped` variant. Proven live during smoke:
   `mesh_check=exact` recorded with the honest disjoint-bodies warning.
2. MEDIUM - the part census swallowed mid-census transport failures as
   ARTIFACT_MISSING. Now SIDECAR_TIMEOUT, SIDECAR_DIED,
   BACKEND_UNAVAILABLE, and MEASUREMENT_PARSE_FAILED re-raise unchanged.
3. MEDIUM - forbidden launch-flag detection used whole-token equality;
   `--transport=http`-style forms passed. Now prefix and `=` forms are
   rejected, with parametrized negative tests.
4. MEDIUM - `Build123dMcpBackend.start()` orphaned a previously live
   controller. It now closes any existing controller before constructing a
   new one.
5. MEDIUM - lifecycle matrix gaps: exited-PID kill race, death-during-request,
   out-of-order response correlation, warmup idempotence with a distinct
   warmup deadline, and additional forbidden-flag forms are all covered by new
   deterministic tests. The junction fallback makes the symlink-escape
   confinement test exercise the realpath check on hosts without symlink
   privileges.
6. MEDIUM - generation-environment pip-audit was unrecorded. The frozen
   requirement set is committed as
   `tests/evidence/generation-backend/environment-freeze.txt`; audit result:
   no known vulnerabilities, with the locally built dev version of
   build123d-mcp skipped as documented policy.
7. MEDIUM - demo fixtures asserted bounding height 780 against a 750 design.
   All fixtures corrected to 750.
8. LOW - missing-parameter validation ran after feasibility indexing; order
   inverted so incomplete sets raise the typed RECIPE_INFEASIBLE error.
9. LOW - failure text could embed host paths; a sanitizer strips drive-letter
   paths (both separators) from surfaced backend failures, covered by test.
10. LOW - protocol edges: startup breach raises SIDECAR_STARTUP_TIMEOUT;
    close-failed pendings map to lifecycle codes; server-initiated requests
    with integer ids receive JSON-RPC -32601 replies; each behavior pinned by
    regression.

Also adopted: `generate_parts` takes an explicit validation target from the
service instead of hardcoding a recipe name.

## Verification after remediation

- Fake-layer suites: 40 passed, 1 skipped (real-sidecar tests env-gated).
- Full repository suite on the final tree: 854 passed, 4 skipped.
- Ruff check/format clean; Pyright 0 errors; Bandit medium/high 0.
- Fresh post-remediation real smoke: 11/11 runs generated through the pinned
  sidecar; measurements kernel-exact; manifests hash-consistent; process tree
  gone after close.

A subsequent fresh freeze review returned `FIX BEFORE FREEZE` on one BLOCKING
documentation gap (this record and the plan gate history), two untested
remediated behaviors, and minor doc items; all were remediated in the same
pass that created this file, including regressions for the startup-timeout
mapping, integer-id method-not-found replies, and path sanitization, removal
of a dead skip case and a duplicated plan bullet, forward-slash drive-path
sanitization, and a recorded note that STEP exports embed timestamps and are
not byte-deterministic across runs (STL is).
