# 006G Targeted Object Property Inspection Planning Status

## Status

```text
006G PLAN APPROVED - READY FOR IMPLEMENTATION
```

006G production implementation has not started. FreeCAD has not been launched,
the installed add-on has not been changed, and no commit or tag has been made.

## Frozen predecessor

- branch at preflight: `feat/006f1-setup-doctor-alpha-packaging`;
- frozen commit: `e727afea8db9818ec60f5850f77000dca65b4c93`;
- annotated tag: `setup-doctor-alpha-v0.7.1`;
- implementation branch: `feat/006g-targeted-object-property-inspection`;
- package version: 0.7.1;
- bridge version: 0.1.0;
- protocol version: 0.1;
- public surface: exactly five read-only tools;
- pre-change automated gate: Ruff PASS, format PASS, Pyright PASS, and
  689 pytest tests PASS.

Pre-existing untracked external-CAD planning artifacts are unrelated to 006G
and remain untouched and unstaged.

## Selected 006G boundary

- new public tool: `cadforge_inspect_object`;
- public input: exactly `object_ref`;
- new internal method: `object.inspect`;
- bridge params: exactly `object_id`;
- object resolution: current frozen opaque ID only;
- result: proposed `targeted-object-inspection/0.1`;
- property selection: server-owned static registry only;
- capture: at most two GUI-thread attempts;
- completion: existing prepared dispatcher commit only;
- canonical response ceiling: 65,536 bytes including newline;
- public product target: 0.8.0;
- mutation, arbitrary properties, 006H, and CAD Skills: excluded.

## Planning artifacts

- Work reconciliation:
  `docs/project-control/006g-work-reconciliation.md`;
- ExecPlan:
  `docs/execplans/issue-006g-targeted-object-property-inspection.md`;
- proposed architecture:
  `docs/adr/ADR-0007-targeted-object-property-inspection.md`;
- independent review target:
  `docs/reviews/006g-targeted-object-property-inspection-plan-review-01.md`.

## Review gate

Production code may begin only after a fresh independent reviewer returns
exactly:

```text
READY FOR IMPLEMENTATION
```

Any other recommendation triggers planning-only remediation and another fresh
focused review. A self-review cannot satisfy the gate.

Independent Plan Review 01 is preserved at
`docs/reviews/006g-targeted-object-property-inspection-plan-review-01.md` and
recommended `FIX PLAN BEFORE IMPLEMENTATION`. Its five High findings and one
Medium finding were remediated in the reconciliation, ExecPlan, and proposed
ADR. The remediation narrows production property support to native
Boolean/Quantity descriptors, fixes the public wire-string input, freezes the
per-tool 0.7/0.8 schema split, makes the handshake capability an explicit
inspection/health/doctor gate, and separates bridge-line from public MCP byte
rules.

Fresh independent Plan Review 02 is preserved at
`docs/reviews/006g-targeted-object-property-inspection-plan-review-02.md`. It
verified every Review 01 correction, recorded no remaining finding, marked all
28 requested criteria PASS, and returned exactly:

```text
READY FOR IMPLEMENTATION
```

The planning gate is satisfied. This does not satisfy the later independent
code, real-runtime, evidence, or freeze gates.

## Current non-actions

- No protocol or production module changed.
- No test implementation added.
- No package version changed.
- No staged add-on or alpha bundle built for 006G.
- No installed add-on replaced.
- No runtime evidence created.
- No FreeCAD process launched.
- No commit, tag, or push made.
- No external Work file modified.
- No 006H, mutation, or CAD Skills implementation started.
