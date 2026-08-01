# CADForge 006F Public Contract

Contract version: `cadforge-read-only/0.7`

Result ceiling: 65,536 UTF-8 JSON bytes

Transport: local MCP STDIO to authenticated loopback bridge

## Common result envelope

Every known tool returns `schema`, `request_id`, `generated_at`, exact `tool`, `ok`, `data` or
`error`, bounded `warnings`, `truncated`, and optional `next_cursor`. Success requires data and no
error; failure requires error and no data. Unknown fields are rejected. Request IDs are safe
correlation hashes and are propagated unchanged through the bridge call.

## Tools

| Tool | Input | Successful data | Limits and behavior |
| --- | --- | --- | --- |
| `cadforge_health` | `detail`: `basic` or `diagnostic` | Eight independent health layers and version metadata | No document content; no active document is a warning, not itself a required-layer failure |
| `cadforge_capabilities` | Empty object | Exact tool inventory, availability, read-only declarations, versions, active limits, and unsupported features | Reports mutation, Python, properties, import/export, remote control, hierarchy, and preconditions as unsupported |
| `cadforge_active_document` | `include_counts`: boolean | Opaque document/snapshot/session refs, safe name and label, count, dirty state, recompute observation | Never opens, saves, recomputes, or changes the document |
| `cadforge_list_objects` | `limit`: 1..100; optional cursor up to 256 chars | Stable opaque-ID order, safe names/labels/types/visibility, total and accessible counts | Default 50; signed cursor binds document, identity session, collection fingerprint, and offset; frozen bridge prefix is at most 500 |
| `cadforge_dependencies` | `depth`: exactly 1; `max_nodes`: 1..100; `max_edges`: 0..100 | Direct nodes and dependent-to-dependency `depends_on` edges with exact omission counts | No traversal recursion or semantic hierarchy; worst-case allowlisted fields fit the result ceiling |

## Error catalogue

`NO_ACTIVE_DOCUMENT`, `OBJECT_NOT_FOUND`, `STALE_DOCUMENT_ID`, `STALE_OBJECT_ID`,
`INVALID_CURSOR`, `STALE_CURSOR`, `INVALID_REQUEST`, `INVALID_BOUND`, `LIMIT_EXCEEDED`,
`OPERATION_UNAVAILABLE`, `READ_ONLY_POLICY_VIOLATION`, `BRIDGE_UNAVAILABLE`,
`BRIDGE_AUTHENTICATION_FAILED`, `PROTOCOL_MISMATCH`, `UNSUPPORTED_RUNTIME_VERSION`,
`REQUEST_TIMEOUT`, `RESPONSE_TOO_LARGE`, `MALFORMED_BRIDGE_RESPONSE`,
`CORRELATION_MISMATCH`, and `INTERNAL_INVARIANT_FAILURE` are reserved in 0.7.

Errors contain only a stable code, bounded message and recovery text, retryability, request ID,
and at most eight bounded key/value details. Tracebacks, raw exceptions, tokens, paths, Python
representations, and nested bridge data are excluded.

## Canonical requests and responses

The five strict MCP argument objects are:

```json
{"detail":"diagnostic"}
{}
{"include_counts":true}
{"limit":50}
{"depth":1,"max_nodes":100,"max_edges":100}
```

They correspond, in order, to `cadforge_health`, `cadforge_capabilities`,
`cadforge_active_document`, `cadforge_list_objects`, and `cadforge_dependencies`. A continued
listing uses `{"limit":50,"cursor":"<opaque-signed-cursor>"}`. No other input field is accepted.

Every response uses the common result envelope. This complete synthetic error example is valid
against the frozen schema:

```json
{
  "schema": "cadforge.tool-result/0.7",
  "request_id": "req_0123456789abcdef01234567",
  "generated_at": "2026-08-01T00:00:00Z",
  "ok": false,
  "error": {
    "schema": "cadforge.error/0.7",
    "code": "NO_ACTIVE_DOCUMENT",
    "message": "FreeCAD is connected, but no document is active.",
    "recovery": "Open or activate a document in FreeCAD, then retry.",
    "retryable": true,
    "request_id": "req_0123456789abcdef01234567",
    "details": []
  },
  "warnings": [],
  "truncated": false,
  "next_cursor": null,
  "tool": "cadforge_active_document",
  "data": null
}
```

Full successful responses captured through the real MCP transport are stored in
`tests/evidence/public-readonly-mcp/no-active-document.json` and
`tests/evidence/public-readonly-mcp/active-document.json`. Discovery-schema snapshots and strict
envelope validation are regression-tested in `test_mcp_public_surface.py` and
`test_public_contract.py`, preventing examples from substituting for executable contracts.

## Identifier and cursor boundary

Document and object refs are opaque lifecycle-bound identifiers from the frozen inspection
protocol. 006F does not accept user-supplied document or object refs, so it cannot cross-target a
different document. Full mutation precondition/fingerprint semantics remain 006I work.

Cursors are URL-safe base64 payloads authenticated by truncated HMAC-SHA256 using the ephemeral
bridge session token. They contain only opaque refs, a collection fingerprint, and an offset.
Malformed, forged, cross-document, cross-session, and changed-collection cursors fail closed.

## Security contract

The public registration and typed bridge client each have an explicit allowlist. No generic RPC,
arbitrary Python, attribute traversal, arbitrary property getter, transaction, recompute, import,
export, filesystem, network, or mutation method exists. Logs go to stderr and include only tool,
correlation ID, and success state. Telemetry is not configured.
