# 006E Dependency Inspection Code Review 01

## Executive verdict

Two fresh read-only senior reviewers independently inspected the complete 006E
diff against predecessor `1275d5fc915f12d69133d7886479d79817a391a3`, the
approved ExecPlan, and all planning remediations. Neither reviewer edited files
or launched FreeCAD.

The core graph arithmetic, envelope split, scope boundary, staged parity, and
prepared coordinator reuse are sound. The review nevertheless found three
confirmed High defects and a material required-test gap. Runtime smoke must not
start until they are remediated and independently re-reviewed.

## Critical findings

None.

## High findings

### H1: Partial candidate probing can leak provisional references

- Severity: High
- File/line:
  `apps/freecad_addon/OpenCADBridge/dependency_graph_adapter.py:245`
- Invariant: every provisional candidate reference has one cleanup owner from
  first acquisition until checked batch handoff.
- Concrete failure: candidate handles were constructed through one tuple
  comprehension and registered with `CandidateReferenceLease` only after every
  probe returned. If probe N raised, earlier provisional handles never entered
  the lease. Both reviewers reproduced retained non-weak-referenceable
  references after a second-probe failure.
- Why tests missed it: cleanup tests exercised completed fake handle sets, not
  an exception during partial acquisition.
- Minimal fix: probe one candidate at a time and add each returned handle to
  the lease immediately before probing the next candidate.
- Required regression: fail the second probe with a first provisional strong
  reference already acquired; prove one clear, no retained reference, no ID,
  and no object entry.

### H2: Evidence validation can certify malformed or untruthful evidence

- Severity: High
- File/line:
  `scripts/validate_dependency_inspection_evidence.py:171`,
  `scripts/validate_dependency_inspection_evidence.py:274`,
  `scripts/validate_dependency_inspection_evidence.py:580`
- Invariant: freeze evidence must be strict-schema-valid and independently
  recomputable rather than trusted from PASS text.
- Concrete failure: graph responses were sampled manually, so unknown
  transport/result/node fields passed. The validator trusted one claimed
  known-edge count, and bounds sections accepted trivial node/edge values plus
  unrelated byte numbers. A reviewer constructed such evidence and validation
  returned no findings.
- Why tests missed it: negative tests changed known fields but did not plant
  unknown wire fields or internally trivial boundary claims.
- Minimal fix: validate exact envelope/result/node/edge key sets; independently
  recompute graph and line facts; require raw direct-relation fingerprints for
  the final retained-source universe; require meaningful high-node, high-edge,
  and adjacent response-prefix boundary evidence.
- Required regression: reject unknown fields at every wire level, false
  known-edge claims, trivial high-node/high-edge fixtures, and non-adjacent or
  unrelated byte-boundary claims.

### H3: Invalid graph params lose precedence while the bridge is saturated

- Severity: High
- File/line:
  `apps/freecad_addon/OpenCADBridge/bridge_server.py:228`,
  `apps/freecad_addon/OpenCADBridge/bridge_server.py:242`
- Invariant: valid generic envelope plus invalid
  `document.get_dependency_graph` params returns non-retryable
  `INVALID_DISPATCH_PARAMS` before operation/dispatcher side effects.
- Concrete failure: the saturated pre-handler classifier validates only the
  generic `RequestEnvelope`; an authenticated graph request containing an
  unknown param returns retryable `BRIDGE_BUSY`.
- Why tests missed it: normal socket invalid-param tests did not hold the
  server's concurrency semaphore.
- Minimal fix: use the same method-specific exact params classifier in
  preflight before selecting `BRIDGE_BUSY`, while preserving malformed,
  authentication, forbidden, and unknown-method precedence.
- Required regression: saturate one client slot and submit valid generic graph
  requests with invalid and valid params; invalid returns
  `INVALID_DISPATCH_PARAMS`, valid returns `BRIDGE_BUSY`, and neither emits Qt
  or touches identity.

## Medium findings

### M1: Active-document instability uses an unapproved terminal message code

- File/line:
  `apps/freecad_addon/OpenCADBridge/dependency_graph_adapter.py:270`,
  `apps/freecad_addon/OpenCADBridge/dependency_graph_adapter.py:785`
- Invariant: repeated active-document or object-prefix instability maps to
  `object_collection_unstable`; disappearance maps to `document_closed`.
- Concrete failure: two active-document switches can escape as
  `active_document_changed`.
- Why tests missed it: no two-attempt active-switch/getter-failure matrix.
- Minimal fix: normalize active-document switch/getter instability to
  `object_collection_unstable` while preserving `document_closed`.
- Required regression: first-attempt switch then stable success; two switches;
  disappearance; getter failure.

### M2: Exact production boundaries and combined omission arithmetic are not
covered

- File/line:
  `tests/test_dependency_graph_adapter_fake.py`
- Invariant: exact 500/501 source, 4,096/4,097 phase, 500/501 node,
  2,000/2,001 edge, and 65,536/65,537 byte boundaries are executable.
- Concrete failure: current tests shrink limits to one and use a synthetic
  1,500-byte cap. Mixed outside-target, edge-cap, and byte omissions are not
  checked in one retained-source universe.
