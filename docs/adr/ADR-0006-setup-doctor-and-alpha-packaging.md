# ADR-0006: Separate Read-Only Setup Doctor and Alpha Packaging

- Status: Accepted
- Date: 2026-08-01
- Milestone: 006F.1

## Context

Frozen 006F exposes exactly five read-only MCP tools but had no stable way to diagnose FreeCAD,
the installed OpenCADBridge payload, bridge authentication/protocol, MCP startup, cross-component
versions, or release-bundle integrity. Future 009A installation work also needs path, manifest,
backup, dry-run, atomic-copy-plan, and rollback schemas without prematurely exposing a destructive
installer.

## Decision

Add a separate `cadforge doctor` console entry point. Doctor builds one strict result model and
renders it as human text or JSON. It uses bounded provider interfaces for platform, FreeCAD,
add-on, bridge, MCP, and bundle observations. The MCP server and CAD-domain tool registration are
not used as a generic setup transport and remain exactly the frozen five tools.

FreeCAD discovery is deterministic and bounded. Only an identity-checked FreeCADCmd candidate may
run the fixed metadata probe. Add-on Python is inspected as text and regular-file hashes and is
never imported. Bridge probing reuses the typed read-only handshake on loopback. MCP discovery is
an isolated bounded STDIO process.

Place internal non-destructive installer models under `opencad_mcp.setup.installer`. They produce
dry-run, atomic-copy, and rollback metadata only; they never execute a copy, rename, delete,
registry edit, PATH edit, preference edit, install, update, or uninstall.

Build the public alpha into intentionally retained `release/` output with a strict manifest,
component checksums, adjacent archive checksum, deterministic paths/timestamps/order, and archive
security validation. Release output remains reproducible from tracked source and is not committed
as binary repository content.

## Consequences

- Product version advances compatibly to 0.7.1; bridge 0.1.0, protocol 0.1, and the public MCP
  contract remain unchanged.
- Doctor can honestly report partial, blocked, and unverified state without changing it.
- JSON stdout stays automation-safe and credential-free.
- 009A can reuse reviewed typed primitives but still requires a separate authorization and design
  review for real transactions and recovery.
- Full installer/updater/uninstaller, automatic repair, remote bridge, CAD mutation, and 006G or
  later inspection work remain deferred.
