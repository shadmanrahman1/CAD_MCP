# FreeCAD Bridge Handshake Setup

This page covers the Issue 003 manual smoke test. It verifies only the authenticated connection handshake.

## Scope

Included:

- Loopback-only bridge connection.
- Per-session token.
- Protocol version.
- Request ID round trip.
- Connected and disconnected status.
- Reconnection after FreeCAD restart.

Excluded:

- CAD modelling operations.
- Arbitrary Python execution.
- Shell execution.
- Filesystem operations.
- Save/export/import.
- Screenshots.

## Build the Staged Add-On

Build the installable add-on bundle from the repository root:

```powershell
.\scripts\build-freecad-addon.ps1
```

This creates:

```text
dist/freecad-addon/OpenCADBridge
```

Install or link that staged directory into FreeCAD. Do not install the raw source folder from `apps/freecad_addon`.

## Environment

Use a local token. Do not commit real tokens or paste them into shared logs.

```powershell
cd F:\Skill_WORK\CODE\MCP
. .\scripts\dev-env.ps1

$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "9787"
$env:OPENCAD_BRIDGE_TOKEN = "<local session token>"
$env:OPENCAD_BRIDGE_TIMEOUT_SECONDS = "2"
```

To generate a cryptographically random development token and launch FreeCAD without printing the token, dot-source the helper:

```powershell
. .\scripts\start-freecad-dev.ps1
```

Start the MCP server from the same PowerShell process so it inherits the same `OPENCAD_BRIDGE_TOKEN`.

Record the current environment:

```powershell
.\scripts\diagnose-environment.ps1
```

## Add-On Location

Install or link this staged directory into FreeCAD's user Mod directory:

```text
dist/freecad-addon/OpenCADBridge
```

Typical Windows FreeCAD Mod directory:

```text
%APPDATA%\FreeCAD\Mod\
```

Restart FreeCAD after adding the add-on.

## Smoke Test Procedure

1. Record the exact FreeCAD version with `scripts/diagnose-environment.ps1`.
2. Run `.\scripts\build-freecad-addon.ps1`.
3. Install or link `dist/freecad-addon/OpenCADBridge` into the FreeCAD Mod directory.
4. Dot-source `. .\scripts\start-freecad-dev.ps1` or otherwise set `OPENCAD_BRIDGE_TOKEN` and launch FreeCAD from that environment.
5. In FreeCAD, switch to the **OpenCAD Bridge** workbench.
6. Run **OpenCAD -> Start Bridge**. This invokes `OpenCAD_StartBridge`.
7. Start the OpenCAD MCP server with `uv run opencad-mcp` from the same PowerShell environment.
8. Call `get_connection_status`.
9. Confirm the response has `status: "connected"`, `bridge_reachable: true`, `freecad_ready: true`, protocol `0.1`, bridge version `0.1.0`, FreeCAD version, FreeCAD Python version, OCCT version, session ID, capabilities, and latency.
10. In FreeCAD, run **OpenCAD -> Stop Bridge**. This invokes `OpenCAD_StopBridge`.
11. Call `get_connection_status` again and confirm the disconnected response is structured and retryable.
12. Run **OpenCAD -> Start Bridge** again and confirm reconnection.
13. Temporarily set an invalid `OPENCAD_BRIDGE_TOKEN` for the MCP process and confirm authentication rejection.
14. Close FreeCAD and confirm the MCP tool reports a structured disconnected status.
15. Inspect logs for token leakage. The full token must not appear.

## Evidence

Store manual evidence here after running the real FreeCAD smoke test:

```text
tests/evidence/bridge-handshake/
|-- connected-response.json
|-- disconnected-response.json
|-- reconnect-response.json
|-- freecad-version.json
`-- manual-test-report.md
```

Do not commit secrets or complete authentication tokens in evidence files.
