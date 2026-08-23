# OpenCAD Forge

OpenCAD Forge (CADForge) is a FreeCAD-first, MCP-native foundation for verified agentic CAD workflows.

Version 0.8.0 exposes a bounded, local, read-only MCP inspection surface plus a read-only setup
doctor and verifiable public-alpha packaging. FreeCAD document
state remains authoritative; the public server does not expose mutation, arbitrary Python,
arbitrary property access, import, or export.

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

The stable setup doctor checks FreeCAD, OpenCADBridge, the bridge, MCP startup, version alignment,
and an alpha bundle without changing any local state:

```powershell
uv run cadforge doctor
uv run cadforge doctor --format json
```

Doctor has no repair mode, performs no install/update/uninstall, and emits no telemetry. See the
[006G contract](docs/contracts/006g-targeted-object-inspection-contract.md) and
[Windows alpha guide](docs/setup/006g-windows-alpha-install.md).

The legacy foundation environment snapshot remains available as:

```powershell
.\scripts\diagnose-environment.ps1
```

This emits machine-readable JSON. FreeCAD detection is non-fatal; if FreeCAD is not installed or not found, the FreeCAD fields are `null`.

## Build the Public Alpha Bundle

```powershell
uv run python scripts/build_alpha_bundle.py
```

The intentionally retained output is under `release/` and includes an adjacent archive SHA-256.

## Run the MCP Server

```powershell
uv run opencad-mcp
```

Current tools:

- `cadforge_health`
- `cadforge_capabilities`
- `cadforge_active_document`
- `cadforge_list_objects`
- `cadforge_dependencies`
- `cadforge_inspect_object`

See [the 006G targeted-inspection contract](docs/contracts/006g-targeted-object-inspection-contract.md) and
[client configuration examples](docs/setup/006f-mcp-clients.md). Legacy internal helpers and
bridge operations are not registered as public MCP tools.

## FreeCAD Bridge Handshake

The authenticated bridge remains a loopback-only internal transport. The public MCP server can
invoke only handshake, dispatcher probe, active-document summary, bounded object listing,
bounded direct dependency inspection, and curated targeted object inspection. It exposes no
generic bridge command.

Bridge environment variables:

```powershell
$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "9787"
$env:OPENCAD_BRIDGE_TOKEN = "<local session token>"
$env:OPENCAD_BRIDGE_TIMEOUT_SECONDS = "2"
```

The 006F real-runtime workflow is documented in
[docs/smoke/006f-public-readonly-real-freecad-runbook.md](docs/smoke/006f-public-readonly-real-freecad-runbook.md).

Build the staged FreeCAD add-on before installing it:

```powershell
.\scripts\build-freecad-addon.ps1
```

## Current Boundaries

- No arbitrary Python execution.
- No FreeCAD document mutation.
- No caller-selected or arbitrary property inspection.
- No file export/import tools.
- No semantic hierarchy or mutation precondition handles.
- No engineering or manufacturing claims.
