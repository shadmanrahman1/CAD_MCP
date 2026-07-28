# 006D Object Summary Inspection Plan Review 01

## Executive verdict

The milestone is well scoped and the method/envelope direction is sound, but
the plan is not implementation-ready. The principal blocker is the unresolved
race between dispatcher abandonment and identity commit. Several identity,
capture, and resource-bound guarantees also need more precise algorithms and
tests.

`relationship_scope="not_inspected"` is sufficient when mandatory on the
collection and enforced against every nested relationship array. Count/byte
truncation without cursors is also coherent as an explicitly lossy
current-snapshot prefix.

This was a read-only review. No tests were run and FreeCAD was not launched.

## Critical findings

### C1. Dispatcher abandonment is not atomic with identity commit

**Severity:** Critical, blocker.

**References:** ExecPlan sections `Atomic identity-allocation algorithm`,
`Response byte-size enforcement`, and `Acceptance criteria`;
`apps/freecad_addon/OpenCADBridge/gui_dispatcher.py` timeout/completion paths;
`apps/freecad_addon/OpenCADBridge/readonly_adapter.py` current identity commit.

**Concrete failure:** The GUI operation can commit document, object, and
snapshot IDs, then return after the handler has timed out or Stop has marked
the completion abandoned. `completion.complete()` then fails, the caller
receives a bridge timeout, but identity state changed, contradicting the plan's
claim that failed or discarded attempts commit no IDs. A socket delivery
failure after commit creates a similar unavoidable boundary.

**Minimal correction:** Define a dispatcher-level prepared-result protocol.
After stable capture and exact sizing, atomically reserve completion before the
deadline. If timeout or Stop wins, discard the provisional batch. If
reservation wins, timeout or Stop may not reclassify it; recheck lifecycle and
generation, commit, then complete. Revise the transport guarantee: no
uncommitted ID may be serialized or sent, but a socket failure after accepted
commit may leave valid internal mappings.

**Required regression test:** Use barriers to force both race outcomes:
timeout wins and issued-ID counts remain unchanged; commit reservation wins
and produces exactly one terminal success. Add Stop-versus-commit and
post-commit socket-failure cases.

## High findings

### H1. The object lifecycle state machine is underspecified

**Severity:** High, blocker.

**References:** ExecPlan sections `Object identity design`, `Object lifecycle
design`, and `Real FreeCAD smoke plan`; 006C manual evidence; current
`document_lifecycle.py` binding.

**Concrete failure:** The repository proves only document-proxy and
`slotDeletedDocument` behavior. The plan does not define provisional, live,
and dead object-record transitions, duplicate or out-of-order callbacks, or
precisely when nonweak provisional references are cleared. A missed or
mismatched delete callback followed by same-proxy and same-Name reuse could
revive an old ID.

**Minimal correction:** Specify one generation-owned lifecycle state machine,
preferably behind one combined observer: provisional/live/dead records,
idempotent create/delete/close transitions, document-close cascade, exact-proxy
matching, callback-thread failure, and cleanup of every provisional strong
reference. Object listing must remain unavailable until pinned-runtime
behavior passes the real gate.

**Required regression test:** Cover create-before-first-inspection, duplicate
create/delete, delete-before-create, same-proxy recreation, callback proxy
mismatch, callback after detach, document-close cascade, wrong-thread
callback, and weak/nonweak reference cleanup.

### H2. The proposed capture reads `document.Objects` more than once per phase

**Severity:** High, blocker.

**References:** ExecPlan `Snapshot consistency algorithm`; the 006C scalar
reader in `readonly_adapter.py`.

**Concrete failure:** The plan reuses the 006C document scalar set, whose
object count comes from `document.Objects`, then reads `document.Objects`
again. The same duplication occurs in the second half. Counts and prefixes can
therefore come from different collection instances, allowing an internally
mixed capture.

**Minimal correction:** Read document Name, Label, and modified state
separately. In each phase, read `document.Objects` exactly once and derive both
total count and candidate prefix from that same value.

**Required regression test:** Use an `Objects` getter that alternates
collections on every access. A stable success must use exactly two accesses
total, while mismatched phases must retry or fail.

