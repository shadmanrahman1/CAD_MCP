# 006E Dependency Inspection Real FreeCAD Runbook

## Gate

This runbook is prepared but has not been executed. Do not install the staged
add-on or launch FreeCAD until the final independent code review recommends
exactly:

```text
READY FOR REAL GUI SMOKE
```

Required entry conditions:

- full automated verification passes;
- two clean staged builds have identical complete SHA-256 manifests;
- staged-only fresh-process imports pass without repository source paths;
- every staged file has source SHA-256 parity;
- pending evidence validation passes with `--allow-pending`;
- strict evidence validation still fails only because every runtime artifact is
  pending;
- FreeCAD is fully closed before add-on replacement.

This runbook does not authorize commit, tag, schema freeze, public MCP
exposure, or CAD mutation beyond deliberate fixture setup.

## Supported Runtime

- Windows 11 x86_64
- FreeCAD 1.1.1
- FreeCAD Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3 / Qt 6.8.3 where reported
- Bridge host `127.0.0.1`
- Bridge port `8765`
- Request deadline `2.0` seconds

Record measured runtime values in
`tests/evidence/dependency-inspection/environment.json`.

## Install Reviewed Stage

From a fresh project PowerShell, with FreeCAD closed:

```powershell
cd F:\Skill_WORK\CODE\MCP
. .\scripts\dev-env.ps1
.\scripts\build-freecad-addon.ps1
```

Copy exactly:

```text
Source:
F:\Skill_WORK\CODE\MCP\dist\freecad-addon\OpenCADBridge

Destination:
C:\Users\USER\AppData\Roaming\FreeCAD\v1-1\Mod\OpenCADBridge
```

Delete the previous destination first. Reject nested
`OpenCADBridge\OpenCADBridge` layout and any backup-like add-on under a FreeCAD
scan directory.

Required new staged files:

```text
OpenCADBridge\dependency_cleanup.py
OpenCADBridge\dependency_graph_adapter.py
OpenCADBridge\opencad_protocol\dependency_inspection.py
```

Recompute installed/staged SHA-256 parity before launch and record only counts
and sanitized mismatch summaries.

## Secret-Safe Launch

Generate the bridge credential in one PowerShell process. Do not print, persist,
or copy its value into evidence.

```powershell
$env:OPENCAD_BRIDGE_TOKEN = [Convert]::ToHexString(
    [Security.Cryptography.RandomNumberGenerator]::GetBytes(32)
)
$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "8765"
$freecad = (Get-Command FreeCAD.exe).Source
Start-Process -FilePath $freecad
```

Activate the OpenCAD workbench and run **Start Bridge**. Confirm:

- `OpenCAD_StartBridge` and `OpenCAD_StopBridge` are registered;
- exactly one listener exists on `127.0.0.1:8765`;
- Report View has no add-on runtime error;
- repeated Start does not create another listener.

## Internal RPC Helper

006E remains internal and adds no public MCP tool. Define the local helper only
inside the credential-owning shell:

