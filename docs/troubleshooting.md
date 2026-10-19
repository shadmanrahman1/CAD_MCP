# Troubleshooting

Start here: **`uv run cadforge doctor`**. It is read-only, makes no changes and sends no telemetry. Statuses: `HEALTHY`, `WARNING`, `BLOCKED`, `NOT_APPLICABLE`.

## The agent can't see any tools

- Use an **absolute** path in `--directory`.
- Run the exact command from your config in a terminal. It should start and wait silently (it speaks MCP over stdio): `uv run --directory /abs/path/CAD_MCP opencad-mcp`.
- Restart the client after editing its MCP config.
- Make sure `uv` is on the `PATH` the client uses (GUI apps sometimes have a shorter `PATH` than your shell). Use the full path to `uv` as `command` if needed.

## `GENERATION_BACKEND_UNAVAILABLE` / `sidecar_available: false`

The generation engine (`build123d-mcp`) was not found. Fix with one of:

```bash
uv sync --extra generation                       # recommended
# or point at any install:
export CADFORGE_GENERATION_SIDECAR_EXE=/path/to/build123d-mcp   # Windows: ...\build123d-mcp.exe
```

Discovery order: `CADFORGE_GENERATION_SIDECAR_EXE` → `OPENCAD_SIDECAR_EXECUTABLE` → the server's own Python environment → `PATH` → `.venv` / `.sidecar-venv` / `.spike-venv` in the repo. Set `CADFORGE_DISABLE_AUTO_SIDECAR=1` to disable generation entirely.

## `HOST_BLOCKED` on Windows

Windows Smart App Control or antivirus can block freshly installed executables. Allow `build123d-mcp.exe` (or turn off Smart App Control), then retry.

## FreeCAD tools say the bridge is unavailable

Expected unless FreeCAD is running with the add-on. The generation tools work without it.

1. Build and install the add-on: `./scripts/build-freecad-addon.ps1`.
2. In FreeCAD, start the bridge from the **OpenCADBridge** workbench.
3. Copy its session token into `OPENCAD_BRIDGE_TOKEN` in your MCP config's `env`.
4. Re-run `uv run cadforge doctor`. `bridge.port` and `bridge.authentication` should turn `HEALTHY`.

Details: [docs/setup/006g-troubleshooting.md](setup/006g-troubleshooting.md).

## "Python version" errors

CADForge requires Python **3.11** exactly (`>=3.11,<3.12`). `uv` installs it automatically: `uv python install 3.11`.

## `printability.manifold` is `false`

The mesh has non-manifold edges (common where parts touch at an edge). Many slicers repair this automatically. For a clean result, make touching solids overlap slightly or fuse them.

## `open_in_freecad_gui` did nothing

FreeCAD must be installed (1.1.x validated). The launcher targets the interactive Windows desktop; on headless or remote sessions it cannot show a window. The `.FCStd` file is still written under your workspace.

## Still stuck?

Open an issue using the **Bug report** template and paste the output of `uv run cadforge doctor`.
