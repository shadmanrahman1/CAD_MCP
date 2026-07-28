# 006D Object Summary Inspection Plan Focused Review 02

## Executive verdict

The amended 006D gate is not implementation-ready. Most review-01 resource,
schema, byte, readiness, and transport corrections are sound, but C1 remains
open and remediation introduces three High lifecycle/contract blockers.

No files were modified by the reviewer, no tests were run, and FreeCAD was not
launched.

## Critical findings

### C1. Completion reservation lacks the matching waiter-side atomic outcome

**Severity:** Critical, blocker.

**References:** ExecPlan `Atomic identity-allocation algorithm`; current
timeout paths in `gui_dispatcher.py`.

**Concrete failure:** `complete_prepared()` may reserve completion and commit,
while `Event.wait()` returns false and current `submit()` then reads state
without the completion lock, ignores failed abandonment, and unconditionally
raises timeout. Identity changes, but the caller receives timeout rather than
the promised single terminal success.

**Minimal correction:** Define one completion-lock operation such as
`expire_or_observe()`. On wait expiry it must atomically either move
`EXECUTING` to abandonment or observe a commit/completed result. Stop must use
the same outcome operation. There can be no unlocked state decision or
unconditional timeout after losing the lock race.

**Required regression test:** Force `Event.wait()` to report expiry while
prepared completion owns the lock; assert one success and one identity swap.
Force timeout and Stop to win separately; assert terminal abandonment and
unchanged identity state. Preserve existing 006C terminal histories.

## High findings

### H1. Lifecycle validity and LIVE promotion are not linearized with identity commit

**Severity:** High, blocker.

**References:** ExecPlan `Object lifecycle design`,
`Atomic identity-allocation algorithm`, and `Threading and lock ordering`.

**Concrete failure:** Accepted commit must promote selected epochs from
`PROVISIONAL` to `LIVE`, but the commit callback may take only the identity
lock, lifecycle locking cannot nest with completion, and nothing fallible may
happen after the identity swap. A wrong-thread callback can mark lifecycle
unavailable after the last recheck but before the identity swap. The same gap
would weaken refactored 006C lifecycle validation.

**Minimal correction:** Define one implementable linearization, either a shared
lifecycle/identity generation state or universal
completion to lifecycle to identity locking. Validate both revisions before
infallible lifecycle-state and identity-state swaps while locks remain held;
callbacks serialize on lifecycle. Refactor 006C through the same path without
wire changes.

**Required regression test:** Barrier a document/object lifecycle invalidation
between final capture and commit; it must either win with no IDs or lose to one
valid success. Cover wrong-thread fail-closed, Stop, mixed 006C/006D calls, and
deadlock completion.

### H2. Delete idempotence conflicts with reference clearing and same-proxy recreation

**Severity:** High, blocker.

**References:** ExecPlan `Object lifecycle design`.

**Concrete failure:** After first delete clears a nonweak proxy reference, the
tracker cannot distinguish duplicate delete, delete-before-create, or a late
old delete after same-proxy recreation. The plan nevertheless requires
different outcomes. A late old callback can kill the new epoch, while guessing
can preserve stale identity.

**Minimal correction:** Specify a pinned-runtime-supported event discriminator
and tombstone policy. If FreeCAD supplies no safe discriminator, fail closed
and stop promising same-proxy recreation or duplicate-delete idempotence for
that runtime. Never substitute Name, repr, or an external ID.

**Required regression test:** Exercise delete/delete, delete-before-create, and
delete/recreate-same-proxy/late-delete sequences for weak and nonweak proxies,
proving either correct epoch separation or explicit capability failure.

### H3. Fixed 006D honesty states are contradicted and not collection invariants

**Severity:** High, blocker.

**References:** ExecPlan `Result schema` exact example and
`ObjectSummary field mapping`.

**Concrete failure:** The exact example emits `has_shape=true`, `status="ok"`,
and `property_categories=["Data","View"]`. Frozen standalone `ObjectSummary`
permits those values, while the proposed collection does not reject them. A
malformed 006D adapter result can therefore pass collection validation and
make unsupported claims.

**Minimal correction:** Correct product claims and the exact example. Require
every nested 006D summary to use `has_shape=null`, `status=unknown`, and
`property_categories=[]`. Do not narrow frozen standalone `ObjectSummary`.

**Required regression test:** Confirm standalone `ObjectSummary` still accepts
frozen alternatives, but `ObjectSummaryCollection` rejects each nonfixed 006D
value and serializes the corrected exact example.

### H4. Definition of Done permits bypassing the pinned real-FreeCAD gate

**Severity:** High, blocker.

**References:** ExecPlan `Object lifecycle design`, `Real FreeCAD smoke plan`,
and `Definition of Done`.

**Concrete failure:** The final "real smoke passes or deterministic outcomes
pass" clause allows freeze without proving object callback proxy identity,
thread, nonweak behavior, deletion/recreation, acquisition behavior, and
deadline performance in FreeCAD 1.1.1.

**Minimal correction:** Require the pinned real-FreeCAD gate unconditionally.
Only explicitly listed mid-capture timing races may be `not_reproduced`; fake
barriers supplement but cannot replace runtime feasibility evidence.

**Required regression test:** Add a release/evidence gate that fails when any
required environment, callback, identity, high-count, non-mutation, sanitation,
parity, or cleanup result is missing, unsupported, or merely
`not_reproduced`.

## Medium findings