- Why tests missed it: small tests proved branches but not frozen constants.
- Minimal fix: add exact boundary fixtures and assert
  `omitted_edge_count = len(K(P)) - len(E(P))`.
- Required regression: all named boundaries plus exact two-attempt acquisition
  totals.

### M3: Graph cleanup ownership is not exercised through dispatcher terminal
paths

- File/line:
  `apps/freecad_addon/OpenCADBridge/dependency_cleanup.py:117`,
  `tests/test_dependency_cleanup.py`
- Invariant: graph wrapper owns exact-once candidate/target cleanup after
  handoff for success, conflict, timeout, Stop, and abandonment.
- Concrete failure: dispatcher race tests use a generic prepared change rather
  than `GraphPreparedStateChange`.
- Why tests missed it: isolated lease unit tests do not cross dispatcher
  completion.
- Minimal fix: use graph wrappers with counting clearable candidate/target
  references in dispatcher terminal tests.
- Required regression: success, conflict, executing timeout, Stop,
  abandonment, repeated/mixed cleanup, rejected handoffs, final revalidation,
  and result-construction failures.

### M4: Lifecycle tests do not prove the complete revision/identity split

- File/line:
  `apps/freecad_addon/OpenCADBridge/document_lifecycle.py:439`,
  `tests/test_object_lifecycle.py:48`
- Invariant: every valid callback advances revision; only Name invalidates the
  affected identity; a callback conflicts with an already prepared graph.
- Concrete failure: only Label revision advancement is directly asserted.
- Why tests missed it: no committed identity fixture around unrelated and Name
  callbacks, and no handed-off graph callback barrier.
- Minimal fix: add identity preservation/rotation assertions and callback
  versus prepared completion.
- Required regression: Label/unrelated callback preserves ID and advances
  revision; Name invalidates only the target identity; callback conflict
  discards prepared graph.

### M5: Sanitation misses non-user-directory Windows paths

- File/line:
  `scripts/validate_dependency_inspection_evidence.py:786`
- Invariant: evidence contains no full local filesystem path.
- Concrete failure: an `F:\private\fixture.FCStd` value passed.
- Why tests missed it: only `C:\Users\...` was planted.
- Minimal fix: detect absolute Windows drive paths independent of drive and
  user-directory shape, including JSON-escaped separators.
- Required regression: plant absolute paths on C, F, and G drives and safe
  non-path colon text.

## Low findings

### L1: Recorded formatting result drifted after later edits

- File/line:
  `docs/execplans/issue-006e-implementation-and-smoke-readiness.md`
- Invariant: recorded gates describe the current tree.
- Concrete failure: later validator/scope edits made format check fail after
  the earlier PASS was recorded.
- Minimal fix: format all files and record only the final post-remediation
  gate.

## Confirmed implementation properties

- One internal exact-empty dependency method is present.
- No public MCP tool or mutation API was added.
- `DependencyGraphSummary` remains frozen and unchanged.
- Normal-path params validation occurs before GUI dispatch.
- Only exact built-in list/tuple `OutList` values are accepted.
- Capture is bounded to two attempts and two relation acquisitions per selected
  source per attempt.
- Nodes and edges are deterministically opaque-ID sorted.
- The production `K(P)`, `R(P)`, `C(P)`, and `E(P)` arithmetic is consistent
  with the approved model.
- Exact encoding includes newline and writer mismatch/oversize produces zero
  writes.
- Start/Stop reuses one coordinator/observer/identity generation.
- Staged output had 32 files and zero source parity mismatches.

## Dependency semantics verdict

The implementation reads only default direct `OutList` and does not introduce
recursive, containment, expression, geometry, or design-intent claims.

## Identity and lifecycle verdict

The implementation strategy is correct, but H1 and M4 prevent approval until
partial acquisition and the complete callback identity split are proven.

## Cleanup ownership verdict

Lease state machines are plausible and isolated unit tests pass. H1 proves one
pre-lease ownership hole, and M3 requires real wrapper/dispatcher terminal
coverage.

## Prepared completion verdict

The existing coordinator and dispatcher critical section remain sound. Graph
specific terminal cleanup still needs integration proof.

## Bounds/truncation verdict

Production arithmetic appears correct. Frozen-constant and combined-omission
tests remain mandatory.

## Byte-limit verdict

Encoder/writer behavior is correct by inspection and existing shared tests.
The dependency-specific exact production boundary still needs proof.

## Threading and Stop verdict

GUI-thread ownership and old-generation isolation remain intact. Graph wrapper
cleanup under timeout and Stop needs direct coverage.

## 006C/006D regression verdict

No behavioral regression was identified. Existing full tests passed before
review remediation.

## Packaging verdict

Staged import and parity behavior passed. No editable repository dependency was
identified.

## Real-FreeCAD-only risks

- exact FreeCAD 1.1.1 `OutList` concrete type;
- direct versus transitive runtime behavior;
- callback property names/order/thread;
- non-weak proxy behavior;
- high-node/high-edge latency;
- outside-prefix target membership;
- non-mutation and complete listener/observer/process cleanup.

## Scope verdict

Scope is narrow and compliant. No public MCP tool, caller-supplied graph query,
mutation, geometry, property evaluation, or persistent graph state was added.

## Recommendation

FIX BEFORE REAL GUI SMOKE
