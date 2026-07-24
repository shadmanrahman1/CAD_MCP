# 006C Active Document Inspection Real FreeCAD Runbook

## Gate

This runbook was executed against the reviewed staged add-on. Automated
readiness and the final real FreeCAD result are recorded separately below.

Required entry gate:

- focused review: `READY FOR REAL GUI SMOKE`
- automated checks: passing
- staged add-on rebuilt from the reviewed source
- FreeCAD fully closed before installation

Final real-smoke result must be exactly `PASS` or `FAIL`.

## Supported Environment

- Windows 11 x86_64
- FreeCAD 1.1.1
- FreeCAD Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3 / Qt 6.8.3 where reported by the supported installation
- Bridge host `127.0.0.1`
- Bridge port `8765`

Record actual values in `tests/evidence/active-document-inspection/environment.json`.
Do not silently substitute local host-Python values for FreeCAD's embedded
Python values.

## Build And Installation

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

With FreeCAD closed, verify the paths manually, move the old target to a dated
local backup, then copy the staged `OpenCADBridge` directory as the target.
The final layout must be:

```text
Mod\OpenCADBridge\Init.py
Mod\OpenCADBridge\InitGui.py
Mod\OpenCADBridge\commands.py
Mod\OpenCADBridge\document_lifecycle.py
Mod\OpenCADBridge\identity_session.py
Mod\OpenCADBridge\readonly_adapter.py
Mod\OpenCADBridge\opencad_protocol\document.py
```

Reject a nested `Mod\OpenCADBridge\OpenCADBridge\...` layout.

Rollback:

1. Close FreeCAD.
2. Remove only the newly copied `OpenCADBridge` target.
3. Restore the dated pre-006C backup to `Mod\OpenCADBridge`.
4. Start FreeCAD and verify the previous bridge milestone.

## Token-safe Launch

Use one PowerShell session. Do not print or persist the generated value.

```powershell
$env:OPENCAD_BRIDGE_TOKEN = [Convert]::ToHexString(
    [Security.Cryptography.RandomNumberGenerator]::GetBytes(32)
)
$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "8765"
$freecad = (Get-Command FreeCAD.exe).Source
Start-Process -FilePath $freecad
```

In FreeCAD, activate the OpenCAD workbench and run **Start Bridge**. Confirm one
listener on `127.0.0.1:8765`. Do not include the session secret in screenshots,
Report View, console output, commands, or evidence.

## Internal RPC Helper