```powershell
function Invoke-OpenCADBridgeRequest {
    param(
        [Parameter(Mandatory)][string]$Method,
        [Parameter(Mandatory)][hashtable]$Params
    )

    $payload = @{
        protocol_version = "0.1"
        request_id = [Guid]::NewGuid().ToString()
        session_token = $env:OPENCAD_BRIDGE_TOKEN
        method = $Method
        params = $Params
    } | ConvertTo-Json -Compress -Depth 16

    $client = [Net.Sockets.TcpClient]::new("127.0.0.1", 8765)
    try {
        $stream = $client.GetStream()
        $writer = [IO.StreamWriter]::new($stream, [Text.UTF8Encoding]::new($false))
        $reader = [IO.StreamReader]::new($stream, [Text.UTF8Encoding]::new($false))
        $writer.NewLine = "`n"
        $writer.WriteLine($payload)
        $writer.Flush()
        $line = $reader.ReadLine()
        [pscustomobject]@{
            byte_count = [Text.Encoding]::UTF8.GetByteCount($line + "`n")
            response = $line | ConvertFrom-Json
        }
    }
    finally {
        $client.Dispose()
    }
}
```

Never persist the request payload or shell history. Baseline calls:

```powershell
Invoke-OpenCADBridgeRequest -Method "bridge.handshake" -Params @{}
Invoke-OpenCADBridgeRequest -Method "dispatcher.probe" -Params @{}
Invoke-OpenCADBridgeRequest -Method "document.get_active" -Params @{}
Invoke-OpenCADBridgeRequest -Method "document.list_objects" -Params @{}
Invoke-OpenCADBridgeRequest -Method "document.get_dependency_graph" -Params @{}
```

## Invalid Params

Submit `null`, arrays, strings, numbers, booleans, and objects containing any
field through a test helper that can preserve those JSON types. Each must
return bridge `INVALID_DISPATCH_PARAMS`, non-retryable.

Before and after the invalid calls, confirm:

- dispatcher queue and pending counts are unchanged;
- no Qt operation signal was emitted for those requests;
- no new document, object, or snapshot identity was issued;
- no graph-domain result was returned.

## API Capability Probe

Record runtime availability without changing production behavior:

- concrete type returned by default `OutList`;
- presence of `InList`, direct getter methods, and recursive methods;
- direct versus transitive observations for the approved fixtures;
- callback property names after a dependency edit;
- generation revision before and after the callback;
- modified/recompute/transaction state before and after reads.

Production acceptance requires the observed `OutList` value to be an exact
built-in `list` or `tuple`. Any other concrete type is an owner-decision stop,
not permission to broaden the adapter.

## Functional Fixtures

Complete fixture setup before the before-state capture. Run in this order:

1. No active document: frozen `NO_ACTIVE_DOCUMENT`.
2. Empty document: zero nodes and edges, non-truncated.
3. Isolated objects: nodes only and no inferred edges.
4. Box plus isolated object: no invented relation.
5. Body, Sketch, and Pad chain: record exact default direct links.
6. Group/container fixture: record only generic default direct links.
7. Same-document App::Link where safe: record only generic default direct
   links.
8. Label change: same object ID, fresh snapshot, revised label.
9. Name change and delete/recreate: old identity invalidated.
10. 100 repeated graph calls: stable document/object IDs and 100 unique
    snapshots.
11. Bounded 12-request concurrent burst: exact request correlation, stable
    identities, unique snapshots, no deadlock.
12. Near-500-node fixture.
13. Near-2,000-edge fixture where practical.
14. Long sanitized labels near the exact response boundary.
15. Stop -> Start: fresh coordinator, observer, dispatcher, server, identity
    session, document IDs, object IDs, and snapshots.

For every successful graph verify:

- schema version `dependency-graph/0.1`;
- direction `dependent_to_dependency`;
- relation `depends_on`;
- source is dependent and target is dependency;
- nodes are ascending by opaque object ID;
- edges are ascending by source, target, relation;
- no duplicates, self-edge, or dangling endpoint;
- node IDs match `document.list_objects`;
- `page.returned_count` equals node count;
- omission arithmetic matches the final retained-source known-edge universe;
- exact encoded line including newline is at most 65,536 bytes.

Each graph evidence `capture` must contain independently checkable native-order
facts rather than a claimed edge total:

```json
{
  "total_object_count": 3,
  "returned_native_object_ids": [
    "obj_<opaque-id-for-native-index-0>",
    "obj_<opaque-id-for-native-index-1>"
  ],
  "known_direct_relations": [
    {
      "source_native_index": 1,
      "target_native_index": 0
    }
  ]
}
```

Indices are local fixture indices only. They must not contain FreeCAD proxy
reprs, memory addresses, paths, or object property values. The validator
reconstructs the expected inside-prefix edges and computes
`omitted_edge_count` from the deduplicated relation fingerprint.

Do not claim grouping, containment, feature order, Link cause, expression cause,
geometry, topology, or transitive semantics.

## Bounds And Latency

Measure empty, normal, high-node, and high-edge requests under the normal
2.0-second deadline while a 50 ms Qt heartbeat records monotonic deltas.

Required:

- high-node evidence with 501 native objects and exactly 500 returned nodes;
- high-edge evidence with 2,001 known direct relations and exactly 2,000
  returned edges, or the narrowly permitted measured `not_reproduced` record;
- maximum 500 raw relations from one source;
- maximum 4,096 raw relation references per phase;
- exact two `OutList` acquisitions per selected source in one stable attempt;
- maximum two attempts;
- accepted line at or below 65,536 bytes;
- next non-fitting line above 65,536 bytes;
- GUI remains responsive;
- no late success after timeout or Stop.

The byte-boundary artifact must store the actual adjacent canonical candidates:

```json
{
  "accepted_response": {},
  "next_candidate_response": {},
  "accepted_line_bytes_including_newline": 65520,
  "next_line_bytes_including_newline": 65640
}
```

The response objects must validate against the frozen inspection and dependency
graph schemas, share request/document/snapshot identity, and differ by exactly
one adjacent node or edge prefix. The validator recomputes both canonical byte
lengths; the numbers above are illustrative, while the recorded accepted value
must be at most 65,536 and the next value must be greater than 65,536.
Unrelated numeric claims are rejected. The separate automated writer regression
proves exact 65,536-byte single-write and 65,537-byte zero-write behavior.

The high-edge artifact is mandatory. If the safe real fixture cannot reproduce
it, record `status="not_reproduced"`, a stable reason code, and the exact
automated boundary tests. Never record an unmeasured PASS.

## Non-Mutation Map

Use the same read-only methods before and after one stable graph request.

| Observation | Read-only evidence | Pass rule |
| --- | --- | --- |
| Active document | exact local proxy comparison | unchanged |
| Name and Label | scalar reads | unchanged |
| Object count/order | `len(doc.Objects)` and fixture names | unchanged |
| Direct links | exact default direct-link fingerprint | unchanged |
| Modified state | reviewed document-level source | unchanged |
| GUI selection | safe read-only query | unchanged |
| Active workbench | read-only active workbench query | unchanged |
| Recompute state | safe source or `not_observable` | never recompute |
| Undo/transaction | safe source or `not_observable` | never mutate |

The before/after JSON files must use one comparison ID and identical complete
observation maps. Unsupported observations use `not_observable` with a reason,
not guessed success.

## Evidence Validation

Replace every pending marker under:

```text
tests/evidence/dependency-inspection/
```

Readiness validation:

```powershell
uv run python scripts/validate_dependency_inspection_evidence.py --allow-pending
```

Freeze validation after runtime evidence:

```powershell
uv run python scripts/validate_dependency_inspection_evidence.py
```

The validator uses frozen `InspectionResultEnvelope` and
`DependencyGraphSummary` validation, rejecting unknown fields at transport,
result, node, edge, page, and truncation levels. It recomputes runtime pins,
canonical line lengths, graph ordering, endpoint closure, relation-fingerprint
and page/truncation arithmetic, identity continuity, sample counts and latency
arithmetic, exact bounds, restart isolation, non-mutation, cleanup, and
context-aware sanitation.

Record this exact report line after running the validator's all-artifact scan:

```text
Evidence scan command: validator context-aware all-artifact scan
```

Do not weaken the validator or remove an artifact to obtain PASS.

## Cleanup

1. Run **Stop Bridge**.
2. Confirm listener count on `127.0.0.1:8765` is zero.
3. Confirm the combined observer is detached.
4. Confirm repeated Stop is safe.
5. Close all temporary fixture documents without saving.
6. Close FreeCAD and confirm process cleanup.
7. Close the credential-owning PowerShell.
8. Preserve only sanitized evidence.

Required report lines:

```text
Listener cleanup: PASS
Observer detach: PASS
Process cleanup: PASS
Runtime errors: NONE
Evidence scan result: PASS
Final result: PASS
```

## Stop Conditions

Stop and report `FAIL` for:

- non-list/tuple runtime `OutList`;
- recursive-only or mutating relationship access;
- wrong direction or semantic overclaim;
- stale, duplicate, self, external, or dangling relationship success;
- ID leakage from failed, retried, timed-out, stopped, or abandoned requests;
- invalid-param GUI or identity side effects;
- oversize or non-canonical response;
- mixed snapshot or old-generation delivery;
- CAD-state mutation;
- listener, observer, process, path, proxy, runtime-error, or credential
  leakage.

Execution status: `NOT RUN`