### H3. `has_shape` is redefined as property declaration, not shape presence

**Severity:** High, blocker.

**References:** ExecPlan `ObjectSummary field mapping`; frozen Issue 006 plan;
frozen `ObjectSummary` in `inspection.py`.

**Concrete failure:** An object with a declared but null `Shape` property would
return `has_shape=true`. That is false precision under the frozen field name
and contract.

**Minimal correction:** Return `null` unless a proven, non-evaluating
pinned-runtime API distinguishes populated shape presence. Alternatively,
obtain explicit owner approval that the frozen field means "declares a Shape
property" before implementation.

**Required regression test:** Distinguish no Shape property, declared-null
Shape, and populated Shape without invoking the Shape getter, tessellation, or
geometry evaluation.

### H4. Per-object metadata reads are not resource bounded and conflict with a non-goal

**Severity:** High, blocker.

**References:** ExecPlan `Explicit non-goals`, `ObjectSummary field mapping`,
and `Pagination/bounds decision`.

**Concrete failure:** Reading `PropertiesList` obtains unrestricted property
names despite the non-goal excluding them. Neither `PropertiesList`,
`ViewObject.PropertiesList`, nor `State` has an item-count bound, so 500
objects does not bound work or temporary data.

**Minimal correction:** Prefer proven fixed-name metadata APIs. If unavailable,
define hard metadata item/text limits and return `has_shape=null`,
`status=unknown`, or empty category claims when limits cannot be observed
safely. Explicitly document any narrow `PropertiesList` exception.

**Required regression test:** Use metadata sequences that fail when traversed
past a bound, oversized State lists, sensitive property names, and
raising/infinite-like iterables; confirm no names or values cross the bridge.

### H5. The stated lock order conflicts with existing shared identity paths

**Severity:** High, blocker.

**References:** ExecPlan `Threading and lock ordering`; current identity lookup
and commit paths in `identity_session.py`.

**Concrete failure:** The plan permits document-lifecycle to object-lifecycle
to identity locking, while existing document identity code holds the identity
lock and then calls lifecycle methods. Mixed `document.get_active`,
`document.list_objects`, callback failure, and Stop paths can create inversion
once object lifecycle code is added.

**Minimal correction:** Establish one universal order and refactor existing
006C paths accordingly. Prefer lifecycle validation before identity locking,
with callbacks never acquiring identity; if nesting is unavoidable, use
document lifecycle to object lifecycle to identity everywhere.

**Required regression test:** Deterministically interleave mixed document and
object resolution, callback fail-closed, and Stop using barriers; prove
completion without deadlock and unchanged 006C behavior.

### H6. Sequential map/set updates do not prove failure-atomic identity commit

**Severity:** High, blocker.

**References:** ExecPlan `Atomic identity-allocation algorithm`; current
sequential commit in `identity_session.py`.

**Concrete failure:** Updating issued-ID sets and multiple entry collections
sequentially can leave partial state if an injected failure occurs between
updates. Holding a lock provides isolation, not rollback.

**Minimal correction:** Build a complete next identity-state object off-lock,
validate under the required lock order, then replace the state reference once.
Private lifecycle records may be committed earlier only if they cannot expose
or revive IDs.

**Required regression test:** Inject failure at every pre-swap stage and assert
unchanged issued IDs, mappings, lifecycle references, and snapshot count; then
prove one successful swap commits all selected entries.

### H7. The collection invariants omit `len(objects) <= total_object_count`

**Severity:** High, blocker.

**References:** ExecPlan `Result schema`; strict-schema requirement in
`AGENTS.md`.

**Concrete failure:** The listed conditions constrain equality and less-than
cases but do not explicitly reject two returned objects with
`total_object_count=1`.

**Minimal correction:** Require
`0 <= len(objects) <= total_object_count`, with total zero if and only if the
successful list is empty, before applying truncation arithmetic.

**Required regression test:** Reject returned count greater than total, zero
total with objects, omitted-count mismatch, and every impossible
page/truncation combination.

### H8. The 500-object bound does not bound collection acquisition

