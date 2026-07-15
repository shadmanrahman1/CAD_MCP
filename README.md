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

## Run the MCP Server

```powershell
uv run opencad-mcp
```

Current tool:

- `health_check`: returns service, version, SDK version, and capability metadata without requiring FreeCAD.

## Current Boundaries

- No arbitrary Python execution.
- No FreeCAD document mutation.
- No file export/import tools.
- No engineering or manufacturing claims.
