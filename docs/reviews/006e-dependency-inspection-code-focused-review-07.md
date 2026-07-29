# 006E Dependency Inspection Focused Code Review 07

## Review Scope

Fresh independent review of the current uncommitted 006E lifecycle remediation
after Review 06. The review was limited to pre-close document handles, delayed
document-create callbacks, replacement-document provenance, deleted-object
tombstones, recreate candidates, exact membership proof, reference cleanup,
generation teardown, provenance exhaustion, and the focused regressions for
those paths. FreeCAD was not launched. Production code and tests were not
modified.

## Critical Findings

None.

## High Findings

### 1. Lazy object inspection bypasses exact tombstone and recreate-candidate provenance

`mark_object_changed()` now correctly rejects failed membership proof and an
exact tombstoned proxy before reading its mutable `Document` or `Name`
([document_lifecycle.py:788](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L788)).
`register_created_object()` also rejects an exact tombstoned proxy and rejects
an exact candidate that no longer matches its recorded document/name
([document_lifecycle.py:621](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L621),
[document_lifecycle.py:646](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L646)).

The inspection path does not apply those exact-proxy guards. `probe_object()`
reads the proxy's current name, checks LIVE records by exact proxy, and then
checks tombstones only by the current document epoch and current name. It never
rejects `tombstone.object_ref() is object_proxy` or
`candidate.object_ref() is object_proxy`
([document_lifecycle.py:411](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L411),
[document_lifecycle.py:434](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L434)).
It can therefore return a provisional handle for:

- the exact deleted proxy after that proxy changes `Name` or `Document`; and
- the exact recreate candidate after that candidate changes `Name` or
  `Document`.