**Severity:** High, blocker.

**References:** ExecPlan `Proposed architecture`, `Pagination/bounds decision`,
and `Snapshot consistency algorithm`; current 006C real-API evidence.

**Concrete failure:** Accessing `document.Objects` may materialize the full
collection, potentially up to the one-million-object scalar limit. The plan
bounds field inspection and return count but currently claims the adapter
reads only the prefix.

**Minimal correction:** State the narrower guarantee accurately. If full
collection materialization is unacceptable, require a proven indexed/count API
or add an operational document-size ceiling that fails before per-object
inspection.

**Required regression test:** Fake tests must distinguish getter acquisition
from prefix indexing; real smoke must report acquisition behavior and latency
for a high-count document.

## Medium findings

### M1. Start readiness conflicts with frozen 006C degradation behavior

**Severity:** Medium, required plan fix.

**References:** ExecPlan `Object lifecycle design` and `Start/Stop lifecycle`;
current startup in `commands.py`; 006C command regression tests.

**Concrete failure:** "Start only after every dependency is ready" implies an
object-observer failure may take down handshake and 006C, while frozen behavior
keeps the bridge running and fails identity-dependent inspection closed.

**Minimal correction:** Define method-specific readiness. Handshake and probe
should remain available; `document.get_active` must preserve its frozen
behavior; object listing alone should report `object_lifecycle_unavailable`
when its stronger lifecycle proof is absent.

**Required regression test:** Start without object lifecycle support and verify
handshake/probe behavior, unchanged `document.get_active`, failed-closed object
listing, and clean Stop.

### M2. Hard object-count overflow lacks a distinct message code

**Severity:** Medium, required plan fix.

**References:** ExecPlan `Snapshot consistency algorithm` and `Error mapping`.

**Concrete failure:** The only stated `INSPECTION_LIMIT_EXCEEDED` message is
`response_size_limit_exceeded`, which is inaccurate when total count exceeds
`MAX_DOCUMENT_OBJECT_COUNT`.

**Minimal correction:** Add a stable
`document_object_count_limit_exceeded` message code and reserve
`response_size_limit_exceeded` for the wire ceiling.

**Required regression test:** Assert distinct exact errors for count overflow
and first-object-does-not-fit.

### M3. Canonical Unicode serialization is not explicitly pinned

**Severity:** Medium, required plan fix.

**References:** ExecPlan `Response byte-size enforcement`; current envelope and
object serializers.

**Concrete failure:** Current `json.dumps` defaults to `ensure_ascii=True`;
non-ASCII text therefore sizes as escape sequences, including surrogate pairs
for non-BMP characters. "UTF-8 bytes" can otherwise be implemented as raw
UTF-8 and disagree at the boundary.

**Minimal correction:** Freeze separators, key order, `ensure_ascii`, newline
inclusion, and NaN policy in the shared encoder. Preserving
`ensure_ascii=True` avoids changing existing canonical dumps.

**Required regression test:** Assert exact bytes for BMP/non-BMP Unicode,
quotes, backslashes, 128-character request IDs, 65,536 bytes including
newline, and one byte over.

### M4. Real smoke lacks a high-count deadline fixture

**Severity:** Medium, required plan fix.

**References:** ExecPlan `Real FreeCAD smoke plan`; current bridge default
timeout.

**Concrete failure:** Two captures, up to 500 object summaries, lifecycle
checks, and repeated envelope sizing may exceed the current two-second request
timeout, yet the real fixtures contain no 500/501-object case.

**Minimal correction:** Add a lightweight 500/501-object fixture, record
collection acquisition and total latency, and require completion within the
configured deadline without GUI starvation.

**Required regression test:** Real-FreeCAD count/byte truncation and
responsiveness at 500/501 objects, plus an automated slow-capture timeout race
tied to C1.

## Low findings

### L1. "Never sends a prefix" overstates TCP guarantees

**Severity:** Low, optional wording correction.

**References:** ExecPlan `Response byte-size enforcement`; current writer in
`bridge_server.py`.

