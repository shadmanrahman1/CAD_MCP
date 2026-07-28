# 006D Object Summary Inspection Real FreeCAD Runbook

## Gate

This runbook was executed on 2026-07-28 against the supported FreeCAD 1.1.1
runtime. The final complete run and the focused high-count measurement rerun
passed; sanitized evidence is stored under
`tests/evidence/object-summary-inspection/`.

Required entry conditions:

- independent code review: `READY FOR REAL GUI SMOKE`;
- full automated verification passing;
- staged add-on built twice from the reviewed source;
- source/staged SHA-256 parity passing;
- FreeCAD 1.1.1 fully closed before installation;
- no stale or backup `OpenCADBridge` directory under a FreeCAD add-on scan
  directory.

Do not replace pending evidence with assumptions. Final smoke result must be
exactly `PASS` or `FAIL`.

## Supported Environment

- Windows 11 x86_64
- FreeCAD 1.1.1
- FreeCAD Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3 / Qt 6.8.3 where reported
- Bridge host `127.0.0.1`
- Bridge port `8765`
- Request deadline `2.0` seconds
- Qt heartbeat interval `50` ms
- Maximum accepted heartbeat gap `500` ms

Record embedded-runtime values in
`tests/evidence/object-summary-inspection/environment.json`.

## Installation

From a fresh project PowerShell:

```powershell
cd F:\Skill_WORK\CODE\MCP
. .\scripts\dev-env.ps1
.\scripts\build-freecad-addon.ps1
```

Staged source:

```text
F:\Skill_WORK\CODE\MCP\dist\freecad-addon\OpenCADBridge
```

Expected installed target:

```text
C:\Users\USER\AppData\Roaming\FreeCAD\v1-1\Mod\OpenCADBridge
```

With FreeCAD closed, remove the previous installed target and copy exactly the
staged `OpenCADBridge` directory. Do not retain a backup beneath any `Mod` or
add-on scan directory. Reject a nested
`Mod\OpenCADBridge\OpenCADBridge\...` layout.

Required files include:

```text
OpenCADBridge\generation_state.py
OpenCADBridge\object_listing_adapter.py
OpenCADBridge\response_encoding.py
OpenCADBridge\opencad_protocol\object_listing.py
```

## Secret-safe Launch

Use one PowerShell session and do not print or persist the generated bridge
credential.

```powershell
$env:OPENCAD_BRIDGE_TOKEN = [Convert]::ToHexString(
    [Security.Cryptography.RandomNumberGenerator]::GetBytes(32)
)
$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "8765"
$freecad = (Get-Command FreeCAD.exe).Source
Start-Process -FilePath $freecad
```

Activate the OpenCAD workbench and run **Start Bridge**. Confirm one listener
on `127.0.0.1:8765`. Report View must contain no add-on traceback.

## Internal RPC Helper

The method remains internal and has no public MCP tool. Define this helper only
in the credential-owning shell:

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
    } | ConvertTo-Json -Compress -Depth 12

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

Baseline calls:

```powershell
Invoke-OpenCADBridgeRequest -Method "bridge.handshake" -Params @{}
Invoke-OpenCADBridgeRequest -Method "dispatcher.probe" -Params @{}
Invoke-OpenCADBridgeRequest -Method "document.get_active" -Params @{}
Invoke-OpenCADBridgeRequest -Method "document.list_objects" -Params @{}
```

Never write the request payload or credential-bearing shell history to
evidence.

## Observer Probe

In the FreeCAD Python Console:

```python
import OpenCADBridge.commands as opencad_commands
binding = opencad_commands._get_lifecycle_binding()
tracker = opencad_commands._get_identity_session()._lifecycle_tracker
print({
    "binding_attached": bool(binding and binding.is_attached),
    "document_lifecycle_available": tracker.is_available,
    "object_lifecycle_available": tracker.is_object_available,
})
```

Expected after Start: all three values are true.

Under human observation, verify:

1. Object create callback is accepted on the GUI thread.
2. Label change does not rotate `object_id`.
3. Internal Name change rotates `object_id` or fails closed.
4. Object delete invalidates the old object ID.
5. Delete/recreate receives a new lifecycle epoch and object ID.
6. Document close invalidates all object mappings for that document.
7. Stop detaches the combined binding.
8. A callback after detach cannot alter a new bridge generation.

Missing callbacks, ambiguous ordering, stale ID reuse, wrong callback thread,
or an observer left attached after Stop is `FAIL`.

## Functional Fixtures

Run in this order and store only sanitized results:

1. No active document: `NO_ACTIVE_DOCUMENT`.
2. Empty document: zero-object non-truncated collection.
3. One simple object: one canonical `ObjectSummary`.
4. Heterogeneous objects: native document order and correct scalar fields.
5. Object Label rename: same object ID, fresh snapshot ID.
6. Delete/recreate: old ID never returns.
7. 100 sequential calls: stable object IDs, 100 unique snapshot IDs.
8. Bounded concurrent burst: correct request correlation, stable IDs, unique
   snapshots.
9. Active-document switch near capture: stable retry or sanitized failure,
   never mixed-document data.
10. Stop -> Start: fresh identity session, document IDs, object IDs, snapshot
    namespace, coordinator, observer, dispatcher, and server.
11. Response-size boundary: every returned line is at most 65,536 bytes
    including newline and the returned prefix is maximal.
12. 500/501-object fixtures: exact count/truncation and timing thresholds.

Every nested object must have:

```text
has_shape = null
status = unknown
parent_ids = []
child_ids = []
dependency_ids = []
dependent_ids = []
property_categories = []
```

The collection must have:

