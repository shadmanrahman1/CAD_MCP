# 006E Dependency Inspection Focused Code Review 06

## Review Scope

Fresh independent static and focused-test review of the current uncommitted
006E lifecycle remediation after Review 05. The review was limited to
closed-document provenance, deleted-object tombstones, recreate candidates,
delayed callbacks, internal-name changes, provenance exhaustion, reference
cleanup, generation teardown, and the regressions intended to close those
findings. FreeCAD was not launched. Production code and tests were not modified.

## Critical Findings

None.

## High Findings

### 1. Closed-document provenance can still be bypassed by a stale handle or delayed create callback

`probe_live()` now rejects a provisional lookup when the document name is in
`closed_document_names`, but it first returns any matching LIVE record
([document_lifecycle.py:148](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L148),
[document_lifecycle.py:153](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L153)).
`commit_live()` does not require `handle.base_state` to remain current and does
not consult `closed_document_names`
([document_lifecycle.py:164](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L164),
[document_lifecycle.py:168](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L168),
[document_lifecycle.py:179](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L179)).
Therefore, a handle obtained before `mark_document_closed()` can recommit the
same weak-reference-capable proxy as LIVE after close. The closed name remains,
but later probes return the new LIVE record before reaching the closed-name
guard.

This was independently reproduced against the current tracker without FreeCAD:
`mark_document_closed(document)` returned `True`, then
`commit_live(document, pre_close_handle)` returned `True` and restored one LIVE
record while `closed_document_names` still contained the document name.

The explicit-create path has the same provenance gap. It rejects only an
already-LIVE record for the exact proxy, commits a new epoch, and then removes
the closed name
([document_lifecycle.py:199](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L199),
[document_lifecycle.py:214](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L214),
[document_lifecycle.py:228](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L228),
[document_lifecycle.py:235](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L235)).
A delayed `slotCreatedDocument()` for the old proxy is accepted whenever
`listDocuments()` temporarily still contains that proxy
([document_lifecycle.py:1043](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L1043),
[document_lifecycle.py:1124](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L1124)).

