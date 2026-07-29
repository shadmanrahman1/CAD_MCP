# 006E Dependency Inspection Planning Status

## Status

```text
006E PLAN READY FOR IMPLEMENTATION
```

006E PRODUCTION IMPLEMENTATION HAS NOT STARTED.

This status records planning readiness only. 006E is not implemented,
real-FreeCAD validated, complete, frozen, committed, or tagged.

## Frozen predecessor

- milestone: Object Summary Inspection v0.5.0;
- milestone document:
  `docs/milestones/object-summary-inspection-v0.5.0.md`;
- frozen tag: `object-summary-inspection-v0.5.0`;
- frozen HEAD: `1275d5fc915f12d69133d7886479d79817a391a3`;
- current branch: `feat/006e-dependency-inspection`;
- 006D runtime review:
  `docs/reviews/006d-object-summary-inspection-runtime-review-09.md`;
- 006D evidence: `tests/evidence/object-summary-inspection/`;
- 006D status: frozen and real FreeCAD validated.

## Selected capability

- internal method: `document.get_dependency_graph`;
- params: exactly `{}`;
- active document: implicit;
- remotely callable methods added by 006E: one;
- public MCP tool: none;
- mutation: none.

The method answers only the bounded question:

```text
What directly depends on what inside the active FreeCAD document?
```

## Schema status

006E reuses frozen `DependencyGraphSummary` unchanged:

- schema version: `dependency-graph/0.1`;
- direction: `dependent_to_dependency`;
- relation: `depends_on`;
- node ordering: `object_id_ascending`;
- edge ordering: source object ID, target object ID, relation;
- maximum returned nodes: 500;
- maximum returned edges: 2,000;
- exact response-line ceiling: 65,536 bytes including newline;
- cursor: unsupported.

No new result schema is proposed. Frozen `ObjectSummaryCollection` and its
relationship arrays remain unchanged.

## Exact relationship scope

One edge means only:

```text
During one stable GUI-thread capture, target occurred in source.OutList using
FreeCAD's default non-recursive document-DAG link view.
```

Source is the dependent object. Target is its dependency.

006E does not inspect or claim:

- parent/child containment;
- group membership as a semantic category;
- PartDesign feature order;
- Body/Origin ownership;
- App::Link cause;
- expression cause or value;
- transitive closure;
- geometry, Shape, placement, or intersection;
- design intent.

## Identity and consistency

- document and object identity reuse frozen 006D generation state;
- label changes preserve object ID;
- Name changes follow frozen Name-only identity invalidation;
- every valid object-change callback advances generation revision;
- every successful graph gets a fresh snapshot ID;
- delete/recreate, document close, and Stop -> Start cannot revive old IDs;
- no outside-prefix target receives an ID;
- no failed, retried, conflicted, timed-out, stopped, or abandoned result
  commits provisional IDs.

The capture uses:

- exactly two attempts;
- two strict `OutList` acquisitions per selected source per attempt;
- exact trusted built-in list/tuple handling initially;
- native document-prefix node selection;
- exact phase-one/phase-two proxy/lifecycle fingerprint comparison;
- final revalidation before identity selection/transfer;
- one prepared dispatcher state change and one coordinator commit path.

## Bounds and truncation

Private proposed adapter bounds:

- 500 relation references per source;
- 4,096 raw relation references per phase;
- 8,192 per two-phase attempt;
- 16,384 across two attempts.

For final native node prefix `P`:

- `K(P)` is every deduplicated valid direct relation from retained sources;
- `R(P)` is the ID-sorted subset whose targets are also in `P`;
- `C(P)` is the first 2,000 members of `R(P)`;
- `E(P)` is the largest exact-byte-fitting prefix of `C(P)`.

Target, edge-cap, and byte omissions are disjoint and sum to
`len(K(P)) - len(E(P))`. Relations from omitted source nodes do not enter the
known-edge universe. Only `truncated=false` is a complete active-document
direct-link claim.

## Prepared cleanup model

The approved plan has deterministic exact-once ownership:

- provisional candidate references begin in a `HANDLES` guard;
- successful batch handoff delegates candidate cleanup to the existing
  batch/inner-change path;
- provisional outside-target references use one
  `ATTEMPT -> GRAPH -> CLEARED` lease;
- wrapper cleanup claims `GRAPH -> CLEARED` before invoking exactly one inner
  discard or release;
