# Generation G-03 code review 01 and remediation

## Review

A fresh independent reviewer context (no authorship exposure) reviewed the
full G-03 tree: the additive DesignSpec discriminator, the verification
engine (`tolerance.py`, `observations.py`, `plan.py`, `evaluator.py`,
`report.py`), the backend observation snippet, the rewritten service flow,
the bracket recipe and smoke runner, all G-03 tests, and the real smoke
evidence — cross-checked against upstream sources at pin `af2abe9`.

Final recommendation:

```text
FIX BEFORE REAL VERIFICATION SMOKE
```

## Findings and remediation

1. HIGH - the observation snippet's blanket exception swallow could turn a
   crashed hole detector into a well-formed payload with an empty/partial
   hole list, producing mixed fail/not_evaluable statuses indistinguishable
   from genuine bad geometry. Remediation: the snippet emits a
   `holes_error` flag; `GeometryObservations` carries it; every hole
   assertion maps it to `not_evaluable`; regression test pins that the
   aggregate becomes `not_verified`, never a geometric fail.
2. MEDIUM - the promised `VERIFICATION_INFRASTRUCTURE_FAILED` state was not
   implemented. Remediation: new `GenerationErrorCode`, and the service wraps
   observe-phase SIDECAR_TIMEOUT/SIDECAR_DIED/BACKEND_UNAVAILABLE into it;
   regression test proves a dead sidecar during observation raises the typed
   infrastructure error rather than any assertion result.
3. MEDIUM - deleting `run_g02_table_smoke.py` broke the documented G-02
   runbook. Remediation: runbook now points at the superseding
   `run_g03_verification_smoke.py`.
4. LOW - volume-benchmark tolerance now serializes its effective absolute
   floor (`floor_mm3`) so third parties can recompute verdicts.
5. LOW - malformed kernel payloads raise typed MEASUREMENT_PARSE_FAILED
   instead of raw KeyError/TypeError.
6. LOW - component-less specs with wall_thickness assertions raise a typed
   ProtocolValidationError at plan compile time.
7. LOW - census evidence label renamed to `registry_targets_census` to match
   its actual scope; run-name collision probing generalized per assembly
   target; dead test helper removed.

A subsequent fresh freeze review verified every remediation, independently
re-ran the focused suites (75 passed), cross-checked manifest/report SHA-256
pairing on the real workspace artifacts, confirmed scope hygiene (no FreeCAD
coupling, no public MCP changes, no G-04 leakage), and returned
`READY TO FREEZE G-03` after two final polish items were applied in the same
pass: the observe-phase wrap gained its regression test, and the thickness
guard plus tolerance constants were tightened (typed error; constants moved
to `tolerance.py`). The freeze-condition wording was also corrected: the
unsupported-assertion proof is schema-level rejection, with the evaluator's
unsupported-kind branch retained as defense in depth.