The focused tests still positively encode this unsafe transition: both
observer-backed identity tests delete and immediately create the same proxy
without replacing the entry in `listDocuments()`, then expect a new identity
([test_active_document_identity.py:156](../../tests/test_active_document_identity.py#L156),
[test_active_document_identity.py:180](../../tests/test_active_document_identity.py#L180),
[test_active_document_identity.py:261](../../tests/test_active_document_identity.py#L261),
[test_active_document_identity.py:285](../../tests/test_active_document_identity.py#L285)).
The direct lifecycle-race test also explicitly re-registers the same closed
proxy
([test_active_document_identity.py:488](../../tests/test_active_document_identity.py#L488),
[test_active_document_identity.py:514](../../tests/test_active_document_identity.py#L514)).

Closed provenance must be authoritative in `commit_live()` and in the explicit
create transition. A pre-close handle and a delayed create event for the retired
proxy must not create a new LIVE epoch.

### 2. A deleted proxy can evade its tombstone by changing its current internal name

The tombstone correctly retains the deleted proxy reference and its name at
deletion
([generation_state.py:42](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L42),
[document_lifecycle.py:671](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L671),
[document_lifecycle.py:690](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L690)).
However, both delayed-change and delayed-create classification first search
tombstones by the proxy's *current* document epoch and current name
([document_lifecycle.py:752](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L752),
[document_lifecycle.py:581](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L581)).
`register_object_live()` likewise rejects only same-name tombstones and does not
first reject an exact `tombstone.object_ref() is object_proxy` match
([document_lifecycle.py:444](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L444),
[document_lifecycle.py:504](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L504)).

Consequently, a deleted proxy tombstoned as `Before` can report `Name="After"`
and pass exact current-membership validation under `After`; its delayed change
falls through to ordinary change-before-create registration
([document_lifecycle.py:819](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L819)).
The same renamed old proxy can take the ordinary explicit-create path at
[document_lifecycle.py:589](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L589).

This was independently reproduced against the current tracker: after create,
delete, `Name` change, and a membership-proven delayed `"Name"` callback, object
lifecycle remained available with one new LIVE record and one pending create
epoch, while the old tombstone also remained. This revives the exact deleted
proxy and leaves contradictory provenance.

Exact deleted-proxy identity must be checked before current name or document
classification. A tombstoned proxy must never enter either ordinary lazy
registration or recreate-candidate registration, regardless of later `Name` or
`Document` values.

### 3. Matching LIVE objects ignore failed membership proof, including on `Name` callbacks

The observer computes exact current membership for every change callback
([document_lifecycle.py:1080](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L1080),
[document_lifecycle.py:1091](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L1091)),
but `mark_object_changed()` consults `current_membership_proven` only when no
LIVE record matches the proxy
([document_lifecycle.py:731](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L731),
[document_lifecycle.py:737](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L737)).
A delayed callback for a previously registered proxy that is no longer the
document's exact current member therefore still increments lifecycle state. A
delayed `"Name"` callback can also replace
`internal_name_at_registration` despite failed membership proof
([document_lifecycle.py:841](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L841),
[document_lifecycle.py:869](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L869)).

The new ambiguity checks compare the proposed name with other records,
tombstones, and candidates, but they do not establish that the callback source
is still authoritative. A stale proxy renamed to an otherwise unused name can
therefore move its lifecycle record away from the name now occupied by the
current wrapper, allowing the current wrapper to enter a second LIVE epoch.

There is a related candidate hole: when an exact recreate candidate changes
name before its create callback, tombstone lookup uses the new name and falls
through to ordinary registration; `register_object_live()` does not reject an
existing candidate for the exact proxy
([document_lifecycle.py:768](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L768),
[document_lifecycle.py:802](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L802),
[document_lifecycle.py:819](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L819)).

The membership proof must gate matching LIVE callbacks as well as unmatched
callbacks. Candidate `Name` changes must either update one exact candidate under
a reviewed transition or fail the object capability closed; they must not
create a parallel pending LIVE record.

## Medium Findings

### 1. Focused regressions still omit the remaining bypasses

The focused lifecycle tests cover same-name delayed object callbacks, a normal
fresh-wrapper recreate, positive `Name` updates, same-name wrapper ambiguity,
and capacity exhaustion
([test_object_lifecycle.py:133](../../tests/test_object_lifecycle.py#L133),
[test_object_lifecycle.py:154](../../tests/test_object_lifecycle.py#L154),
[test_object_lifecycle.py:345](../../tests/test_object_lifecycle.py#L345),
[test_object_lifecycle.py:370](../../tests/test_object_lifecycle.py#L370),
[test_object_lifecycle.py:463](../../tests/test_object_lifecycle.py#L463)).
They do not cover:

- recommitting a pre-close document handle;
- delayed same-proxy `slotCreatedDocument()` while stale membership remains;
- a deleted proxy whose `Name` or `Document` changes before delayed change or
  create;
- a matching LIVE proxy receiving a change with failed membership proof;
- a recreate candidate receiving a `Name` change before create.

The three focused files ran successfully (`76 passed`), but the unsafe
same-proxy document resurrection expectations and these missing negative cases
mean that result is not a sufficient release gate.

### 2. Strong-reference cleanup coverage remains incomplete

The implementation clears lifecycle, tombstone, candidate, and identity object
references on capability failure and generation clear
([generation_state.py:194](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L194),
[generation_state.py:217](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L217),
[generation_state.py:275](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L275)).
Document close also clears matching object, tombstone, and candidate references
([document_lifecycle.py:271](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L271),
[document_lifecycle.py:333](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L333)).

The new tests prove non-weak tombstone/candidate release on document close and a
non-weak pending object release on generation clear
([test_object_lifecycle.py:393](../../tests/test_object_lifecycle.py#L393),
[test_object_lifecycle.py:430](../../tests/test_object_lifecycle.py#L430)).
They still do not retain and inspect non-weak reference holders through object
capability failure, document capability failure, and generation clear for each
of LIVE, tombstone, and recreate-candidate state. Those focused assertions are
needed because fail-closed transitions are now the safety response for several
adversarial callback sequences.

## Verified Review 05 Closures

- Object tombstones retain the exact deleted proxy reference.
- A normal fresh-wrapper recreation records document epoch, internal name,
  tombstone epoch, and exact candidate proxy, and consumes that candidate once.
- Same-name delayed callbacks from the exact deleted proxy fail closed.
- Successful `Name` callbacks update the lifecycle record and reject current
  same-name record, tombstone, and candidate ambiguity.
- Tombstone, recreate-candidate, and closed-document-name capacity checks fail
  the affected capability closed; no FIFO eviction remains.
- Close, capability failure, observer detach, and generation clear contain
  explicit reference-clearing paths.

## Test Execution

```text
uv run pytest tests/test_object_lifecycle.py tests/test_active_document_identity.py tests/test_addon_commands.py -q
76 passed in 6.30s
```

## Recommendation

FIX BEFORE REAL GUI SMOKE
