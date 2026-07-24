# 006C Real FreeCAD Manual Test Report

Status: `PASS`

## Environment

- Windows 11 x86_64
- FreeCAD 1.1.1
- Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3
- Qt 6.8.3
- Bridge 0.1.0
- Protocol 0.1
- Loader mode: FreeCAD add-on-root entry-file mode
- Installed/staged parity: 25 files, zero SHA-256 mismatches

## Loader And Lifecycle

- Workbench and both Start/Stop commands loaded.
- Bridge server, Qt dispatcher, identity session, and document observer started.
- `dispatcher.probe` reported `executed_on_gui_thread=true`.
- Real document proxies rejected `weakref.ref`; the reviewed observer-backed
  strong-reference mode was used.
- The active proxy, live-document-set proxy, and close-callback proxy were the
  exact same object.
- The close callback ran on the GUI thread and marked the lifecycle closed.
- Close/reopen produced a different document ID.
- Final Stop detached the observer and released the listener.

## Modified-State Source

The App and Gui document proxies did not expose a callable `isModified()`.
`App::Document.isTouched()` remained false after label and object changes, so
it was rejected as an unsaved-state source.

The accepted read-only source was `QMdiSubWindow.isWindowModified()`, after
proving:

1. `FreeCADGui.activeDocument().Document` was the exact inspected App document.
2. Its `activeView().graphicsView()` belonged to the active MDI window.

The observed value changed from false for the empty document to true after
fixture mutation.

## Observation API Map

| Observation | Read-only API | Before | After | Diff |
| --- | --- | --- | --- | --- |
| Active document | `App.activeDocument() is document` | true | true | none |
| Internal name | `document.Name` | `OpenCAD006CSmoke` | same | none |
| Label | `document.Label` | `OpenCAD 006C Renamed` | same | none |
| Object count | `len(document.Objects)` | 1 | 1 | none |
| Modified state | document-bound `QMdiSubWindow.isWindowModified()` | true | true | none |
| GUI selection | `Gui.Selection.getSelection()` length | 0 | 0 | none |
| Active workbench | `Gui.activeWorkbench().name()` | `OpenCADBridgeWorkbench` | same | none |
| Undo/transaction state | no reviewed read-only API | `not_observable` | `not_observable` | n/a |
| Recompute state | no precise reviewed read-only API | `not_observable` | `not_observable` | n/a |

All supported APIs above are getters, scalar reads, identity comparisons, or
Qt ownership queries. No save, open, recompute, selection change, transaction,
or document write was used by the inspection operation.

## Fixture Results

- No active document: expected structured `NO_ACTIVE_DOCUMENT`, retryable.
- Empty document: success, zero objects, unmodified.
- One simple object: success, one object, same document ID, fresh snapshot ID.
- Label rename: updated label, stable document ID, fresh snapshot ID.
- Repeated reliability: 100/100 successes, 100 correlations, one document ID,
  one identity session ID, 100 unique snapshot IDs.
- Concurrent burst: 8/8 successes, 8 correlations, one document ID, 8 unique
  snapshot IDs, no controller or structured error outcomes.
- Close before request: expected `NO_ACTIVE_DOCUMENT`.
- Close during capture: `not_reproduced`; the capture is one serialized
  GUI-thread operation.
- Active switch: stable A and B captures both passed; deterministic mid-capture
  timing was `not_reproduced` for the same serialization reason.
- Lifecycle close/reopen: callback passed, old ID was not revived.
- Stop/Start: server, dispatcher generation, observer binding, identity session
  ID, document ID, and snapshot ID all changed as required.

## Non-mutation Comparison

All supported before/after values matched exactly. Fixture setup was completed
before this comparison. Unsupported undo and precise recompute observations
remain explicitly `not_observable`.

## Sensitive-Output Scan

Exact PowerShell command:

```powershell
$root = 'tests/evidence/active-document-inspection'
$rules = @(
  [regex]::Escape(('OPENCAD_BRIDGE_' + 'TO' + 'KEN')),
  [regex]::Escape(('to' + 'ken')),
  [regex]::Escape(('author' + 'ization')),
  [regex]::Escape(('bear' + 'er')),
  [regex]::Escape(('trace' + 'back')),
  [regex]::Escape(('C:' + [char]92 + 'Users' + [char]92)),
  [regex]::Escape(('/' + 'home' + '/')),
  '0x[0-9A-Fa-f]+',
  '(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])',
  '(?i)<(?:FreeCAD|Document|[A-Za-z_][A-Za-z0-9_.]* object at )'
)
$files = Get-ChildItem -LiteralPath $root -File -Recurse
$hits = foreach ($file in $files) {
  Get-Content -LiteralPath $file.FullName | ForEach-Object {
    $candidate = $_ -replace '(?:doc_|snap_|ids_)[A-Za-z0-9_-]{22}', ''
    foreach ($rule in $rules) {
      if ($candidate -match $rule) {
        [pscustomobject]@{ File = $file.Name; Rule = $rule }
      }
    }
    if ($candidate -match '(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43,}(?![A-Za-z0-9_-])') {
      [pscustomobject]@{ File = $file.Name; Rule = 'long-base64url' }
    }
  }
}
if (@($hits).Count -ne 0) { $hits; exit 1 }
"PASS: $($files.Count) files scanned; no unexpected matches."
```

The long base64url rule removes only frozen `doc_`, `snap_`, and `ids_` values
with exactly 22 payload characters before checking the remaining text.

Result: `PASS: 14 files scanned; no unexpected matches.`

The FreeCAD process output also had zero sensitive-value, 64-hex, or raw error
matches.

## Cleanup

- Bridge Stop: passed.
- Observer detach: passed.
- Listener closed: passed.
- FreeCAD process exited: passed.
- Temporary documents closed: passed.
- Unexpected remaining FreeCAD processes: zero.

## Final Recommendation

`PASS`
