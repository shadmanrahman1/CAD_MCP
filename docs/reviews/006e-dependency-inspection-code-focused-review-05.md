# 006E Dependency Inspection Focused Code Review 05

## Review Scope

Fresh independent static review of the current uncommitted lifecycle remediation.
The review was limited to the real FreeCAD change-before-create callback order,
one-shot create confirmation, delete and close provenance under temporarily stale
membership, wrapper ambiguity, lazy probe paths, reference cleanup, generation
teardown, and focused regressions. FreeCAD was not launched and no tests were
run.

## Critical Findings

None.

## High Findings

### 1. Closed-document provenance is bypassed by the normal lazy inspection path

`mark_document_closed()` records the closed internal name and retires the
document epoch, but `probe_live()` does not consult `closed_document_names`; it
returns a fresh provisional epoch for the same proxy. `commit_live()` can then
commit that epoch without requiring `slotCreatedDocument()` provenance
([document_lifecycle.py:146](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L146),
[document_lifecycle.py:157](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L157),
[document_lifecycle.py:242](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L242)).
`IdentitySession.probe_live_document()` exposes exactly this path to active,
object-list, and dependency inspections
([identity_session.py:316](../../apps/freecad_addon/OpenCADBridge/identity_session.py#L316)).

The existing observer-backed regression positively expects the unsafe outcome:
after `slotDeletedDocument(document)`, resolving the same proxy immediately
creates a new document ID
([test_active_document_identity.py:156](../../tests/test_active_document_identity.py#L156)).
The direct tracker regression has the same expectation
([test_active_document_identity.py:224](../../tests/test_active_document_identity.py#L224)).
If FreeCAD temporarily retains a closed proxy in `activeDocument()` or
`listDocuments()`, an inspection can therefore resurrect it even though late
observer callbacks are blocked.

Closed provenance must be checked by every provisional document path, not only
`register_object_live()`. A closed document may become live again only through
an exact, current-membership-proven `slotCreatedDocument()` event that creates a
new epoch and consumes the closed provenance.

### 2. Tombstone reuse is not tied to one-shot change-before-create provenance

For an object with a matching tombstone, `mark_object_changed()` only advances
the revision; it records no candidate proxy reference or pending create
provenance
([document_lifecycle.py:659](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L659)).
The next unmatched `slotCreatedObject()` unconditionally passes
`allow_tombstone_reuse=True`
([document_lifecycle.py:529](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L529)).
That removes every same-name tombstone and installs a fresh LIVE epoch
([document_lifecycle.py:475](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L475),
[document_lifecycle.py:497](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L497)).

Consequently, delayed `delete -> changed -> created` callbacks for the old proxy
can revive it while `getObject(Name)` still reports stale exact membership. The
one-shot `pending_object_create_epochs` check protects only the initial
non-tombstoned changed-before-created path
([document_lifecycle.py:560](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L560)).
The current test accepts the deleted proxy's later create as a valid recreation,
so it does not distinguish a fresh create from delayed callbacks
([test_object_lifecycle.py:133](../../tests/test_object_lifecycle.py#L133)).

Tombstone reuse needs exact generation-owned candidate provenance, including
document epoch, internal name, and proxy identity. The create callback must
consume that candidate exactly once; a create with no matching pending
candidate must fail closed.

### 3. Internal-name changes leave lifecycle provenance stale

On a matching `"Name"` callback, `mark_object_changed()` removes identity
entries but does not replace `ObjectLifecycleRecord.internal_name_at_registration`
with the current validated name
([document_lifecycle.py:691](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L691)).
Deletion later writes the stale registration name into the tombstone
([document_lifecycle.py:596](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L596)).
The same stale value is also used for different-wrapper ambiguity checks
([document_lifecycle.py:350](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L350),
[document_lifecycle.py:465](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L465)).

After an internal-name change, a different wrapper carrying the current name can
therefore evade the same-document-epoch/name guard, and a late change after
deletion can evade the tombstone. The dependency regression proves object-ID
rotation after a name change but does not assert lifecycle-name replacement,
wrapper rejection, or deletion safety
([test_dependency_graph_adapter_fake.py:780](../../tests/test_dependency_graph_adapter_fake.py#L780)).

The lifecycle record must atomically adopt the validated current internal name
on the callback, with duplicate-name ambiguity checked before replacement.
Focused tests must cover rename followed by wrapper replacement and rename
followed by delete with retained membership.

### 4. Safety provenance is silently evicted after 500 entries

Object tombstones and closed document names are both truncated with
`MAX_OBJECTS_PER_RESPONSE`
([document_lifecycle.py:299](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L299),
[document_lifecycle.py:596](../../apps/freecad_addon/OpenCADBridge/document_lifecycle.py#L596)).
That response-page limit is 500, while the supported document object count is
1,000,000
([limits.py:24](../../packages/protocol/opencad_protocol/limits.py#L24)).

After enough deletes or closes in one generation, a delayed callback for an
evicted entry can take the unmatched lazy-registration path and create a new
LIVE epoch. Silent FIFO eviction makes tombstones non-authoritative and
reintroduces both Review 04 failures deterministically. Provenance exhaustion
must fail the affected lifecycle capability closed, or use a reviewed bounded
representation whose eviction cannot authorize an old proxy. It must not reuse
a response truncation limit as a lifecycle safety limit.

## Medium Findings

### 1. Strong-reference and generation teardown tests do not exercise the new state

The coordinator clears lifecycle and identity references on capability failure
and generation teardown, and resetting to a fresh inactive state also drops
pending epochs, tombstones, and closed names
([generation_state.py:182](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L182),
[generation_state.py:254](../../apps/freecad_addon/OpenCADBridge/generation_state.py#L254)).
Those implementation paths are structurally sound.

Coverage is incomplete, however. The focused lifecycle teardown test creates
weak-reference-capable fakes and checks only availability and record count
([test_object_lifecycle.py:430](../../tests/test_object_lifecycle.py#L430)).
The command cleanup test uses a non-weak-reference document but verifies only
inactive/global state, not that the fallback holder released the proxy
([test_addon_commands.py:623](../../tests/test_addon_commands.py#L623)).
There is no regression that creates a non-weak-reference inferred object with a
pending create epoch, then proves exact reference release and clearing of
pending/tombstone/closed-name state on delete, capability failure, document
close, and generation clear.

### 2. The focused tests encode or omit the remaining bypasses

The new tests correctly cover initial `changed -> created`, duplicate create,
temporarily retained object/document membership, and unchanged-name wrapper
ambiguity
([test_object_lifecycle.py:81](../../tests/test_object_lifecycle.py#L81),
[test_object_lifecycle.py:166](../../tests/test_object_lifecycle.py#L166),
[test_object_lifecycle.py:225](../../tests/test_object_lifecycle.py#L225)).
They do not cover closed-document lazy probing, delayed create without exact
candidate provenance, internal-name mutation safety, or provenance-cap
exhaustion. One test explicitly accepts tombstone reuse by the same deleted
proxy, and the identity tests explicitly accept lazy same-proxy document
resurrection. Those expectations must be replaced before this remediation can
serve as a regression gate.

## Low Findings

None.

## Verified Properties

- The observed initial FreeCAD `changed -> created` order creates one LIVE epoch,
  records one pending confirmation, and consumes it once.
- A repeated create after that confirmation fails the object capability closed.
- Same document epoch plus unchanged internal name plus a different wrapper is
  rejected in both observer registration and object lazy probing.
- Delete and document-close paths remove matching pending create epochs.
- Capability failure and generation clear remove state-owned references and
  reset the new provenance collections.
- Observer disablement precedes detach cleanup, so callbacks from a detached old
  generation are ignored.

## Residual Risks

This was a static review. The real FreeCAD callback sequence is now represented
for the initial create case, but delete/recreate ordering, internal-name changes,
and delayed callback behavior still need instrumented runtime confirmation after
the blocking paths and regressions are corrected. The review also did not
execute the automated suite, so test-pass status is not asserted.

## Recommendation

**FIX BEFORE REAL GUI SMOKE**
