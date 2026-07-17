# 006B Read-only Snapshot Schemas Focused Review 02

Review scope: current uncommitted 006B schema fixes on branch
`feat/006b-read-only-snapshot-schemas`.

No files were modified by the reviewer. FreeCAD was not launched. No commit was
made.

## Remaining Blockers

### 1. Absolute POSIX path detection is incomplete

Severity: High

File and line:

- `packages/protocol/opencad_protocol/inspection.py:45`
- `packages/protocol/opencad_protocol/inspection.py:547`

Concrete invalid payload:

```json
{
  "label": "Imported from /tmp/secret.FCStd"
}
```

Observed issue: this validates in `DocumentSummary` because path detection only
recognizes POSIX paths under `/home` or `/Users`.

Minimal fix: expand path detection to reject embedded absolute POSIX local
paths without rejecting relative labels such as `Motor/Bracket`.

Required test: labels, internal names, and category text reject `/tmp/...`,
`/etc/...`, `/var/...`, and embedded variants.

### 2. Generic inspection result mapping remains unsafe and noncanonical

Severity: Medium

File and line:

- `packages/protocol/opencad_protocol/inspection_errors.py:116`
- `packages/protocol/opencad_protocol/inspection_errors.py:179`

Concrete invalid payload pair:

```json
{"result": {"a": 1, "b": 2}}
```

```json
{"result": {"b": 2, "a": 1}}
```

Observed issue: equivalent success results serialize differently. A success
payload such as the following also validates as a generic result mapping:

```json
{
  "message": "Traceback...",
  "token": "abc",
  "path": "C:\\Users\\USER\\secret.FCStd"
}
```

Minimal fix: remove the generic result envelope from 006B, or constrain it to
typed/bounded result schemas and canonicalize nested mappings.

Required test: equivalent result payloads serialize identically, and untyped
sensitive/oversized result dictionaries are rejected.

## Resolved Findings

- H1: Mostly resolved. ExecPlan field names now match implementation for
  `internal_name`, `visibility`, `dependency_ids`, `dependent_ids`, and graph
  edge keys. Golden key-order tests exist.
- H2: Resolved. `ObjectSummary` requires and serializes `snapshot_id`; missing
  `snapshot_id` is tested.
- H3: Resolved. IDs now require prefix plus 22 base64url ASCII characters; raw
  `obj_Fusion`, `obj_Body`, `Face3`, `Edge7`, memory-address forms,
  UUID-brace forms, and non-string validation inputs are tested.
- H4: Partially resolved. Windows/UNC-like paths, control/bidi characters,
  repr/memory text, and error traceback cases are covered, but absolute POSIX
  paths outside `/home` and `/Users` still pass.
- H5: Resolved. ExecPlan and schema now agree on
  `clean|pending|failed|unknown`, with honest recompute combination tests.
- H6: Resolved. Retryability is centralized in `ERROR_RETRYABILITY`;
  `DOCUMENT_CLOSED` is non-retryable and override attempts fail.
- M1: Resolved. `object_count=501` validates, with
  `MAX_DOCUMENT_OBJECT_COUNT` guarding the scalar.
- M2: Resolved by documented deferral, not schema enforcement. ExecPlan states
  traversal/runtime must enforce the bridge payload ceiling before send.
- M3: Resolved. Dependency graph node `type_id` uses the same `clean_type_id`
  path as object summaries, with parity tests.
- M4: Partially resolved. The mutable-reference bug is fixed by freezing nested
  result values and has a regression test, but generic result mappings still
  create deterministic-serialization and arbitrary-detail risk.
- L1: Resolved. `IDENTITY_SCHEMA_VERSION` is gone.
- L2: Acceptable. Terminology remains mixed, but truncation consistency is
  tested and no behavior break was found.

## Scope Assessment

Scope stayed inside 006B protocol/docs/tests: no traversal, bridge routing,
dispatcher change, MCP tool, database, runtime identity map, FreeCAD API call,
or CAD mutation scope was added.

Reviewer verification: targeted 006B tests passed with `103 passed`.

## Freeze Recommendation

FIX REQUIRED