**Concrete failure:** `sendall()` may transmit a partial TCP prefix before
raising. The application can prevent sending known-oversize data but cannot
guarantee all-or-zero network delivery.

**Minimal correction:** State that no send is attempted for known-oversize
output and one complete buffer is passed to `sendall`; transport interruption
may still produce a partial stream.

**Required regression test:** Prove oversize responses make zero send calls and
that a simulated partial-send failure causes no second envelope or retry.

### L2. "Exactly two attempts" conflicts with the stated maximum

**Severity:** Low, optional clarity correction.

**References:** ExecPlan `Pagination/bounds decision` and `Snapshot consistency
algorithm`.

**Concrete failure:** An implementer could perform a redundant second attempt
after a stable first attempt.

**Minimal correction:** Say "at most two attempts; the second occurs only after
first-attempt instability."

**Required regression test:** Stable capture uses one attempt and two
collection reads; first-attempt instability uses exactly two attempts.

### L3. The omitted-ID assertion ignores previously mapped objects

**Severity:** Low, optional test-contract correction.

**References:** ExecPlan `Atomic identity-allocation algorithm` and planned
identity tests.

**Concrete failure:** An object omitted by the current byte prefix may already
have a committed ID from an earlier response. "Omitted objects receive no
committed IDs" is therefore not universally true.

**Minimal correction:** Limit the guarantee to IDs newly prepared solely for
never-before-mapped omitted objects. Existing valid mappings remain.

**Required regression test:** Map an object, enlarge earlier labels so it
becomes omitted, and verify its existing mapping remains while no new omitted
mapping is created.

## Schema decision

A new `ObjectSummaryCollection` is necessary and preferable to misusing
`DependencyGraphSummary` or widening `ResponseEnvelope`. The exact draft
should not be frozen until H7 and field-semantics issues are corrected.

`relationship_scope="not_inspected"` is sufficient for this method because it
is mandatory, fixed, collection-wide, and paired with an invariant requiring
all four nested arrays to be empty. The contract must say those arrays carry no
positive or negative relationship fact. Validators must reject missing or
wrong scope and every nonempty relationship array. Consumers that detach a
nested `ObjectSummary` from its envelope are outside the contract.

## Method-contract verdict

The method contract passes. `document.list_objects`, implicit active-document
targeting, exact present `{}` params, no cursor or input ID, top-level
`InspectionResultEnvelope`, and no public MCP tool are appropriately narrow.
The name also matches the earlier repository proposal in the umbrella Issue
006 plan.

## Object-identity verdict

The identity design fails review until C1, H1, H5, and H6 are resolved.

Recommended algorithm:

1. Use one bridge-generation marker and one combined document/object lifecycle
   tracker.
2. Capture provisional lifecycle handles without issuing IDs.
3. Reuse an object mapping only when generation, document epoch, object epoch,
   exact proxy, and current internal Name all match.
4. Generate fixed-length provisional IDs without mutating the issued set.
5. Build and size the exact envelope using those actual candidate values.
6. Discard candidates outside the chosen prefix.
7. Reserve dispatcher completion before the deadline.
8. Acquire lifecycle locks then identity lock, revalidate, and atomically swap
   one prepared identity state containing the document, chosen objects,
   snapshot, and issued IDs.
9. Deletion marks the object epoch dead and clears references; document close
   cascades; restart discards the entire namespace.

## Lifecycle verdict

The lifecycle approach is directionally correct but not yet implementable
safely. Repository evidence proves only document observer behavior in pinned
FreeCAD. Object callback availability, proxy identity, order, thread, undo
behavior, and weak-reference behavior remain genuine real-runtime gates. A
combined observer is preferable because it gives document-close and
object-delete transitions one generation and one explicit ordering model.

## Pagination and bounds verdict

No-cursor truncation is coherent for a deliberately lossy prefix operation.
Exact total, returned count, omitted count,
`pagination_supported=false`, `next_cursor=null`, and explicit irretrievability
prevent completeness claims. It is not pagination and must not be described as
such.

The 500 limit currently bounds summarized fields and returned objects, not
necessarily acquisition of `document.Objects`; H8 must be reflected in the
contract. `document_native` ordering is acceptable only for the captured
prefix and must not promise stability across mutation or restart.