### M1. Lifecycle-record growth and provisional cleanup have no bound

**Severity:** Medium, required plan fix.

**References:** ExecPlan `Object lifecycle design` and
`Pagination/bounds decision`.

**Concrete failure:** Create callbacks and retained dead epochs can accumulate
across long-running churn, while byte-omitted provisional candidates have no
explicit successful-attempt cleanup rule. The 500-object request bound does
not bound tracker memory or nonweak references.

**Minimal correction:** Define current-record/tombstone capacities, pruning
rules, cleanup of unselected candidates, and fail-closed overflow.

**Required regression test:** Churn beyond the cap and byte-truncate a nonweak
500-object candidate set; assert bounded records and no retained unselected
strong references.

### M2. Prepared pre-swap failure has no exact result contract

**Severity:** Medium, required plan fix.

**References:** ExecPlan `Atomic identity-allocation algorithm`.

**Concrete failure:** Base-revision or generation validation may fail inside
`complete_prepared`, but "sanitized failure" does not select an envelope,
error/message code, or prebuilt canonical result. Constructing it under the
critical section conflicts with the no-schema/no-encoding rule.

**Minimal correction:** Put one prevalidated fallback outcome in
`PreparedDispatchResult` and specify its exact domain or bridge
classification.

**Required regression test:** Inject each commit validation failure and assert
the exact bounded error, no state swap, no success bytes, and no raw details.

### M3. High-count GUI responsiveness is not measurable

**Severity:** Medium, required plan fix.

**References:** ExecPlan `Real FreeCAD smoke plan`.

**Concrete failure:** "GUI responsiveness" has no probe, threshold, or
pass/fail rule, so the 500/501 runtime gate can record latency without detecting
GUI starvation.

**Minimal correction:** Pin the configured deadline and a Qt heartbeat/probe
method with an explicit maximum observed delay.

**Required regression test:** The real controller must fail when either listing
exceeds the deadline or heartbeat delay exceeds the threshold.

## Low findings

None.

## Review-01 remediation verification

| Finding | Verdict |
| --- | --- |
| C1 | Open: producer reservation exists; waiter-side timeout resolution is absent. |
| H1 | Open: states are named, but promotion/invalidation linearization and duplicate-event identity remain incomplete. |
| H2 | Resolved: each phase acquires `document.Objects` once and derives count/prefix from it. |
| H3 | Partial: mapping uses null, but exact example and collection validator contradict it. |
| H4 | Partial: metadata reads are removed, but fixed status/categories are not collection-enforced. |
| H5 | Partial: stated lock order cannot atomically validate lifecycle under the sole nested lock. |
| H6 | Resolved: immutable next identity state and one identity reference swap are specified. |
| H7 | Resolved: returned/total, zero-result, page, truncation, omitted-count, and relationship invariants are present. |
| H8 | Resolved: 500 bounds indexing/inspection, not collection materialization. |
| M1 | Resolved: readiness is method-specific and frozen 006C behavior remains. |
| M2 | Resolved: count and byte overflows have distinct message codes. |
| M3 | Resolved: canonical escaping, newline, and exact boundary fixtures are pinned. |
| M4 | Partial: 500/501 fixtures exist, but responsiveness and unconditional runtime release gate remain incomplete. |
| L1 | Resolved: known oversize gets zero send; partial TCP delivery is acknowledged. |
| L2 | Resolved: at most two attempts with no redundant second attempt. |
| L3 | Resolved: prior valid omitted mappings remain; no new omitted ID is issued. |

## Contract verdict

The method, exact params, active-document targeting, top-level domain envelope,
new collection type, count/truncation arithmetic, and
`relationship_scope="not_inspected"` are compatible with frozen contracts.
Approval fails because the fixed-field subset is not enforced and the exact
example is contradictory.

## Identity and lifecycle verdict

The copy-on-write identity state is sound, but commit is not yet atomic with
timeout observation or lifecycle validity. Delete/recreate behavior is not
implementable for every claimed callback sequence. Frozen 006C behavior is not
protected until the shared algorithm and mixed-method barriers are explicit.

## Atomic completion and byte-size verdict

The canonical encoder, fixed-length provisional IDs, maximal prefix sizing,
65,536-byte newline-inclusive limit, and socket-failure wording pass. Atomic
completion fails on the waiter path, and the pre-swap failure outcome must be
pinned.

## Test and real-runtime verdict

The planned unit, fake, bridge, lifecycle, packaging, and real fixture coverage
is otherwise broad. Existing evidence proves only document observer behavior
in FreeCAD 1.1.1, not object callbacks.

## Scope verdict

Scope remains appropriately internal and read-only: no public MCP tool,
property values, relationships, geometry, mutation, arbitrary Python, or new
dependency. Dispatcher, lifecycle, identity, encoder, packaging, and ADR
changes are cross-cutting but necessary.

## Required plan changes

1. Add the waiter-side atomic expire/observe algorithm and exact race tests.
2. Linearize lifecycle validation/promotion with identity commit under one
   universal order, including 006C.
3. Resolve duplicate-delete/same-proxy recreation semantics and bound
   lifecycle records.
4. Enforce fixed 006D nested field values and correct the exact example.
5. Pin the prepared commit-failure outcome.
6. Make pinned FreeCAD smoke mandatory and define measurable 500/501
   responsiveness.

## Plan recommendation

FIX PLAN BEFORE IMPLEMENTATION
