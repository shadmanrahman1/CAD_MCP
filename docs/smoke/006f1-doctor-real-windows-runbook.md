# 006F.1 Autonomous Windows Setup-Doctor Runbook

This release-blocking runbook uses no user CAD document and requires no cursor, keyboard, menu,
workbench, or Python-console action. It never attaches to or terminates an unrelated FreeCAD
process.

## Automated prerequisite

Complete Ruff format/lint, Pyright, Bandit, pip-audit, full pytest, package inventory, bundle
security/reproducibility, fresh extraction, isolated wheel installation, installed MCP discovery,
and installed doctor first.

## Non-GUI scenarios

1. `scripts/capture_006f1_bridge_stopped.py` records real Windows, FreeCAD discovery/runtime,
   installed add-on, MCP, bundle, and stopped-bridge classification.
2. `scripts/smoke_006f1_isolated_scenarios.py` uses controlled loopback servers and temporary
   roots for unrelated listener, missing credential, authentication failure, protocol mismatch,
   duplicate/backup add-ons, staged mismatch, and no-mutation proof.
3. `scripts/smoke_006f1_bundle_install.py` safely extracts the final archive, creates an isolated
   Python 3.11 environment, installs its wheel, discovers exactly five tools, runs doctor, and
   removes the environment.
4. `scripts/smoke_006f1_codex_client.py` runs the actual available Codex CLI ephemerally against
   an isolated wheel installation and calls only health and capabilities. Claude Code is probed
   separately and is not repaired.

## Autonomous FreeCAD scenario

Run `scripts/run_006f1_runtime_controller.ps1` with the validated `FreeCAD.exe` and bundle
manifest. The controller:

1. creates a unique disposable profile under the system temporary directory;
2. stages the exact OpenCADBridge payload into that profile;
3. creates an in-memory ephemeral credential and requests an ephemeral loopback port;
4. launches one owned hidden FreeCAD process with isolated user/system configuration;
5. executes `freecad_006f1_runtime_bootstrap.py` on the FreeCAD GUI thread;
6. calls `start_bridge_from_environment()`, the same internal service used by Start Bridge;
7. waits for the owned listener, then runs human and JSON doctor capture;
8. sends only `bridge.handshake` and verifies no active document before or after;
9. signals the GUI-thread bootstrap to call `stop_bridge()` and quit FreeCAD;
10. removes the credential and temporary profile and proves no owned listener/process remains.

The controller may force-stop only the process ID it created, and only on failure cleanup. It
does not enumerate a process and then terminate it by name.

## Evidence

Evidence belongs under `tests/evidence/setup-doctor/`. It records safe component versions,
scenario outcomes, bounded command summaries, and cleanup booleans. It excludes credentials,
personal paths, raw process command lines, user documents, and tracebacks.
