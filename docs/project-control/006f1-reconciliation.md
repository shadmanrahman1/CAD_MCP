# 006F.1 Repository Reconciliation

Reconciled on 2026-08-01 before source edits.

## Frozen baseline verification

- Starting branch: `feat/006f-public-readonly-mcp-surface`.
- Starting HEAD: `389e417222dad828059e28c9d972290580b6620a`.
- Annotated tag: `public-readonly-mcp-v0.7.0`; `git rev-list -n 1` resolved to the exact
  starting HEAD.
- Package version: 0.7.0; bridge 0.1.0; protocol 0.1; validated FreeCAD 1.1.1.
- Full pre-change gate: 560 tests passed in 104.71 seconds; Ruff lint and format passed;
  Pyright reported zero errors and zero warnings.
- Frozen wheel SHA-256:
  `faad8b5ea5535cdb61e4a6c179a81964c7063a76e01d22b12d0cd30479dc466d`.
- Frozen sdist SHA-256:
  `9fddd258bf66269f4baad5a64c82ac7eff9876295ecf574dd740f418463020d0`.
- The 006F artifact manifest named the same source commit and its sizes and hashes matched.
- There were no tracked modifications. Pre-existing untracked external-CAD planning materials
  were present and are excluded from 006F.1.

The implementation branch was created directly from the frozen tag as
`feat/006f1-setup-doctor-alpha-packaging`.

## Architecture reused

- Distribution: `opencad-forge`; import package: `opencad_mcp`; existing server entry point:
  `opencad-mcp = opencad_mcp.server:main`.
- Exact public tool catalogue remains `cadforge_health`, `cadforge_capabilities`,
  `cadforge_active_document`, `cadforge_list_objects`, and `cadforge_dependencies`.
- Typed loopback bridge client and strict protocol schemas were reused; no bridge method or MCP
  tool was added.
- Actual bridge defaults come from `opencad_freecad_adapter.settings`: host `127.0.0.1`, port
  9787, two-second timeout, credential from `OPENCAD_BRIDGE_TOKEN`.
- Add-on source is `apps/freecad_addon/OpenCADBridge`; the staged payload is built by
  `scripts/build_freecad_addon.py` into `dist/freecad-addon/OpenCADBridge`.
- The installed user add-on location discovered on this machine is the FreeCAD 1.1 Mod root;
  doctor reports only the leaf name by default and does not disclose the full user path.
- Hatchling builds the wheel and sdist from exact package allowlists in `pyproject.toml`.
- Development state and caches remain on the project drive through `scripts/dev-env.ps1`.

## Gap and scope decision

006F had no `cadforge` command, setup result schema, bounded discovery library, version-alignment
model, non-destructive installer primitives, durable alpha bundle, bundle manifest, or public
manual-install workflow. 006F.1 adds only those capabilities. It does not merge the external-CAD
spike, change the bridge protocol, expand the five-tool MCP surface, repair external clients, or
add any CAD mutation, installer, updater, or automatic uninstaller.

Version 0.7.1 is the smallest compatible change: the frozen 0.7 public MCP contract remains
unchanged while a new setup CLI and packaging workflow are added.
