# 006C Active Document Inspection Code Focused Review 02

## Review Scope

Independent read-only review of the uncommitted 006C remediation against base
commit `16b845d`, focused on H1-H3, M1-M2, regression safety, packaging, and
readiness for real FreeCAD smoke. The reviewer did not modify files or launch
FreeCAD.

## Remaining Blockers

### High: H2 remediation regresses frozen `dispatcher.probe` behavior

The shared dispatched-method presence check requires an explicit `params`
member for both `document.get_active` and `dispatcher.probe`. The frozen generic
request contract allows omitted probe params to default to `{}`. A direct socket
reproducer returned `INVALID_DISPATCH_PARAMS` for an otherwise valid probe.
Existing omitted-member coverage exercised only `document.get_active`.

### Medium: M1 remediation can terminate without a structured response

The expression testing raw `payload["method"]` membership in the dispatched
method set assumes the unvalidated value is hashable. A request containing
`"method": []` raises `TypeError` and closes the connection without a
`ResponseEnvelope`. Existing malformed-envelope tests did not cover
container-valued methods.

## Resolved Findings

- H1: lifecycle epochs and close tombstones prevent same-proxy stale identity
  revival in the automated model.
- H2: `document.get_active` omitted or malformed params are rejected before
  dispatcher and identity access, but the probe regression keeps the overall
  finding open.
- H3: terminal-attempt state exclusively controls the final adapter error.
- M1: required-field and authentication precedence pass for covered shapes, but
  malformed container-valued methods remain open.
- M2: random-source, validation, collision, entry-construction, snapshot, and
  lifecycle-precondition failures are normalized without partial current
  document allocation.

## Lifecycle Identity Verdict

Pass in automated fake/runtime coverage. Real FreeCAD observer attachment,
callback behavior, proxy weak-reference behavior, and same-proxy reuse remain
real-runtime risks.

## Request Validation Verdict

Fail. `document.get_active` validation is pre-dispatch, but probe compatibility
and unvalidated method handling require remediation.

## Terminal-attempt Classification Verdict

Pass. A first-attempt disappearance does not override the second attempt's
getter or instability failure.

## Atomic ID Generation Verdict

Pass for the reviewed M2 failure model.

## Envelope And Regression Verdict

Fail. Frozen envelope types are unchanged, but a malformed method can bypass
structured serialization by crashing the handler.

## Packaging Verdict

Pass at the static and staged-test level. The three new runtime modules are
included and staged import tests pass. The reviewer did not rebuild the add-on.

## Real-FreeCAD-only Risks

Observer API availability and callback details, callback thread, detach
behavior, document-proxy weak references, `isModified()` behavior, staged loader
execution, and close/switch timing still require the real GUI smoke.

## Scope Verdict

Pass. No public MCP document tool, object listing, mutation, recompute,
arbitrary Python, or filesystem document operation was introduced.

## Independent Verification

- `git diff --check`: passed
- Ruff: passed
- Format check: passed
- Pyright: passed
- Full pytest: `321 passed`
- Focused pytest: `111 passed`
- Direct socket reproducers: exposed the two blockers above

## Recommendation

`FIXES STILL REQUIRED`
