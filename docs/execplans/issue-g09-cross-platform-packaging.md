# Issue G-09 Cross-Platform Packaging Installation Host Compatibility

## Current gate

```text
PLAN PROPOSED - FOCUSED INDEPENDENT REVIEW PENDING
```

Predecessor: `bf38ce13ae8e7d5398d768cff26a576cb36fc86a` (G-08, tag
`design-package-v0.1.0`); implementation branch
`feat/g09-cross-platform-packaging`. Product stays 0.8.0; freeze tag
`cross-platform-runtime-v0.1.0`.

## Objective

Make CADForge installable by a normal user without reconstructing a dev
environment. Generation works WITHOUT FreeCAD. The user runs:
install → doctor → generate → verify → package.

## Architecture

One PowerShell installation script (`scripts/install_cadforge.ps1`) that:
1. Creates an isolated venv at a user-configurable INSTALL_ROOT (not hardcoded F:)
2. Installs the CADForge wheel + pinned dependencies from PyPI via uv
3. Runs post-install qualification (doctor)
4. Records installation metadata

The generation sidecar uses the same venv — no separate environment needed.
The install root separates runtime from user data/workspace.

## Doctor extension

Additive checks to the existing 006F.1 doctor:
- `generation_runtime`: build123d/OCP importable in current env
- `generation_sidecar`: build123d-mcp executable discoverable
- `generation_workspace`: writable workspace root available

Missing FreeCAD does not fail generation-only usage.

## SAC classification

Smart App Control blocks unsigned OCCT DLLs on this host (proven in G-06).
The owner manually disabled SAC to unblock development. G-09 documents this
as a known distribution constraint; it does NOT attempt to bypass, sign,
or modify policy. Classification: WINDOWS_SAC_ENFORCEMENT_BLOCK_CONFIRMED.

## Platform classification

Windows x64: LOCAL_REAL (this host, real clean install evidence).
Linux x64 / macOS Apple Silicon: UNTESTED (no runner access).

## Scope exclusions

No cloud service, no background updater, no installer GUI, no FreeCAD
mutation/import, no public MCP expansion, no LLM/vision, no 006H, no G-10+.

## Freeze conditions

Full automated gates green; fresh code review READY FOR CLEAN INSTALL SMOKE;
real clean-install smoke PASS (install→doctor→generate→package→uninstall→reinstall);
fresh freeze review READY TO FREEZE G-09; commit + tag `cross-platform-runtime-v0.1.0`.
