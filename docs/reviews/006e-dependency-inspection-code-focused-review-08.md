# 006E Dependency Inspection Focused Code Review 08

## Critical Findings

None.

## High Findings

None.

## Medium Findings

None.

## Low Findings

### 1. Candidate-side prepared-boundary coverage is not a permanent regression test

The focused suite permanently covers a forged provisional handle for an exact
tombstoned proxy
([test_object_identity.py:125](../../tests/test_object_identity.py#L125)).
The equivalent recreate-candidate branch is implemented by the same defensive
check
([identity_session.py:414](../../apps/freecad_addon/OpenCADBridge/identity_session.py#L414))
and passed an independent deterministic reproduction, but it is not yet pinned
by a named test. This is a non-blocking coverage improvement because the normal
inspection path cannot obtain such a handle: `probe_object()` rejects exact
tombstone and candidate references before reading mutable object fields
([document_lifecycle.py:442](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L442)).

## Review 07 Closure

- Exact tombstoned and recreate-candidate proxies are rejected in the lazy
  inspection path before `Name` is read
  ([document_lifecycle.py:430](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L430)).
- `IdentitySession.prepare_object_snapshot()` independently rejects conflicting
  provisional handles before IDs or prepared state are produced
  ([identity_session.py:401](../../apps/freecad_addon/OpenCADBridge/identity_session.py#L401)).
- Closed-document tombstones remain generation-owned after a valid same-name
  replacement. Both lazy probe and explicit create continue to reject every
  retired exact proxy
  ([document_lifecycle.py:150](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L150),
  [document_lifecycle.py:247](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L247)).
- Fresh repeated same-name document replacements remain possible: the
  close-name gate is consumed by a valid replacement while historical exact
  proxy tombstones remain authoritative.
- Successful object recreation now has symmetric provenance: it retains the
  retired tombstone and changes only `pending_recreate` to `False`, while
  consuming the exact recreate candidate
  ([generation_state.py:49](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L49),
  [document_lifecycle.py:677](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L677)).
  A later deletion creates a new pending tombstone, so repeated fresh
  replacement remains possible without reauthorizing an older proxy.
- The full `changed -> created`, `delete -> changed -> created`, duplicate
  create, rename, membership-failure, and prepared-commit paths fail closed on
  ambiguity. No new High state-machine blocker was found.
- Non-observer weak-reference behavior remains compatible; the stricter
  retained provenance is observer-owned and does not alter the frozen
  weak-reference identity flow.
- Document tombstone, object tombstone, candidate, pending-create, and lifecycle
  record growth are bounded. Exhaustion fails the affected capability closed
  instead of evicting safety provenance
  ([document_lifecycle.py:335](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L335),
  [document_lifecycle.py:605](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L605),
  [document_lifecycle.py:783](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L783)).
- Document close, capability failure, observer detach, and generation teardown
  clear weak and strong reference holders. Historical references intentionally
  retained for safety are released at those terminal boundaries
  ([generation_state.py:203](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L203),
  [generation_state.py:290](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L290)).

## Verification

```text
uv run pytest tests/test_object_lifecycle.py tests/test_active_document_identity.py tests/test_object_identity.py tests/test_addon_commands.py -q
93 passed in 6.33s
```

Independent deterministic reproductions also passed for:

- exact tombstone and exact candidate rejection at the prepared boundary;
- old document probe and create rejection after a valid replacement;
- three-generation document replacement with retained retired provenance;
- repeated object delete/recreate with every consumed tombstone retained as
  `pending_recreate=False`.

FreeCAD was not launched. Production code and tests were not edited by this
review.

## Residual Risks

Real FreeCAD still needs to confirm callback ordering for delete/recreate and
the retained-provenance behavior with actual proxy wrappers. The candidate-side
prepared-boundary reproduction should become a permanent regression test during
the next test-only cleanup.

## Recommendation

**READY FOR REAL GUI SMOKE**
