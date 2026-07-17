# 006B Read-only Snapshot Schemas Independent Review 01

Branch: `feat/006b-read-only-snapshot-schemas`

Review scope: current uncommitted 006B protocol/schema implementation only. No
FreeCAD launch, no bridge RPC implementation review, no dispatcher review, no
MCP tools, and no implementation changes were made.

Inputs reviewed:

- `AGENTS.md`, `PLANS.md`, `SECURITY.md`
- `docs/adr/ADR-0002-freecad-bridge-architecture.md`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md`
- Existing protocol conventions under `packages/protocol/opencad_protocol`
- New 006B modules: `identity.py`, `inspection.py`,
  `dependency_graph.py`, `inspection_errors.py`, `limits.py`
- New 006B tests: `tests/test_inspection_identity.py`,
  `tests/test_inspection_schemas.py`,
  `tests/test_dependency_graph_schemas.py`

Read-only spot checks confirmed the highest-risk payload behavior. No files
outside this review artifact were edited.

## Critical Findings

None.

## High Findings

### H1. 006B schema wire shape has drifted from the ExecPlan

Severity: High

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:227-240`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:246-264`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:271-282`
- `packages/protocol/opencad_protocol/inspection.py:260-270`
- `packages/protocol/opencad_protocol/inspection.py:372-387`
- `packages/protocol/opencad_protocol/dependency_graph.py:128-138`

Concrete invalid or misleading payload:

```json
{
  "schema_version": "object-summary/0.1",
  "snapshot_id": "snap_00000001",
  "document_id": "doc_00000001",
  "object_id": "obj_00000001",
  "freecad_name": "Pad",
  "label": "Main pad",
  "type_id": "PartDesign::Pad",
  "is_visible": true,
  "parent_ids": [],
  "child_ids": [],
  "inbound_dependency_ids": [],
  "outbound_dependency_ids": [],
  "status": "ok",
  "has_shape": true,
  "property_categories": ["Data", "View"]
}
```

This follows the current ExecPlan shape, but the implementation rejects it.
The implementation instead accepts `internal_name`, `visibility`,
`dependency_ids`, and `dependent_ids`, and it omits `snapshot_id` on
`ObjectSummary`.

Protocol consequence: 006B would freeze a wire contract different from the
milestone plan. Future 006C/006D adapters or clients may implement against the
plan while the package exports a different shape.

Why existing tests missed it: fixtures in
`tests/test_inspection_schemas.py:50-81` mirror the implementation, not golden
payloads derived from the ExecPlan.

Minimal fix: decide one canonical wire contract before freeze. Either update
the implementation to the ExecPlan fields, or explicitly revise the ExecPlan
and tests so the implemented names are the accepted protocol.

Required regression test: add golden payload tests for document summary, object
summary, and dependency graph that validate the chosen protocol shape exactly
and reject the abandoned shape.

### H2. Object summaries are not bound to an immutable snapshot

Severity: High

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:248-255`
- `packages/protocol/opencad_protocol/inspection.py:372-387`
- `packages/protocol/opencad_protocol/inspection.py:459-477`
- `packages/protocol/opencad_protocol/inspection.py:507-523`

Concrete invalid or misleading payload:

```json
{
  "schema_version": "object-summary/0.1",
  "object_id": "obj_00000001",
  "document_id": "doc_00000001",
  "internal_name": "Pad",
  "label": "Main pad",
  "type_id": "PartDesign::Pad",
  "visibility": "visible",
  "has_shape": true,
  "status": "ok",
  "parent_ids": [],
  "child_ids": [],
  "dependency_ids": [],
  "dependent_ids": [],
  "property_categories": []
}
```

This validates today with no `snapshot_id`.

Protocol consequence: a client cannot tell which immutable observation an
object summary belongs to. That weakens stale snapshot behavior and makes
truncated or future paged object responses less honest.

Why existing tests missed it: `tests/test_inspection_schemas.py:65-81`
constructs the no-snapshot object payload and treats it as canonical.

Minimal fix: add required `snapshot_id: InspectionSnapshotId` to
`ObjectSummary`, include it in allowed fields and dumps, and document whether
schema-only code can or cannot prove snapshot/document ownership.

Required regression test: object summary without `snapshot_id` fails; object
summary with `snapshot_id` validates and dumps deterministically.

### H3. Identity validation accepts the raw FreeCAD name `Fusion`

Severity: High

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:295-305`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:328-329`
- `packages/protocol/opencad_protocol/identity.py:32-50`
- `packages/protocol/opencad_protocol/identity.py:162-172`
- `tests/test_inspection_identity.py:62-65`

Concrete invalid or misleading payload:

```text
obj_Fusion00
```

Read-only probe result: `ObjectSessionId("obj_Fusion00")` is accepted.

Protocol consequence: an internal FreeCAD object name can be accepted as an
external opaque object ID. That violates the explicit session-scoped opaque ID
contract and makes future stale-ID behavior harder to reason about.

Why existing tests missed it: identity tests cover `Pad`, `Face`, and `Edge`,
but not `Fusion`.

Minimal fix: include `Fusion` in the rejected common FreeCAD name pattern/set,
or replace the denylist with a generation-only token convention that cannot
collide with common FreeCAD names.

Required regression test: `obj_Fusion00`, `obj_Fusion`, and case variants are
rejected as non-opaque raw FreeCAD names.

### H4. Sanitization accepts embedded local paths, control characters, and traceback text

Severity: High

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:234-242`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:417-423`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:451-457`
- `packages/protocol/opencad_protocol/inspection.py:44-48`
- `packages/protocol/opencad_protocol/inspection.py:529-540`
- `packages/protocol/opencad_protocol/inspection_errors.py:176-185`
- `tests/test_inspection_schemas.py:96-110`
- `tests/test_inspection_schemas.py:278-295`