## Atomic-capture verdict

The proposed algorithm needs revision per H2 and C1.

Each attempt should:

1. Read the active document and lifecycle proof.
2. Read Name, Label, and modified state.
3. Read `document.Objects` once; derive exact total and indexed prefix from it.
4. Probe object lifecycles and normalize allowlisted fields.
5. Repeat those reads once.
6. Require the same document/epochs, document scalars, total, pairwise prefix
   proxies, and normalized fields.
7. Prepare identities and exact bytes without mutation.
8. Reserve completion, recheck lifecycle/generation, and commit atomically.

Mutation outside the first 500 objects that preserves total need not invalidate
the result because the response claims only the prefix and count, not omitted
membership.

## Byte-size enforcement verdict

Provisional fixed-length IDs remove the apparent sizing circle: candidate IDs
are the exact values intended for commit, all use JSON-safe fixed-length
base64url grammar, and sizing occurs before they become issued.

The correct boundary is:

1. Stable capture.
2. Provisional IDs.
3. Exact envelope with actual request ID.
4. Canonical encoding including newline.
5. Largest-fitting prefix selection.
6. Dispatcher completion reservation.
7. Lifecycle/generation recheck and atomic commit.
8. Return and defensively re-encode with the identical encoder.

A collision must cause regeneration and re-encoding before commit. Socket
failure after accepted commit cannot honestly be treated as "no identity
commit."

## Error-contract verdict

Envelope separation and sanitation pass review. Domain errors remain in
`InspectionResultEnvelope`; authentication, request, dispatcher, and shutdown
failures remain in `ResponseEnvelope`. Frozen retryability is preserved, and
no raw exception details are needed.

M2 must distinguish document-count overflow from response-byte overflow.
Unexpected post-commit reclassification must also be eliminated through C1
rather than hidden behind `PAYLOAD_TOO_LARGE`.

## Test-plan verdict

The proposed matrix is broad but incomplete. Before implementation it must add:

1. Timeout/Stop versus completion-reservation races.
2. Failure-atomic identity-state injection.
3. Full object lifecycle state-machine sequences.
4. Exactly one `Objects` read per capture phase.
5. Impossible collection arithmetic.
6. Null-versus-populated Shape semantics.
7. Bounded metadata and State traversal.
8. Mixed `document.get_active`/`document.list_objects` identity continuity and
   concurrency.
9. Exact escaped-Unicode wire boundaries.
10. Missing object-observer readiness without 006C regression.
11. 500/501-object real-runtime latency and responsiveness.
12. Oversize zero-send and partial-transport failure.
13. Before/after evidence for every new getter, including App/View property
    metadata and State.

## Real-FreeCAD-only risks

- Object proxies may be nonweakrefable; only document proxies are proven
  nonweakrefable.
- Object create/delete/change callbacks, their exact proxies, ordering, and
  GUI-thread execution are unproven.
- Name immutability, Name-change callbacks, deletion/undo/recreation, and proxy
  reuse are unproven.
- `document.Objects` ordering, auto-origin inclusion, indexing behavior, and
  materialization cost are unproven.
- `ViewObject`, `Visibility`, `PropertiesList`, `State`, and `TypeId` shapes
  vary by object type and remain unproven.
- A non-evaluating source for actual shape presence is unproven.
- Read-only/non-mutating behavior of all new metadata getters remains
  unproven.
- Worst-case capture and serialization under the two-second bridge deadline
  remains unproven.

These must remain gates, not implementation assumptions.

## Scope verdict

The intended scope is appropriately narrow: one internal method, frozen nested
summaries, no relation traversal, no property values, no geometry, no public
MCP tool, and no mutation.

The shared response encoder, dispatcher completion reservation, identity
refactor, and lifecycle tracker are cross-cutting but necessary to satisfy the
claimed guarantees and belong in the proposed ADR. Reading unrestricted
property-name lists would exceed the stated scope unless H4 is resolved.

## Plan recommendation

FIX PLAN BEFORE IMPLEMENTATION