- batch, inner-change, wrapper, and dispatcher phases are mutually exclusive;
- non-provisional references are never cleared by these guards;
- lock order remains completion lock then coordinator lock;
- no FreeCAD, schema, random, encoding, Qt, socket, logging, or proxy work
  occurs in the commit critical section.

## Review history

1. `docs/reviews/006e-dependency-inspection-plan-review-01.md`
   - recommendation: `FIX PLAN BEFORE IMPLEMENTATION`;
   - found callback/identity separation, edge-universe arithmetic,
     outside-prefix lifecycle proof, dispatcher validation, ADR, bounded
     extraction, evidence validator, sanitation, and writer issues.
2. `docs/reviews/006e-dependency-inspection-plan-focused-review-02.md`
   - recommendation: `FIX PLAN BEFORE IMPLEMENTATION`;
   - refined no-ID target edge-cap ordering, handle reuse/cleanup, and trusted
     concrete `OutList` type.
3. `docs/reviews/006e-dependency-inspection-plan-focused-review-03.md`
   - recommendation: `FIX PLAN BEFORE IMPLEMENTATION`;
   - found pre-wrapper provisional target cleanup gap.
4. `docs/reviews/006e-dependency-inspection-plan-focused-review-04.md`
   - recommendation: `FIX PLAN BEFORE IMPLEMENTATION`;
   - replaced transient two-owner handoff with one state-qualified lease.
5. `docs/reviews/006e-dependency-inspection-plan-focused-review-05.md`
   - recommendation: `FIX PLAN BEFORE IMPLEMENTATION`;
   - made candidate/target prepared handoff total across construction failures.
6. `docs/reviews/006e-dependency-inspection-plan-focused-review-06.md`
   - recommendation: `FIX PLAN BEFORE IMPLEMENTATION`;
   - added pre-batch candidate guard, whole-wrapper one-shot cleanup, and
     corrected final-revalidation test phase.
7. `docs/reviews/006e-dependency-inspection-plan-focused-review-07.md`
   - Critical findings: none;
   - High findings: none;
   - Medium findings: none;
   - Low findings: none;
   - final recommendation: `READY FOR IMPLEMENTATION`.

## Unresolved real-runtime questions

These are implementation/smoke gates, not plan blockers:

- Is FreeCAD 1.1.1 `OutList` exactly a built-in list/tuple?
- Does default `OutList` remain direct, non-recursive, stable, and indexable
  for Group, Body, Sketch/Pad, expression-backed links, and App::Link?
- What callback property names/order/thread are observed for dependency edits?
- Are weak references supported for every relevant proxy, and are strong
  fallback references released exactly once?
- Do outside-prefix target proxies preserve exact identity and
  `document.getObject(Name)` membership through capture?
- Can dense double capture stay inside dispatcher deadlines and heartbeat
  limits?
- Does real inspection preserve modified, recompute, transaction, selection,
  visibility, active-workbench, observer, listener, and process state?

If pinned FreeCAD returns a different `OutList` concrete type, the initial
implementation must fail closed. Supporting that type requires captured
bounded-indexing evidence and focused review.

## Work sources

Advisory sources consulted:

- K002 FreeCAD Capability/API Map;
- K003 draft Skill Cards and review register;
- K004 Skill Card Review Framework;
- S003 M0_OBSERVE policy;
- B002/B003 benchmark and evidence materials;
- latest project-control, dependency-map, and superseded-status sources.

K003 was not promoted. No Work schema, generated pack, archive, or office file
was imported.

## Planning artifacts

- ExecPlan:
  `docs/execplans/issue-006e-dependency-inspection.md`;
- initial review:
  `docs/reviews/006e-dependency-inspection-plan-review-01.md`;
- focused reviews:
  `docs/reviews/006e-dependency-inspection-plan-focused-review-02.md` through
  `docs/reviews/006e-dependency-inspection-plan-focused-review-07.md`;
- this status:
  `docs/project-control/006e-planning-status.md`.

## Final planning gate

```text
006E PLAN READY FOR IMPLEMENTATION
```

Independent final recommendation:

```text
READY FOR IMPLEMENTATION
```

Exact next action:

Implement the independently approved 006E ExecPlan without committing or
launching FreeCAD during the initial implementation stage.

## Explicit non-actions

- No production code was written.
- No test implementation was added.
- FreeCAD was not launched.
- The installed add-on was not modified.
- No commit was created.
- No tag was created.
- No public MCP tool was exposed.
- No CAD mutation was added.
- No 006E freeze was declared.