Concrete invalid or misleading payloads:

```json
{
  "label": "Imported from C:\\Users\\USER\\secret.FCStd"
}
```

```json
{
  "label": "Main\u0000pad"
}
```

```json
{
  "code": "FREECAD_INSPECTION_FAILED",
  "retryable": false,
  "message": "Traceback (most recent call last): RuntimeError: boom"
}
```

Read-only probe result: all three forms are accepted today.

Protocol consequence: future adapters can produce schema-valid responses that
leak local paths, control characters, or traceback-like exception text.

Why existing tests missed it: tests only check path-like strings when the path
starts at the beginning of the field, and error tests check a path-only message
rather than traceback markers.

Minimal fix: make path detection catch embedded absolute Windows, UNC, and POSIX
paths; reject ASCII control characters in bounded text; reject or pre-redact
traceback markers, newlines, raw exception forms, and object repr-like error
messages.

Required regression test: embedded Windows/UNC/POSIX paths, `\x00`, newline or
other control characters, and traceback-like messages fail validation or are
explicitly redacted before schema construction.

### H5. Recompute status enum contradicts the document summary contract

Severity: High

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:237-240`
- `packages/protocol/opencad_protocol/inspection.py:53-57`
- `tests/test_inspection_schemas.py:187-205`

Concrete invalid or misleading payload:

```json
{
  "status": "touched",
  "failed_object_ids": [],
  "pending_object_ids": [],
  "message_code": null
}
```

The ExecPlan requires `"touched"` and `"invalid"` as document recompute states,
but implementation rejects them and instead accepts `"pending"` and `"failed"`.

Protocol consequence: 006C cannot return the planned active-document recompute
contract without either changing the frozen schema or mapping FreeCAD states
into a different unplanned dialect.

Why existing tests missed it: tests parameterize over the implementation enum
values at `tests/test_inspection_schemas.py:187-205`.

Minimal fix: either align `RecomputeStatus` to
`clean|touched|invalid|unknown`, or revise the ExecPlan and adapters to use
`clean|pending|failed|unknown`.

Required regression test: the final chosen set accepts every documented value
and rejects the old or unplanned values.

### H6. Inspection error taxonomy and `DOCUMENT_CLOSED` retryability are not stable enough to freeze

Severity: High

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:378-396`
- `packages/protocol/opencad_protocol/inspection_errors.py:25-47`
- `tests/test_inspection_schemas.py:297-317`

Concrete invalid or misleading payload:

```json
{
  "schema_version": "inspection-error/0.1",
  "code": "DOCUMENT_CLOSED",
  "retryable": true,
  "message": "Document closed."
}
```

The implementation accepts this. However, retrying the same closed document ID
normally cannot succeed; discovering a new active document is a separate
operation. The ExecPlan uses `DOCUMENT_CLOSED_DURING_INSPECTION` for a
different race condition and also lists dispatcher/shutdown/malformed-response
codes that are not represented here.

Protocol consequence: clients may retry a stale document identity instead of
asking for a fresh document. Later adapter code may also invent noncanonical
error mappings because the planned taxonomy and implemented taxonomy differ.

Why existing tests missed it: `tests/test_inspection_schemas.py:297-317`
asserts the current retryability table, including `DOCUMENT_CLOSED: true`.

