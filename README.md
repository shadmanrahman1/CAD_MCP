# OpenCAD Forge

OpenCAD Forge is a FreeCAD-first, MCP-native foundation for verified agentic CAD workflows.

This initial milestone intentionally does not implement FreeCAD operations. It creates the project foundation, dependency boundaries, local development configuration, and a FreeCAD-independent MCP health-check tool.

## Local Setup

From this repository root:

```powershell
.\scripts\bootstrap.ps1
```

The bootstrap script keeps development state on this drive:

- Python virtual environment: `.venv`
- uv cache: `.cache/uv`
- pip cache: `.cache/pip`
- npm cache: `.cache/npm`
- pre-commit cache: `.cache/pre-commit`

To load those paths in a new PowerShell session without reinstalling dependencies:

```powershell
. .\scripts\dev-env.ps1
```

## Run Checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

## Diagnose the Local Environment

```powershell
.\scripts\diagnose-environment.ps1
```

This emits machine-readable JSON. FreeCAD detection is non-fatal; if FreeCAD is not installed or not found, the FreeCAD fields are `null`.

## Run the MCP Server

```powershell
uv run opencad-mcp
```

Current tools:

- `health_check`: returns service, version, SDK version, and capability metadata without requiring FreeCAD.
- `get_connection_status`: checks the authenticated local FreeCAD bridge and returns connected metadata or a structured disconnected error.

## FreeCAD Bridge Handshake

Issue 003 adds only the authenticated bridge handshake. It does not add CAD modelling, arbitrary Python execution, filesystem access, export, screenshots, graph memory, or a dashboard.

Bridge environment variables:

```powershell
$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "9787"
$env:OPENCAD_BRIDGE_TOKEN = "<local session token>"
$env:OPENCAD_BRIDGE_TIMEOUT_SECONDS = "2"
```

Manual FreeCAD smoke-test steps are documented in [docs/setup/freecad-bridge-handshake.md](docs/setup/freecad-bridge-handshake.md).

Build the staged FreeCAD add-on before installing it:

```powershell
.\scripts\build-freecad-addon.ps1
```

## Current Boundaries

- No arbitrary Python execution.
- No FreeCAD document mutation.
- No file export/import tools.
- No engineering or manufacturing claims.
