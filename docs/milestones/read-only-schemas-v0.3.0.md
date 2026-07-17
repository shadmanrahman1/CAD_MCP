# Read-only Schemas v0.3.0

## Scope

006B freezes the protocol language for future read-only FreeCAD inspection. It
adds strict schema-only contracts for session identity, document summaries,
object summaries, dependency graphs, pagination/truncation metadata, inspection
errors, and centralized limits.

No FreeCAD traversal, bridge RPC method, dispatcher change, MCP tool, runtime
identity map, database, graph memory, CAD-IR, file operation, screenshot, or CAD
mutation was added.

## Schemas

- `DocumentSessionId`, `ObjectSessionId`, `InspectionSnapshotId`, and
  `IdentitySessionId`
- `DocumentSummary`
- `ObjectSummary`
- `RecomputeSummary`
- `PageMetadata`
- `TruncationMetadata`
- `DependencyNode`
- `DependencyEdge`
- `DependencyGraphSummary`
- `InspectionErrorCode`
- `InspectionErrorDetails`
- `InspectionResultEnvelope`

## Identity Invariants

Identifiers are session-scoped, opaque, and syntax-only in this milestone.
Every ID is one of these prefixes followed by exactly 22 base64url-safe ASCII
characters matching `[A-Za-z0-9_-]{22}`:

- `doc_`
- `obj_`
- `snap_`
- `ids_`

Raw FreeCAD names, topology names such as `Face3` or `Edge7`, UUID strings,
memory-address-like values, whitespace, Unicode confusables, and non-string
inputs are rejected.

## Wire Shapes

`DocumentSummary` serializes these exact keys:

```text
schema_version
document_id
snapshot_id
identity_session_id
internal_name
label
is_active
object_count
is_modified
recompute_status
```

`ObjectSummary` serializes these exact keys:

```text
schema_version
object_id
document_id
snapshot_id
internal_name
label
type_id
visibility
has_shape
status
parent_ids
child_ids
dependency_ids
dependent_ids
property_categories
```

`DependencyGraphSummary` serializes these exact keys:

```text
schema_version
document_id
snapshot_id
edge_direction
nodes
edges
page
truncation
ordering
```

Dependency edges are frozen as:

```text
source_object_id
target_object_id
relation = depends_on
```

Direction is dependent to dependency. Example: `Pad -> Sketch`.

## Recompute Semantics

- `clean`: no pending or failed object IDs.
- `pending`: pending object IDs may be present; failed object IDs must be empty.
- `failed`: failed object IDs may be present; pending object IDs may also be
  present. Zero failed object IDs means document-level or unattributed failure.
- `unknown`: no exact pending or failed object attribution is claimed.

## Inspection Errors

Retryability is centralized and cannot be overridden by callers.

| Error | Retryable |
| --- | --- |
| `NO_ACTIVE_DOCUMENT` | true |
| `DOCUMENT_NOT_FOUND` | false |
| `DOCUMENT_CLOSED` | false |
| `OBJECT_NOT_FOUND` | false |
| `STALE_DOCUMENT_ID` | false |
| `STALE_OBJECT_ID` | false |
| `STALE_SNAPSHOT_ID` | false |
| `INSPECTION_LIMIT_EXCEEDED` | false |
| `FREECAD_INSPECTION_FAILED` | false |

Inspection errors expose stable `message_code` values and reject traceback text,
paths, repr values, memory addresses, token/auth/api-key/secret/password text,
and environment-assignment-like strings.

## Limits

- ID token body: exactly 22 base64url-safe ASCII characters.
- Document object-count scalar: 1,000,000.
- Object summaries per response: 500.
- Dependency graph nodes: 500.
- Dependency graph edges: 2,000.
- Label length: 256 characters.
- Type/property/category string length: 128 characters.
- Property categories per object: 32.
- Recompute object IDs: 500.

## Pagination And Truncation

Cursor pagination is not implemented in 006B.

`PageMetadata` requires:

```text
pagination_supported = false
next_cursor = null
```

Safe partial results use `TruncationMetadata`. Hard limit failures use
`INSPECTION_LIMIT_EXCEEDED`.

## Reviews

- Initial independent review:
  `docs/reviews/006b-read-only-snapshot-schemas-review-01.md`
- Focused review with first blockers:
  `docs/reviews/006b-read-only-snapshot-schemas-focused-review-02.md`
- Focused review with second blockers:
  `docs/reviews/006b-read-only-snapshot-schemas-focused-review-03.md`
- Final focused review:
  `docs/reviews/006b-read-only-snapshot-schemas-focused-review-04.md`

Final recommendation: `READY TO FREEZE 006B`.

## Verification

Final freeze verification:

```text
git diff --check
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

Result:

```text
ruff check: passed
ruff format --check: passed
pyright: 0 errors, 0 warnings, 0 informations
pytest: 247 passed
git diff --check: passed with CRLF normalization warnings only
```

## Non-goals

- No FreeCAD document traversal.
- No bridge RPC method.
- No dispatcher operation.
- No MCP tool.
- No runtime identity registry.
- No database or graph memory.
- No CAD mutation.
- No file open/save/export.
- No arbitrary Python execution.
- No screenshots.
- No raw properties or arbitrary FreeCAD object exposure.

## Known Limitations

- 006B defines identity syntax and lifecycle semantics only; it does not resolve
  IDs against live FreeCAD objects.
- Schema-level code cannot prove snapshot/document ownership across separate
  response envelopes.
- Response byte-size enforcement is documented but deferred to traversal/runtime
  code before bridge send.
- Cursor shape is intentionally deferred until pagination exists.
- `property_categories` is bounded category metadata only and remains limited to
  `Data` and `View`.

## Deferred Work

- 006C will implement only `document.get_active` behind the GUI-thread
  dispatcher, returning `DocumentSummary` or `NO_ACTIVE_DOCUMENT`.
- Future traversal milestones must enforce the bridge payload byte ceiling
  before send.
- Future pagination work must define honest, stale-safe cursor tokens.