That provisional handle is not harmless. `PreparedObjectBatch.select_prefix()`
turns selected provisional handles into LIVE lifecycle records and object
identity entries
([identity_session.py:163](../../apps/freecad_addon/OpenCADBridge/identity_session.py#L163),
[identity_session.py:176](../../apps/freecad_addon/OpenCADBridge/identity_session.py#L176),
[identity_session.py:227](../../apps/freecad_addon/OpenCADBridge/identity_session.py#L227)).
This permits the candidate to create a parallel record while its original
candidate remains, and permits the exact deleted proxy to evade its tombstone
without any observer callback.

An independent deterministic tracker reproduction changed an exact deleted
proxy from `Before` to `After`; `probe_object()` returned
`provisional=True` while the tombstone remained and object lifecycle stayed
available. The same reproduction changed an exact recreate candidate's name;
`probe_object()` again returned `provisional=True` while the candidate remained.

`probe_object()` must reject exact tombstone and exact candidate references
before mutable name/document classification. Prepared object commits should
also defensively reject selected provisional handles that conflict with current
tombstone or candidate provenance.

### 2. A valid replacement discards the retired document reference, allowing a later old-proxy revival

The immediate Review 06 races are fixed: `commit_live()` now requires the
handle's exact base state to remain current, so a pre-close handle cannot
recommit after `mark_document_closed()`
([document_lifecycle.py:176](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L176)).
`register_created_document()` also rejects the exact closed proxy while its
tombstone exists
([document_lifecycle.py:238](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L238)).

However, successful registration of a fresh same-name replacement removes the
closed name, removes the matching tombstone, and clears its document reference
([document_lifecycle.py:267](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L267),
[document_lifecycle.py:273](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L273),
[document_lifecycle.py:285](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L285)).
After that transition there is no exact retired-proxy provenance. A delayed
create for the old proxy with current membership proof finds no exact LIVE
record and no tombstone, then commits another LIVE record
([document_lifecycle.py:231](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L231),
[document_lifecycle.py:250](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L250)).
The lazy `probe_live()` path has the same gap after the closed name is removed
([document_lifecycle.py:155](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L155),
[document_lifecycle.py:158](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L158)).

An independent deterministic reproduction produced:

```text
replacement_ok: True
delayed_old_ok: True
available: True
live_records: 2
```

Both records had the same document internal name. Exact membership proof is
necessary, but it does not prove that a previously retired exact proxy is a
fresh document. Retired exact-proxy provenance must remain authoritative for
the generation after a replacement consumes the same-name reopen transition.
The implementation must still release non-weak references through a bounded,
fail-closed ownership design.

## Medium Findings

### 1. Focused regressions do not exercise the two remaining bypasses

The document tests independently prove a fresh replacement and an immediate
same-proxy rejection
([test_active_document_identity.py:232](../../tests/test_active_document_identity.py#L232),
[test_active_document_identity.py:253](../../tests/test_active_document_identity.py#L253)),
but do not deliver the old proxy after the fresh replacement has consumed the
tombstone. The object tests prove callback-path rejection after deleted-proxy
and candidate mutation
([test_object_lifecycle.py:393](../../tests/test_object_lifecycle.py#L393),
[test_object_lifecycle.py:439](../../tests/test_object_lifecycle.py#L439)),
but do not call `probe_object()` or commit an inspection batch in those states.

Regression coverage must include both lazy probes and their prepared identity
commit boundaries, not only observer callbacks.

### 2. Generation-teardown reference coverage remains partial

The implementation structurally clears document records/tombstones and object
records/tombstones/candidates on capability failure and generation clear
([generation_state.py:217](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L217),
[generation_state.py:227](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L227),
[generation_state.py:289](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L289)).
Document close also clears removed object tombstone and candidate references
([document_lifecycle.py:310](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L310),
[document_lifecycle.py:380](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L380)).

Focused tests now prove object tombstone/candidate release on document close and
object-capability failure, plus pending LIVE reference release on generation
teardown
([test_object_lifecycle.py:464](../../tests/test_object_lifecycle.py#L464),
[test_object_lifecycle.py:501](../../tests/test_object_lifecycle.py#L501),
[test_object_lifecycle.py:534](../../tests/test_object_lifecycle.py#L534)).
They still do not retain non-weak document-tombstone and object
tombstone/candidate holders through generation teardown and assert every holder
is cleared. This is a coverage gap rather than a newly observed cleanup defect.

## Verified Review 06 Closures

- A pre-close document handle cannot recommit because the exact base state must
  still be current.
- An immediate delayed same-proxy `slotCreatedDocument()` is rejected and fails
  document lifecycle closed.
- A fresh different-proxy replacement with exact membership proof creates a new
  document epoch.
- Observer change callbacks require exact current membership before matching
  either LIVE or unmatched objects.
- Exact deleted-proxy observer callbacks cannot evade tombstones through
  `Name` or `Document` changes.
- Exact recreate-candidate observer callbacks fail closed when recorded
  `Name`/`Document` provenance changes and cannot create a second callback-path
  record.
- Capability failure, document close, observer detach, and generation clear
  contain explicit reference-clearing paths.
- Document tombstone, object tombstone, recreate-candidate, and lifecycle-record
  capacity checks fail the affected capability closed. No provenance FIFO
  eviction remains
  ([document_lifecycle.py:304](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L304),
  [document_lifecycle.py:567](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L567),
  [document_lifecycle.py:744](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L744),
  [document_lifecycle.py:879](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L879)).

## Test Execution

```text
uv run pytest tests/test_object_lifecycle.py tests/test_active_document_identity.py tests/test_addon_commands.py -q
82 passed in 6.35s
```

One inline `uv run python -` deterministic tracker reproduction was also run.
It reproduced both High findings without FreeCAD. No production or test file
was changed.

## Residual Risks

The real FreeCAD initial `changed -> created` order remains represented by the
focused suite, but the release gate must cover inspection-time lazy lifecycle
registration as well as observer callbacks. Real runtime testing should remain
blocked until retired document identity and exact object tombstone/candidate
provenance are authoritative across every registration and prepared-commit
path. Non-weak reference retention for any strengthened provenance also needs
explicit bounded teardown tests.

## Recommendation

**FIX BEFORE REAL GUI SMOKE**
