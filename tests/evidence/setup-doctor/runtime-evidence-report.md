# 006F.1 Autonomous Windows and FreeCAD Runtime Evidence

Date: 2026-08-02 (Asia/Dhaka). Credentials, personal absolute paths, process command lines, and
raw logs are excluded. No user CAD document was opened, modified, saved, or deleted.

## Environment

| Component | Verified value |
| --- | --- |
| Windows / architecture | Windows 64-bit / AMD64 |
| CADForge development distribution | 0.7.1 on Python 3.11.15 / MCP 1.28.1 |
| Fresh bundle installation | Python 3.11.15 / MCP 1.29.0 within the supported range |
| FreeCAD | 1.1.1, build 20260414 |
| FreeCAD embedded runtime | Python 3.11.14; Qt/PySide 6.8.3; OCCT 7.8.1 |
| OpenCADBridge / protocol | 0.1.0 / 0.1 |
| Real test endpoint | localhost-only, owned ephemeral port |

## Scenarios

| Scenario | Result | Evidence and boundary |
| --- | --- | --- |
| Bridge stopped | PASS | `bridge-stopped.json`; real discovery/runtime/add-on/MCP/bundle checks plus honest bridge-unavailable exit 2 |
| Autonomous bridge startup | PASS | `bridge-running.json`; hidden owned FreeCAD, disposable profile, GUI-thread shared lifecycle, no clicks |
| Port conflict | PASS | `isolated-scenarios.json`; controlled unrelated listener classified and removed |
| Authentication failure | PASS | Controlled wrong credential returned sanitized `AUTHENTICATION_FAILED` |
| Protocol mismatch | PASS | Controlled fixture returned `INVALID_PROTOCOL_VERSION` |
| Version/staging mismatch | PASS | Temporary component mismatch rejected without changing installed state |
| Duplicate/backup simulation | PASS | Temporary load/backup roots covered active, nested, backup, and alias policy |
| Fresh alpha installation | PASS | `bundle-fresh-install.json`; safe extraction, wheel install, exact tools, doctor, cleanup |
| Actual alignment | PASS with expected development warning | Product/add-on/bridge/protocol/bundle aligned; editable and pre-commit dirty provenance reported honestly |
| Actual Codex | PASS | `codex-client.json`; isolated wheel, health/capabilities only, five read-only tools |
| Claude Code | ACCEPTED EXTERNAL BLOCKER | Missing external npm module; no repair and no pass claim |
| Autonomous cleanup | PASS | `cleanup.json`; no owned listener/process/controller/profile/credential remained |

## FreeCAD lifecycle

`run_006f1_runtime_controller.ps1` staged OpenCADBridge into a disposable profile and launched one
owned hidden FreeCAD process. `freecad_006f1_runtime_bootstrap.py` ran on the GUI thread and called
`start_bridge_from_environment()`, the same internal service used by the workbench command. The
capture sent only `bridge.handshake`; active-document state remained absent before start and after
stop. A file signal caused the GUI-thread timer to call `stop_bridge()` and quit FreeCAD. The
controller removed the credential and profile and never targeted a pre-existing process.