Minimal fix: split or rename the codes deliberately. If `DOCUMENT_CLOSED`
means "the target identity is closed", make it non-retryable. If a document
closes during snapshot collection, use the planned retryable
`DOCUMENT_CLOSED_DURING_INSPECTION` or document why it is excluded from 006B.
Align the enum table with the chosen taxonomy.

Required regression test: a parametrized test over the exact final error table,
including `DOCUMENT_CLOSED` or `DOCUMENT_CLOSED_DURING_INSPECTION`
retryability.

## Medium Findings

### M1. `object_count` is capped by response collection size

Severity: Medium

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:237-237`
- `packages/protocol/opencad_protocol/inspection.py:304-307`
- `tests/test_inspection_schemas.py:113-122`

Concrete invalid or misleading payload:

```json
{
  "object_count": 501
}
```

Read-only probe result: `DocumentSummary` rejects `object_count=501`.

Protocol consequence: a valid large FreeCAD document cannot even be summarized,
although the scalar count itself does not require returning 501 object
summaries. This conflates "total objects in the document" with "objects returned
in one response."

Why existing tests missed it: object count tests only cover `-1`, not the
maximum, maximum plus one, or a large document summary.

Minimal fix: introduce a separate maximum for reportable document counts, or
allow any non-negative strict integer and leave method-specific hard limits to
list/graph/traversal operations.

Required regression test: `object_count=501` either validates as a summary-only
count or fails through a deliberately documented large-document error path.

### M2. Maximum schema-valid payloads can exceed the bridge payload ceiling

Severity: Medium

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:288-290`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:402-410`
- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:455-455`
- `packages/protocol/opencad_protocol/security.py:3-3`
- `packages/protocol/opencad_protocol/limits.py:17-25`

Concrete invalid or misleading payload:

```text
500 dependency nodes, each with a 512-character label
```

This can validate under the current limits and serialize well above the
existing `MAX_PAYLOAD_BYTES = 65_536` bridge ceiling.

Protocol consequence: a schema-valid graph can still be impossible to send over
the bridge unless the future adapter performs additional byte-size truncation.

Why existing tests missed it: there is no response byte-size regression test,
although the ExecPlan lists response payload size enforcement in the unit test
strategy.

Minimal fix: document byte-size enforcement as a traversal/runtime invariant
for 006C+ and add a field or metadata shape only if the schema itself is meant
to guarantee it. If 006B claims max-valid payloads are bridge-safe, lower the
string/count limits or enforce serialized size here.

Required regression test: if enforced in schemas, a max-valid graph/list payload
must stay below `MAX_PAYLOAD_BYTES`; if deferred, add a documented pending test
or adapter-level test requirement before traversal lands.

### M3. Dependency graph node `type_id` validation is weaker than object summary `type_id`

Severity: Medium

Exact file and line range:

- `packages/protocol/opencad_protocol/dependency_graph.py:40-49`
- `packages/protocol/opencad_protocol/inspection.py:543-547`
- `tests/test_dependency_graph_schemas.py:228-237`

Concrete invalid or misleading payload:

```json
{
  "object_id": "obj_00000001",
  "document_id": "doc_00000001",
  "label": "Node",
  "type_id": "Part Design Pad"
}
```

Read-only probe result: `DependencyNode` accepts this, while `ObjectSummary`
would reject it.

Protocol consequence: graph nodes and object summaries can disagree on what a
sanitized FreeCAD `TypeId` looks like.

Why existing tests missed it: graph tests only assert repr rejection for labels,
not type ID parity with object summaries.

Minimal fix: share the same type-ID validator between `ObjectSummary` and
`DependencyNode`.

Required regression test: dependency graph nodes reject the same invalid
`type_id` values as object summaries.

### M4. `InspectionResultEnvelope` retains a mutable result dictionary by reference

Severity: Medium

Exact file and line range:

- `docs/execplans/issue-006-read-only-freecad-document-inspection.md:187-194`
- `packages/protocol/opencad_protocol/envelope.py:70-123`
- `packages/protocol/opencad_protocol/inspection_errors.py:99-165`
- `tests/test_inspection_schemas.py:320-353`

Concrete invalid or misleading payload:

```python
result = {"document_id": "doc_00000001"}
envelope = InspectionResultEnvelope.model_validate({
    "protocol_version": "0.1",
    "request_id": "r1",
    "ok": True,
    "result": result,
    "error": None,
})
result["document_id"] = "doc_00000002"
```

Read-only probe result: `envelope.result` changes after external mutation.

Protocol consequence: the dataclass is frozen, but nested result content is not
immutable or stable. That undercuts deterministic serialization if production
code reuses mutable dictionaries after validation. It also duplicates the
existing transport `ResponseEnvelope`, creating future nesting ambiguity.