The method remains internal and has no public MCP tool. In the same token-owning
PowerShell, define this local helper for the smoke session:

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
    } | ConvertTo-Json -Compress

    $client = [Net.Sockets.TcpClient]::new("127.0.0.1", 8765)
    try {
        $stream = $client.GetStream()
        $writer = [IO.StreamWriter]::new($stream, [Text.UTF8Encoding]::new($false))
        $reader = [IO.StreamReader]::new($stream, [Text.UTF8Encoding]::new($false))
        $writer.NewLine = "`n"
        $writer.WriteLine($payload)
        $writer.Flush()
        $response = $reader.ReadLine()
        return $response | ConvertFrom-Json
    }
    finally {
        $client.Dispose()
    }
}
```

Call:

```powershell
Invoke-OpenCADBridgeRequest -Method "document.get_active" -Params @{}
```

The helper prints only the response, which must not echo the session secret.

## Observer Verification

The add-on uses FreeCAD's documented application document-observer surface:
`addDocumentObserver`, `removeDocumentObserver`, and
`slotDeletedDocument`.

After Start, in the FreeCAD Python Console:

```python
import OpenCADBridge.commands as opencad_commands
binding = opencad_commands._get_lifecycle_binding()
print(bool(binding and binding.is_attached))
```

Expected: `True`.

Verify behavior:

1. Inspect a live document and record its opaque `document_id`.
2. Close that document through normal FreeCAD UI.
3. Reopen the same file, or create the closest practical same-name/same-wrapper
   lifecycle case.
4. Inspect again.
5. The old ID must never return. A new ID or
   `FREECAD_INSPECTION_FAILED/identity_lifecycle_unavailable` is acceptable.
6. Run **Stop Bridge** and confirm the stored binding reports detached.
7. Start again and confirm a fresh binding and identity session.

Any missing observer API, callback traceback, stale ID reuse, or attached
observer after Stop is `FAIL`.

## Weak-reference Verification

With a live document, use the FreeCAD Python Console:

```python
import weakref
doc = App.activeDocument()
ref = weakref.ref(doc)
print(ref() is doc)
```

Observed: FreeCAD 1.1.1 document proxies reject weak references. The remediated
implementation uses an observer-backed clearable strong reference only after
successful observer attachment. The real close callback used the exact tracked
proxy, ran on the GUI thread, and invalidated the lifecycle. Close/reopen
received a new document ID.

## Modified-state Verification

The original document-proxy probe was:

```python
doc = App.activeDocument()
getter = getattr(doc, "isModified", None)
print(callable(getter))
print(getter() if callable(getter) else "not_observable")
```

Observed: neither App nor Gui document proxies exposed a callable
`isModified()`. `App::Document.isTouched()` remained false after label and
object changes and was rejected as an unsaved-state source.

The accepted source is the active Qt MDI window's `isWindowModified()` after
proving that `FreeCADGui.activeDocument().Document` is the inspected App
document and its active graphics view belongs to that MDI window. The value was
false for the empty document and true after fixture mutation.

## Functional Fixtures

Run in order and record only sanitized output:

1. No active document: `NO_ACTIVE_DOCUMENT`.
2. Empty new document: success, `object_count=0`.
3. One primitive created manually before the request: success,
   `object_count=1`.
4. Label rename before the next request: same `document_id`, new `snapshot_id`.
5. Close before request: no stale success.
6. Close during or near capture: `DOCUMENT_CLOSED` or sanitized fail-closed
   result, no partial summary.
7. Active-document switch during or near capture: one bounded retry, stable
   document result or sanitized failure, never mixed state.
8. 100 sequential inspections: one document ID, 100 unique snapshot IDs.
9. Bounded concurrent burst: one document ID, unique snapshots, no
   cross-delivery.
10. Stop -> Start: new `identity_session_id` and new `document_id`.

For every success:

- `is_active=true`
- `recompute_status.status=unknown`
- failed/pending object ID lists empty
- `message_code=RECOMPUTE_STATUS_UNAVAILABLE`

## Non-mutation Observation Map

Capture before and after through the same read-only observation method.

| Observation | Read-only method | Pass rule |
| --- | --- | --- |
| Active document | `App.activeDocument()` plus a safe local comparison | Same live document for a stable fixture |
| Internal name | `doc.Name` | Unchanged |
| Label | `doc.Label` | Unchanged unless rename is the fixture setup |
| Object count | `len(doc.Objects)` | Unchanged |
| Modified state | document-bound `QMdiSubWindow.isWindowModified()` | Unchanged |
| GUI selection | `Gui.Selection.getSelection()` safe count/fingerprint | Unchanged |
| Active workbench | `Gui.activeWorkbench().name()` where available | Unchanged |
| Undo/transaction state | Safe public read if confirmed | Otherwise `not_observable` with reason |
| Recompute state | No precise 006C read | Record `not_observable`; returned state remains `unknown` |

Do not record object reprs, memory addresses, file paths, or raw selection
objects. An unsupported observation is `not_observable`, never an implicit
pass.

## Evidence Files

Populate the templates under:

```text
tests/evidence/active-document-inspection/
```

Required:

- `environment.json`
- `no-active-document.json`
- `empty-document.json`
- `simple-document.json`
- `renamed-label.json`
- `repeated-100-summary.json`
- `concurrent-burst-summary.json`
- `close-document-summary.json`
- `active-switch-summary.json`
- `restart-identity-summary.json`
- `lifecycle-observer-summary.json`
- `non-mutation-before.json`
- `non-mutation-after.json`
- `manual-test-report.md`

Replace `PENDING_REAL_FREECAD_EVIDENCE` only with observed data. Never store a
session secret, authorization material, local path, username, traceback, raw
proxy repr, or memory address.

## Evidence Scan

The exact context-aware PowerShell scan and its frozen-ID exclusion are
recorded in `tests/evidence/active-document-inspection/manual-test-report.md`.
Final result: 14 files scanned with zero unexpected matches.

## Cleanup

1. Run **Stop Bridge**.
2. Confirm `Test-NetConnection 127.0.0.1 -Port 8765` is false.
3. Confirm the lifecycle binding is detached.
4. Close FreeCAD.
5. Clear the process-local bridge environment variables by closing the launch
   PowerShell.
6. Preserve only sanitized evidence.

## Pass/fail Criteria

`PASS` requires all fixtures, identity invariants, observer detach, listener
cleanup, non-mutation comparisons, and evidence scans to pass with no Report
View traceback or secret leakage.

Any stale ID reuse, mutation, late result, duplicate listener, observer leak,
raw exception/path/secret, mixed-document summary, or unsupported required
runtime API without fail-closed behavior is `FAIL`.

Execution result: `PASS`

Observed summary:

- 18/18 real controller checks passed.
- 100/100 repeated requests succeeded with 100 unique snapshots.
- 8/8 concurrent requests succeeded with correct correlation.
- Close/reopen and Stop/Start identity invariants passed.
- All supported non-mutation observations were unchanged.
- Observer detach, listener closure, temporary-document cleanup, and process
  exit passed.
