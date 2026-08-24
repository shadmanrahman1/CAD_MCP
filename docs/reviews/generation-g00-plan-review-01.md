# Generation Track G-00 plan review 01 and remediation

## Review

A fresh independent reviewer context (no authorship exposure to the G-00
documents) audited commit `f2ebe4b`: the reuse matrix, supply-chain record,
generation ExecPlan, sidecar spike evidence, all eleven upstream pins against
the on-disk clones, license files at each pin, upstream source claims about
in-process limitations, and an independent reproduction of the in-process
spoke subset (~15/15-equivalent; cold import 3.6 s; Box volume exact;
analytic area 28,200 mm^2 confirmed).

Final recommendation:

```text
FIX PLAN BEFORE IMPLEMENTATION
```

## Findings and remediation

1. HIGH - `jdilla1277/agentcad` was listed as pinned but absent on disk: the
   earlier `Remove-Item AgentCAD` cleanup had deleted the case-insensitively
   colliding `agentcad` directory, and the subsequent n3r clone had silently
   taken its name. Remediation: re-cloned as `agentcad-jdilla` (`7e3a41d`,
   matching the recorded pin), renamed the n3r clone to `agentcad-n3r`
   (`865b7ca`), and disambiguated both matrix rows with explicit clone-dir
   names. Root cause recorded: Windows case-insensitive filesystem collisions
   during external-root housekeeping.
2. MEDIUM - the reuse-matrix spike narrative enumerated "server process
   termination" inside the fifteen checks while the evidence JSON records
   `cold_warmup_import` instead. Remediation: matrix now enumerates exactly
   the fifteen recorded checks and notes termination as an extra observation.
3. MEDIUM - in-process degradation disclosure was incomplete. Remediation:
   supply chain now documents no-crash-containment, absence of operation
   timeouts inside native OCC calls, ignored memory/CPU limits, silent mesh-
   check skips for complex parts in the validity gate, requires verification
   reports to record observed gate depth and skipped classes, and requires
   whole-process-tree termination on orchestrator deadline breach.
4. MEDIUM - relative export paths resolve against the sidecar CWD.
   Remediation: orchestrator must pin sidecar CWD to the workspace root,
   pass absolute artifact paths, and prove both via a confinement regression.
5. SUGGESTION - G-03 risked duplicating upstream `verify_spec`. Remediation:
   ExecPlan now mandates evaluating `verify_spec`/`suggest_spec` as a wrapped
   substrate before building assertion machinery; CADForge keeps report
   ownership.
6. SUGGESTION - integration inventory lacked an HTTP-transport rejection test
   and dunder/getattr sandbox bypass vectors. Both added.
7. LOW - environment `pip-audit` timing moved to first materialization at
   G-02 plus pre-release; worker-vs-in-process choice must be re-evaluated
   per platform at G-09 rather than hardcoded.

## Verification after remediation

- Pins on disk: eleven clones under
  `F:\Skill_WORK\CODE\external\cad-generation`, each SHA matching this
  document's table; licenses unchanged.
- Documentation set updated in place; no production code changed by G-00.

## Re-review

A fresh focused independent reviewer context verified all seven remediations
against the on-disk clones and documents: eleven pins match eleven clones,
the matrix enumerates exactly the fifteen recorded checks, all five in-process
degradation disclosures are present, CWD/path confinement and its regression
are mandated, `verify_spec` substrate evaluation is required before assertion
machinery (both APIs confirmed at pin `af2abe9`), HTTP-rejection and
dunder/getattr regressions are inventoried, and pip-audit/mode-evaluation
timing is corrected. One LOW finding (remediation uncommitted) is closed by
this commit. Final recommendation:

```text
READY FOR IMPLEMENTATION
```
