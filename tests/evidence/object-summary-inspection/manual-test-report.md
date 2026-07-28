# 006D Real FreeCAD Manual Test Report

Status: `PASS`

## Environment

- Microsoft Windows 11 Home Single Language, x86_64
- FreeCAD 1.1.1
- Python 3.11.14
- OCCT 7.8.1
- PySide 6.8.3
- Qt 6.8.3
- Protocol 0.1
- Bridge host and port: loopback, 8765
- Installed/staged parity: 29 files, zero SHA-256 mismatches
- Add-on scan path: one `OpenCADBridge` directory, no nested duplicate
- Loader mode: FreeCAD add-on-root entry-file mode

The OpenCAD workbench activated, both Start/Stop commands registered, the
combined document/object observer attached, and the bridge exposed exactly one
listener during the run. The successful-run FreeCAD log contained no Python stack trace
or unhandled exception.

## Functional results

- No active document returned typed `NO_ACTIVE_DOCUMENT`, retryable, with a
  null result.
- Empty, one-object, and six-object heterogeneous fixtures validated against
  the frozen collection and nested object schemas in native document order.
- Every nested object kept `has_shape=null`, `status=unknown`, empty
  relationship arrays, and empty property categories.
- Label rename preserved the object ID and minted a fresh snapshot ID.
- Delete/recreate invalidated the old object ID and used a new lifecycle epoch
  and object ID.
- Sequential reliability was 100/100 with 100 unique snapshots, stable
  document/object IDs, and correct request correlation.
- The concurrent burst was 12/12 with 12 unique snapshots, stable identities,
  correct correlation, and no deadlock.
- A near-capture active-document switch returned one stable document snapshot,
  with no mixed-document data and no late success.
- Stop/Start changed identity session, document ID, object ID, coordinator,
  observer, dispatcher, and server; no old-generation result was delivered.

## Observer lifecycle

- Document and object lifecycle capabilities were available.
- The object-create callback was accepted on the GUI thread.
- Label change preserved object identity.
- A `Name` lifecycle notification rotated object identity.
- Object deletion invalidated the old mapping.
- Delete/recreate produced a new epoch and ID.
- Document close removed the document's object and document records.
- Stop detached the observer.
- A callback through the detached observer could not alter the new generation.
- Callback ordering was unambiguous.

## Response and latency

- The installed 500-object response returned 160 of 500 objects in 65,139
  bytes including the newline; the independently encoded 161-object candidate
  required 65,543 bytes.
- The exact writer probe accepted a 65,536-byte line and rejected a
  65,537-byte line.
- Every returned line stayed within the limit.
- Adding the next omitted object exceeded the limit, proving the returned
  prefix was maximal.
- The exact-limit response performed one socket write.
- The one-byte-over response performed zero writes.
- The 500-object request completed in 0.494835 seconds.
- The 501-object request completed in 0.446227 seconds.
- Both returned 160-object maximal prefixes and exact total counts, with
  truncation reported.
- The configured deadline was 2.0 seconds and the Qt heartbeat interval was
  50 ms.
- The 500-object heartbeat gaps were 62, 63, 500, and 62 ms.
- The 501-object heartbeat gaps were 62, 63, 62, 407, and 31 ms.
- The recomputed maximum was 500 ms across nine samples.
- One stable capture executed exactly two staged `document.Objects`
  acquisition sites.
- FreeCAD remained responsive and its successful-run log had no Python stack trace.

## Observation API map

| Observation | Read-only API | Recorded value |
| --- | --- | --- |
| Active document | `App.activeDocument()` scalar identity fixture | `NonMutation` |
| Open documents | `App.listDocuments()` safe names | one fixture document |
| Document name/label | scalar `Name` and `Label` reads | unchanged |
| Object count | `len(document.Objects)` | 4 |
| Native membership/order | fixture-owned scalar object names | unchanged |
| Object scalars | `Name`, `Label`, and `TypeId` | unchanged |
| Visibility | `ViewObject.Visibility` boolean reads | all true, unchanged |
| Modified state | document-bound MDI window read | true, unchanged |
| GUI selection | `Gui.Selection.getSelection()` safe names | empty, unchanged |
| Active workbench | `Gui.activeWorkbench().name()` | `OpenCADBridgeWorkbench` |
| Recompute state | no reviewed precise source | `not_observable` |
| Undo/transaction state | no reviewed read-only source | `not_observable` |

Fixture setup completed before the before-snapshot. The inspected operation
called no Shape, dependency, status, category, recompute, transaction, save,
open, selection-mutation, or document-mutation API.

## Before and after comparison

The before and after records share comparison ID
`non-mutation-006d-real`. Every observable value matched exactly:

- active and open document state;
- document name and label;
- object count, native order, scalar fields, and visibility;
- modified state;
- GUI selection;
- active workbench.

Forbidden getter calls: 0. Observable differences: none. Mutation detected:
false.

## Unsupported observations

Precise recompute state and undo/transaction state had no reviewed read-only
FreeCAD 1.1.1 source. Both are recorded as `not_observable`; the smoke did not
call recompute or mutate transaction state.

## Evidence scan

Evidence scan command: the exact PowerShell block below, run from the repository root

```powershell
$root = 'tests/evidence/object-summary-inspection'
$rules = @(
  [regex]::Escape(('OPENCAD_BRIDGE_' + 'TO' + 'KEN')),
  [regex]::Escape(('to' + 'ken')),
  [regex]::Escape(('author' + 'ization')),
  [regex]::Escape(('bear' + 'er')),
  [regex]::Escape(('trace' + 'back')),
  [regex]::Escape(('C:' + [char]92 + 'Users' + [char]92)),
  [regex]::Escape(('/' + 'home' + '/')),
  [regex]::Escape(('F:' + [char]92)),
  '0x[0-9A-Fa-f]+',
  '(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])',
  '(?i)<(?:FreeCAD|Document|[A-Za-z_][A-Za-z0-9_.]* object at )'
)
$files = Get-ChildItem -LiteralPath $root -File -Recurse
$hits = foreach ($file in $files) {
  Get-Content -LiteralPath $file.FullName | ForEach-Object {
    $candidate = $_ -replace '(?:doc_|snap_|ids_|obj_)[A-Za-z0-9_-]{22}', ''
    $candidate = $candidate -replace [regex]::Escape(
      ('Report View ' + 'trace' + 'back' + ': NONE')
    ), ''
    $candidate = $candidate -replace [regex]::Escape(
      ('report_view_' + 'trace' + 'back' + '": false')
    ), ''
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

The long base64url rule excludes only frozen `doc_`, `snap_`, `ids_`, and
`obj_` identifiers with exactly 22 payload characters before scanning the
remaining text.

The successful-run FreeCAD log was separately checked for Python stack traces,
unhandled exception, dispatcher failure, and timeout markers: zero matches.

## Cleanup

- Repeated Stop was safe.
- The combined observer detached.
- The listener on port 8765 closed.
- All temporary FreeCAD documents closed.
- FreeCAD exited with code 0.
- Remaining FreeCAD processes: zero.
- Remaining listeners on port 8765: zero.

Listener cleanup: PASS
Observer detach: PASS
Report View traceback: NONE

## Final result

Evidence scan result: PASS
Final result: PASS
