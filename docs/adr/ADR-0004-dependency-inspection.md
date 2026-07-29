# ADR-0004: Direct Dependency Inspection

## Status

Accepted and frozen for 006E. Automated validation, pinned FreeCAD 1.1.1
runtime validation, strict evidence validation, and final runtime review
passed on 2026-07-29. The frozen milestone tag is
`dependency-inspection-v0.6.0`.

## Context

006D established stable document/object identities, bounded active-document
object listing, exact response bytes, one immutable generation coordinator,
and prepared dispatcher completion. 006E needs one read-only view of direct
FreeCAD document dependencies without introducing a new identity namespace,
semantic relationship taxonomy, public MCP tool, or mutation path.

FreeCAD exposes several relationship and containment surfaces with different
meanings. Returning a graph without a narrow semantic definition would invite
consumers to treat containment, feature order, expressions, or geometry as
equivalent dependencies. Relationship capture must also remain bounded and
must not commit identities after timeout, Stop, lifecycle conflict, or response
truncation.

## Decision

006E adds one internal bridge method:

```text
document.get_dependency_graph
```

Its params member is required and must be exactly `{}`. It inspects only the
active document on the FreeCAD GUI thread and reuses the frozen
`DependencyGraphSummary` with schema version `dependency-graph/0.1`.

An edge has exactly this meaning:

```text
During one stable GUI-thread capture, target occurred in source.OutList using
FreeCAD's default, non-recursive document-DAG link view.
```

Source is the dependent, target is the dependency, direction is
`dependent_to_dependency`, and relation is `depends_on`.

## Trusted Capture

Production reads only `source.OutList`. The returned concrete value must be an
exact built-in `list` or `tuple`; subclasses, custom sequences, iterators,
generators, mappings, sets, and unknown binding containers fail closed before
custom hooks can run.

The adapter:

- selects at most the first 500 active-document objects in native order;
- acquires each selected source's `OutList` exactly twice per attempt;
- scans at most 500 references from one source and 4,096 in one phase;
- allows exactly two attempts;
- compares exact proxy/lifecycle fingerprints;
- rejects null, self, stale, ambiguous, and cross-document targets;
- never reads `InList`, recursive getters, properties, expressions, Shape,
  placement, geometry, or containment-specific APIs;
- never sleeps, polls, recomputes, or mutates.

## Ordering And Truncation

For a proposed final native node prefix `P`:

```text
K(P) = deduplicated valid direct relations from retained sources
R(P) = members of K(P) whose targets are also in P, converted to sorted edges
C(P) = first 2,000 members of R(P)
E(P) = largest exact-byte-fitting prefix of C(P)
```

Nodes are serialized by ascending object ID. Edges are serialized by source
object ID, target object ID, then relation. Native document order chooses the
prefix but does not determine wire order.

Omitted relations are:

```text
len(K(P)) - len(E(P))
```

This equals disjoint outside-target, edge-cap, and byte-limit omissions.
Relations from omitted source nodes are unknown and are not counted. Every
returned endpoint is a returned node. No cursor is added.

Node count is capped at 500, edge count at 2,000, and the canonical top-level
response line at 65,536 bytes including newline. Node count is maximized first,
then the edge prefix. A non-empty graph that cannot fit one node and zero edges
fails with the structured response-size limit error.

## Identity And Cleanup

Candidate nodes use the existing 006D prepared object batch. Objects omitted
from the final prefix cannot add newly prepared identities to committed state.
A same-document target outside the candidate prefix gets a bounded provisional
lifecycle proof but no object ID.

Candidate provisional references use:

```text
HANDLES -> DELEGATED -> BATCH
HANDLES -------------> CLEARED
             DELEGATED -> CLEARED
```

`DELEGATED` is a recoverable handoff state: the candidate lease retains cleanup
authority until selected prepared-batch construction succeeds. Only then does
`BATCH` become the sole owner. Preparation, prefix selection, byte selection,
or construction failure before `BATCH` clears the delegated references
directly.

Outside-target provisional references use:

```text
ATTEMPT -> GRAPH -> CLEARED
ATTEMPT ---------> CLEARED
```

One cleanup-only graph wrapper delegates the existing coordinator, base state,
and next state. It first claims `GRAPH -> CLEARED`; only the successful claimant
may invoke one inner discard or release operation. Target references are
cleared in `finally`. Repeated or mixed cleanup calls are no-ops.

These leases add no lock, coordinator, or commit branch. Timeout, Stop,
abandonment, conflict, preparation failure, and unstable retry commit no new
document, object, or snapshot IDs.

## Revision And Completion

Every valid current-generation object-change callback advances the shared
generation revision, conservatively conflicting with a graph prepared before
the callback. Only a `Name` callback invalidates the object identity entry;
Label and unrelated callbacks preserve identity.

006E reuses ADR-0003 prepared completion. The only nested lock order remains:

```text
dispatcher completion lock
    -> bridge-generation coordinator lock
```

No FreeCAD, Qt, random, schema, encoding, socket, logging, or proxy work occurs
inside the coordinator critical section. Old-generation callbacks and results
cannot affect a new Start generation.

## Envelope And Packaging

Graph success and graph-domain errors use top-level
`InspectionResultEnvelope`. Authentication, generic request, dispatcher,
timeout, Stop, and shutdown errors use unchanged `ResponseEnvelope`.
`ResponseEnvelope.error` is not widened.

The add-on remains self-contained in staged and FreeCAD loader modes. No public
MCP tool or editable repository dependency is introduced.

## Rejected Interpretations

006E does not inspect or claim:

- transitive closure;
- parent/child containment;
- group membership as a distinct relation;
- PartDesign feature order;
- Body/Origin ownership;
- App::Link cause;
- expression cause or value;
- geometry, topology, intersection, or design intent.

These categories, caller-selected roots/filters, pagination/cursors, object
lookup, public MCP exposure, and all mutation remain deferred.

## Consequences

- Consumers receive one bounded generic direct-link graph, not a semantic
  explanation of why links exist.
- A truncated graph cannot support absence claims for omitted nodes or edges.
- Exact runtime `OutList` type and behavior remain a pinned FreeCAD smoke risk.
- 006E cannot freeze until runtime evidence confirms direct/non-recursive
  behavior, callbacks, non-mutation, bounds, cleanup, and sanitation.