Why existing tests missed it: tests validate success/error exclusivity but do
not mutate a nested result after validation.

Minimal fix: either remove this helper and rely on the existing
`ResponseEnvelope` plus typed result/error bodies, or defensively copy/freeze
the result mapping and document this is not the bridge transport envelope.

Required regression test: mutating the original result dict after validation
does not change the envelope dump, and the future bridge response shape is not
double-enveloped.

## Low Findings

### L1. `IDENTITY_SCHEMA_VERSION` is defined but unused

Severity: Low

Exact file and line range:

- `packages/protocol/opencad_protocol/limits.py:5-9`

Concrete invalid or misleading payload: no runtime payload; the unused constant
suggests identity models may have a schema version, but the ID value objects
serialize only to strings.

Protocol consequence: minor maintenance ambiguity.

Why existing tests missed it: tests do not assert unused constants.

Minimal fix: remove it, use it in a future identity-session metadata model, or
document that identity value objects intentionally have no schema version.

Required regression test: none beyond a lint/import check if removed.

### L2. Truncation terminology mixes object and node language

Severity: Low

Exact file and line range:

- `packages/protocol/opencad_protocol/inspection.py:195-223`
- `packages/protocol/opencad_protocol/dependency_graph.py:157-164`

Concrete invalid or misleading payload:

```json
{
  "truncated": true,
  "object_limit_reached": true,
  "edge_limit_reached": false,
  "omitted_node_count": 10,
  "omitted_edge_count": null
}
```

Protocol consequence: this is internally valid, but the flag says "object"
while the count says "node." It is understandable for graph nodes, but less
clear for object-list responses.

Why existing tests missed it: tests only check consistency, not naming
precision.

Minimal fix: either rename the flag to `node_limit_reached` for graph-specific
metadata, or document that graph nodes are object-summary nodes and keep the
current name for cross-schema reuse.

Required regression test: only needed if the field is renamed.

## Deferred-question Decisions

1. `DOCUMENT_CLOSED` retryability: resolve before freeze. Same document-ID
   retryability should be false unless the code is renamed/split to mean
   `DOCUMENT_CLOSED_DURING_INSPECTION`.

2. Future cursor shape: document and defer. Current `pagination_supported=false`
   and `next_cursor=null` behavior is honest; cursor token structure can wait
   until traversal/pagination exists.

3. `property_categories` allowlist: document and defer, with current shape
   acceptable only because the field is effectively optional and defaults to an
   empty tuple. Keep `Data`/`View` for now or defer the field entirely; do not
   allow arbitrary property enumeration.

4. Serialized byte-size enforcement: document and defer to traversal/runtime
   unless 006B is intended to guarantee every max-valid schema object is
   bridge-sendable. Before any real traversal ships, enforce or test the bridge
   payload ceiling.

## Scope-creep Assessment

No runtime scope creep found.

The 006B implementation adds protocol identity types, read-only summary schemas,
dependency graph schemas, pagination/truncation metadata, inspection errors,
centralized limits, tests, and documentation. I found no FreeCAD API traversal,
runtime identity map, bridge RPC method, MCP tool, dispatcher change, database,
graph memory, CAD mutation, file operation, arbitrary Python execution,
screenshot, or CAD-IR implementation in the 006B diff.

Protocol-surface creep risk exists around `InspectionResultEnvelope`, because
the existing bridge transport already has `ResponseEnvelope`.

## Minimal Tests Required Before Freeze

- Golden payload tests that align the final ExecPlan and implementation wire
  shape for document summary, object summary, and dependency graph.
- Object summary `snapshot_id` required/serialized tests.
- Identity rejection tests for `Fusion`, `Fusion00`, and case variants.
- Embedded path tests for labels/internal names/error messages, not just
  path-at-start cases.
- Control-character rejection tests for labels, internal names, category names,
  type IDs, and error messages.
- Traceback/raw-exception-message rejection or redaction tests.
- Final recompute status enum tests based on the chosen contract.
- Final inspection error taxonomy and retryability table tests.
- Boundary tests at max and max+1 for labels, type IDs, category strings, and
  collection limits.
- A large document count test proving `object_count` is not confused with
  response list size.
- Dependency graph `type_id` parity tests.
- Nested immutability tests for any envelope or schema that accepts dictionaries
  or collections.
- Response byte-size enforcement tests, or an explicit deferred adapter-level
  test requirement before traversal is implemented.

## Freeze Recommendation

FIX BEFORE FREEZE