```text
ordering = document_native
relationship_scope = not_inspected
page.limit = 500
pagination_supported = false
next_cursor = null
```

## Heartbeat And Latency

Before the high-count request, start a 50 ms Qt timer in the FreeCAD Python
Console and record only monotonic tick deltas. Run the 500- and 501-object
requests with the normal 2.0 second bridge deadline.

Pass requirements:

- each request completes within 2.0 seconds;
- maximum observed Qt heartbeat gap is at most 500 ms;
- one stable attempt performs exactly two `document.Objects` acquisitions;
- no GUI hang, duplicate listener, or Report View traceback occurs.

Record the measurements in `high-count-latency.json`; do not infer values from
unit-test timing.

## Non-mutation Observation Map

Capture before and after through the same read-only methods.

| Observation | Read-only method | Pass rule |
| --- | --- | --- |
| Active document | `App.activeDocument()` local exact comparison | Same proxy |
| Open document set | `App.listDocuments()` safe names/count only | Unchanged |
| Document Name/Label | scalar reads | Unchanged |
| Object count | `len(doc.Objects)` | Unchanged |
| Native membership/order | fixture-owned safe scalar names | Unchanged |
| Object Name/Label/TypeId | scalar reads | Unchanged |
| Visibility | exact boolean `ViewObject.Visibility` reads | Unchanged |
| Modified state | reviewed document-bound MDI window read | Unchanged |
| GUI selection | safe selection count/names | Unchanged |
| Active workbench | read-only active workbench name | Unchanged |
| Shape/status/categories | inspect returned fixed honesty fields only | No getter use |
| Recompute state | no precise reviewed source | `not_observable`; never recompute |
| Undo/transaction state | proven read-only source or `not_observable` | Never mutate |

Fixture setup mutations must finish before the before-snapshot. Unsupported
observations are recorded as `not_observable`, never as pass.

## Evidence

Replace every `PENDING_REAL_FREECAD_EVIDENCE` marker under:

```text
tests/evidence/object-summary-inspection/
```

Only these races may be recorded as `not_reproduced` after deterministic fake
barrier tests have passed:

- active switch exactly between capture phases;
- object deletion exactly during capture;
- timeout exactly at prepared commit.

All other required fixtures must be observed. Run the freeze validator:

```powershell
uv run python scripts/validate_object_summary_evidence.py
```

Pending preparation can be checked separately:

```powershell
uv run python scripts/validate_object_summary_evidence.py --allow-pending
```

Record a context-aware scan for credentials, authorization text, local paths,
usernames, tracebacks, proxy reprs, memory addresses, 64-hex strings, and long
base64/base64url strings in `manual-test-report.md`. Opaque frozen IDs must be
excluded by exact grammar, not by deleting evidence.

### Validator-enforced evidence contract

Every JSON file must contain the exact assigned `fixture`,
`operation="document.list_objects"`, `protocol_version="0.1"`,
`freecad_version="1.1.1"`, and `status="pass"`. The approved active-switch
race may instead use `status="not_reproduced"` only with an attempted-run
count, `race_not_reproduced` reason, passing deterministic fake barrier, and
explicit no-mixed-data/no-late-success observations.

The freeze validator also requires these fixture-specific proofs:

| Evidence | Mandatory proof |
| --- | --- |
| environment | Runtime component versions, Windows/x86_64, staged hash parity, command registration, one listener, and no Report View traceback. |
| no active document | Exact typed error, retryability, null result, and schema validation. |
| empty/one/heterogeneous | Frozen ID grammar, exact counts, native ordering, schema validation, scalar mapping, and fixed nested honesty fields where applicable. |
| label rename/delete-recreate | Before/after IDs and snapshots with stable-label identity, fresh snapshot, stale-ID invalidation, and changed lifecycle epoch. |
| repeated/concurrent | Exact request/success/unique-snapshot counts, request correlation, stable IDs, and no deadlock. |
| active switch/restart | Bounded stable-or-sanitized behavior, no mixed/late result, and fresh generation-scoped identities/runtime components. |
| response boundary | Measured maximum bytes including newline, all-lines bound, maximal prefix, one-byte-over rejection, and single-write proof. |
| high-count latency | Separate 500/501 elapsed times, heartbeat samples and maximum gap, two acquisitions per stable attempt, responsiveness, and no traceback. |
| observer callbacks | Attachment/capability state, GUI-thread callback, rename/delete/close identity behavior, detach, ordering, and generation isolation. |
| non-mutation before/after | Matching comparison ID, complete observation map, zero forbidden getter calls, no observable differences, and explicit no-mutation result. |

`manual-test-report.md` must include the required headings plus exact result
lines for `Final result: PASS`, `Evidence scan result: PASS`,
`Listener cleanup: PASS`, `Observer detach: PASS`, and
`Report View traceback: NONE`. It must record the executed evidence-scan
command. A heading by itself is not evidence.

## Cleanup

1. Run **Stop Bridge**.
2. Confirm the listener on `127.0.0.1:8765` is gone.
3. Confirm the combined observer binding is detached.
4. Confirm repeated Stop is safe.
5. Close FreeCAD.
6. Close the credential-owning PowerShell.
7. Preserve only sanitized evidence.

## Pass Or Fail

`PASS` requires all mandatory fixtures, identity invariants, callback proofs,
latency/heartbeat thresholds, byte limits, non-mutation comparisons, listener
cleanup, evidence validation, and evidence scans to pass.

Any stale identity reuse, mutation, mixed snapshot, callback ambiguity,
unsupported required lifecycle behavior, oversize response, late success,
observer/listener leak, traceback, path, memory address, or credential leak is
`FAIL`.

Execution result: `PASS`
