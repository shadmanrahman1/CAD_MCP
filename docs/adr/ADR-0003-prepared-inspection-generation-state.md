# ADR-0003: Prepared Inspection Generation State

## Status

Accepted and frozen for 006D. Real FreeCAD 1.1.1 lifecycle, prepared
completion, exact encoding, timeout/Stop ordering, and object identity
validation passed on 2026-07-28.

Extended for 006E dependency inspection on 2026-07-29. The extension preserves
the same coordinator, prepared-completion path, and lock order. Real FreeCAD
1.1.1 validation passed for dependency capture, lifecycle callbacks,
Stop/Start generation isolation, prepared-result abandonment, and cleanup.
The extension is frozen by tag `dependency-inspection-v0.6.0`.

## Context

006C assigned document and snapshot IDs inside the GUI operation before the
dispatcher knew whether timeout or Stop had already abandoned the result. 006D
adds object IDs, callback-driven object lifecycles, deterministic truncation,
and an exact response byte ceiling. Publishing those IDs before terminal
completion would allow failed or unseen requests to change externally
observable session state.

Document lifecycle and identity also used separate mutable locks. Extending
that design with a second object map would create lock-order and revision
ambiguity between document close, object delete, timeout, and successful
completion.

## Decision

One `BridgeGenerationStateCoordinator` owns one immutable generation-state
reference containing both document/object lifecycle records and all identity
mappings. Every mutation builds a replacement state and changes the current
state with one reference assignment.

Inspection adapters return `PreparedDispatchResult` for successful identity
allocations. A prepared result contains:

- canonical success data and exact encoded response bytes;
- a prevalidated identity-conflict outcome and bytes;
- the exact base state and complete proposed next state;
- bounded private references that can be released or discarded.

The dispatcher completion lock serializes timeout, Stop, state commit, result
storage, and event signaling. The only nested lock order is:

```text
dispatcher completion lock
    -> bridge-generation coordinator lock
```

If timeout or Stop wins first, the prepared state is discarded. If completion
wins, it checks the exact active generation, base-state reference, and
revision. It either swaps the state once and stores success, or stores the
sanitized conflict outcome without a swap. No FreeCAD API, random source,
schema validation, encoding, Qt call, socket write, or logging occurs in the
coordinator critical section.

`document.get_active`, `document.list_objects`, and
`document.get_dependency_graph` use this completion protocol. Generic bridge
errors remain `ResponseEnvelope`; domain success and inspection errors remain
top-level `InspectionResultEnvelope`.

## Object Lifecycle

One combined FreeCAD observer binding handles document deletion and these
object callbacks:

```text
slotCreatedObject
slotDeletedObject
slotChangedObject
slotDeletedDocument
```

Object lifecycle capability is independent from document lifecycle capability.
Ambiguous, unmatched, duplicate, out-of-order, or wrong-thread object events
fail only `document.list_objects` closed. Handshake, dispatcher probe, and
frozen 006C active-document inspection remain available.

Weak references are preferred. Clearable strong references are allowed only
while the observer is attached and healthy. Object IDs are never derived from
Name, Label, path, index, repr, memory address, hash, timestamp, or UUID text.

## Dependency Revision And Cleanup

Every valid current-generation object-change callback advances the shared
generation revision. This conservatively invalidates a dependency graph
prepared before the callback, regardless of which property name FreeCAD
reports. Only a `Name` callback removes the object's identity entry. Label and
other callbacks therefore preserve a valid object ID while still preventing a
stale prepared graph from committing.

Dependency capture uses default direct `OutList` membership only. Candidate
objects use the existing prepared object batch. A same-document target outside
the returned candidate prefix receives a bounded provisional lifecycle handle
for exact membership and liveness checks, but no object ID.

Two one-shot cleanup leases cover references before and after prepared-result
handoff:

- candidate provisional references move from `HANDLES` to either `DELEGATED`
  or `CLEARED`;
- outside-target provisional references move from `ATTEMPT` to either `GRAPH`
  or `CLEARED`;
- the graph state-change wrapper claims `GRAPH -> CLEARED` exactly once before
  choosing one inner discard or release operation;
- repeated or mixed cleanup calls are no-ops after the first claim.

These leases add no lock or commit path. The dispatcher completion lock and
generation coordinator remain the only nested critical section, and no
FreeCAD proxy is dereferenced there.

## Response Encoding

GUI preparation and socket writing share this exact canonical encoder:

```python
json.dumps(
    envelope.model_dump(mode="json"),
    separators=(",", ":"),
    ensure_ascii=True,
    allow_nan=False,
).encode("utf-8") + b"\n"
```

The 65,536-byte ceiling includes the newline. A known oversize typed result
makes zero socket writes. A response is passed to one `sendall` call; transport
failure does not trigger a replacement envelope.

## Consequences

- A timed-out, stopped, discarded, or revision-conflicted request commits no
  newly prepared IDs.
- Existing valid mappings survive later truncation that omits their objects.
- Relationship-relevant callbacks conflict with an in-flight prepared graph
  without rotating identity unless the object's `Name` changed.
- Outside-prefix dependency targets cannot leak provisional strong references
  or enter committed identity state.
- Observer transitions and accepted identity mappings cannot diverge across
  separate state revisions.
- 006C gains the same atomic publication behavior without a wire-contract
  change.
- Copy-on-write state costs scale with the bounded inspected prefix and current
  identity maps; 006D remains capped at 500 inspected/returned objects.
- FreeCAD callback availability, ordering, thread identity, detach behavior,
  close invalidation, and delete/recreate identity separation are frozen from
  the pinned runtime evidence under
  `tests/evidence/object-summary-inspection/`.

## Validation

The pinned runtime proved:

- document/object observer capabilities and GUI-thread callbacks;
- label-stable identity, Name-notification rotation, delete/recreate epoch
  separation, document-close invalidation, detach, and generation isolation;
- 100 sequential and 12 concurrent inspections with stable object identities
  and fresh snapshots;
- 500/501 requests below the 2.0-second deadline with a maximum 500 ms Qt
  heartbeat gap;
- a 160-object maximal prefix at 65,139 bytes and a 65,543-byte next prefix;
- exact one-write acceptance at 65,536 bytes and zero-write rejection at
  65,537 bytes;
- no supported observable CAD-state mutation.

Runtime Review 09 recommended `READY TO FREEZE 006D`.

## Rejected Alternatives

- Committing IDs inside the adapter before dispatcher completion.
- Separate document, object, lifecycle, and identity locks.
- A deadline grace period after timeout.
- `id()`, Name, Label, repr, or path-based identity fallback.
- Returning partial objects after an unstable capture.
- Extending generic `ResponseEnvelope.error` with domain errors.
- Retrying a socket response after partial transport failure.
