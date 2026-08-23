# 006G Targeted Object and Typed Property Inspection Real-FreeCAD Runbook

Run this only after an independent code review returns `READY FOR REAL GUI SMOKE`.

## Preconditions

- Use `G:\FREECAD\bin\FreeCAD.exe` only after confirming it is a regular file and that the
  adjacent `FreeCADCmd.exe` exists.
- Confirm no FreeCAD process is running and no bridge listener owns the selected port.
- Inspect the active FreeCAD user/profile paths and every scanned `Mod` directory for duplicate
  OpenCADBridge copies. Do not remove unrelated add-ons.
- Build a clean staged payload. If an installed payload exists, copy it to a timestamped backup
  outside every scanned add-on directory. Install only the reviewed staged payload and verify
  source/staged/installed hashes.
- Use a disposable profile, an ephemeral unprinted credential, and a controller-owned hidden
  FreeCAD process.

## Required sequence

1. Validate the pending inventory with
   `uv run python scripts/validate_targeted_object_inspection_evidence.py --allow-pending`.
2. Start the controller-owned FreeCAD GUI and let its GUI-thread bootstrap construct the real
   Box, Cylinder, Body, Sketch, Pad, Group, and unsupported Part::Feature fixtures. Pinned
   FreeCAD 1.1.1 does not instantiate the abstract App::Feature fixture reproducibly; the real
   Part::Feature replacement remains outside the registry and additionally proves that Shape is
   not reflected. Fixture setup
   and its recompute occur before non-mutation capture.
3. Start the bridge autonomously and verify handshake capability
   `targeted_object_inspection` without printing the credential.
4. Exercise no-active and empty-document behavior, then exact six-tool MCP discovery and a real
   `cadforge_inspect_object` call.
5. Inspect every supported real fixture and the unsupported fixture. Record native property
   TypeIds, Boolean values, canonical millimetres/degrees, ordering, identity, and fresh
   snapshots. Do not fabricate a property category the pinned runtime does not expose.
6. Capture a before state, run read-only calls, capture the matching after state, and compare the
   approved observables before any deliberate lifecycle mutation.
7. Rename a Label and prove object-ID stability. Delete/recreate a Cylinder and prove rotation
   plus stale old-ID rejection. Stop/Start and prove identity-session rotation plus stale
   pre-restart ID rejection.
8. Run 100 sequential and 12 bounded concurrent targeted inspections. Record measured min,
   median, and max latency without inventing a performance threshold.
9. Record the computed maximum native targeted bridge/public sizes and the automated shared
   encoder 65,536/65,537 proofs. Do not pad a fake FreeCAD object.
10. Run the installed 0.8.0 doctor and require 19 checks with healthy version alignment.
11. Stop the bridge, detach the observer, close the owned FreeCAD process, remove the disposable
    profile, clear the credential environment, and prove the listener/process are absent.
12. Run the strict validator without `--allow-pending`, the complete repository gate, and an
    independent runtime/freeze review.

## Evidence rules

Populate only the exact inventory under `tests/evidence/targeted-object-inspection/`. Evidence
must contain no credential, authorization header, username, private local path, traceback,
exception text, repr, memory address, environment secret, or arbitrary raw property value.
`not_observable` remains an honest limitation and is never converted into PASS.

Any runtime defect requires sanitized failure preservation, full cleanup, a deterministic
regression test, fresh focused review, rebuild/reinstall, affected-fixture rerun, and then the
complete smoke matrix again.
