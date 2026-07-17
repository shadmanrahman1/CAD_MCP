# 006B Read-only Snapshot Schemas Focused Review 03

Review scope: second focused review of current uncommitted 006B schema fixes on
branch `feat/006b-read-only-snapshot-schemas`.

No files were modified by the reviewer. FreeCAD was not launched. No commit was
made.

## Remaining Blockers

### 1. Single-component absolute POSIX paths still pass safe-text validation

Severity: High

File and line:

- `packages/protocol/opencad_protocol/inspection.py:45`
- `packages/protocol/opencad_protocol/inspection.py:556`

Concrete invalid payload:

```json
{
  "label": "Imported from /tmp"
}
```

Also accepted: `"/etc"` as a label.

Observed issue: the POSIX path regex catches `/tmp/secret.FCStd`,
`/etc/passwd`, and `/var/log/...`, but misses single-component absolute POSIX
directory paths.

Minimal fix: reject absolute POSIX paths with a single root component too, while
keeping relative labels such as `Motor/Bracket`.

Required test: labels and internal names reject `/tmp`, `/etc`, `/var`, and
embedded variants such as `Imported from /tmp`.

### 2. Sensitive text still enters protocol text and error message-code fields

Severity: High

File and line:

- `packages/protocol/opencad_protocol/inspection.py:547`
- `packages/protocol/opencad_protocol/inspection_errors.py:209`

Concrete invalid payloads:

```json
{
  "label": "Traceback (most recent call last): RuntimeError: boom"
}
```

```json
{
  "label": "OPENCAD_BRIDGE_TOKEN=abc123"
}
```

```json
{
  "schema_version": "inspection-error/0.1",
  "code": "FREECAD_INSPECTION_FAILED",
  "retryable": false,
  "message_code": "opencad_bridge_token_abc123"
}
```

Observed issue: these still validate.

Minimal fix: centralize sensitive-text rejection for traceback/exception text,
credential markers, bearer/auth text, and environment-assignment patterns; apply
it to bounded protocol text and inspection error message codes.

Required test: document/object/graph labels, internal names, and error message
codes reject traceback text, `RuntimeError:`, `OPENCAD_BRIDGE_TOKEN=...`,
`Authorization: Bearer ...`, and lower-snake token/api-key variants.

## Resolved Findings

- H1: Resolved. ExecPlan and schema keys now align for `internal_name`,
  `visibility`, `dependency_ids`, `dependent_ids`, and graph edge keys; golden
  key-order tests cover document/object/graph dumps.
- H2: Resolved. `ObjectSummary` requires and dumps `snapshot_id`; missing
  `snapshot_id` is tested.
- H3: Resolved. IDs require prefix plus exactly 22 base64url-safe ASCII
  characters and reject the listed raw names, non-string inputs, and coercion
  cases.
- H4: Partially resolved. Control characters, embedded multi-component POSIX
  paths, Windows paths, repr/memory text, and error traceback cases are covered;
  remaining sensitive-text gaps are listed above.
- H5: Resolved. Recompute states are `clean|pending|failed|unknown`, and
  combination honesty is tested.
- H6: Resolved. Retryability is centralized in `ERROR_RETRYABILITY`;
  `DOCUMENT_CLOSED` is non-retryable and override attempts fail.
- M1: Resolved. `object_count` is capped by `MAX_DOCUMENT_OBJECT_COUNT`, not
  per-response object limits.
- M2: Resolved by documented deferral. ExecPlan says serialized byte-size
  enforcement belongs to traversal/runtime before send.
- M3: Resolved. Dependency graph node `type_id` uses shared `clean_type_id`;
  parity test exists.
- M4: Resolved for the focused issue. `InspectionResultEnvelope.result` accepts
  only known schema result mappings, freezes/canonicalizes them, rejects
  arbitrary dictionaries, and serializes equivalent mappings deterministically.
- L1: Resolved. `IDENTITY_SCHEMA_VERSION` is gone.
- L2: Acceptable. Truncation consistency is tested.
- Focused review 02 blocker 1: Mostly resolved, but not fully because
  `/tmp` and `/etc` single-component absolute paths still pass.
- Focused review 02 blocker 2: Resolved.

## Scope Assessment

Scope stayed inside 006B protocol/docs/tests/review artifacts. No traversal,
bridge routing, dispatcher, MCP tool, database, runtime identity map, CAD
mutation, or FreeCAD API scope was added.

## Freeze Recommendation

FIX REQUIRED
