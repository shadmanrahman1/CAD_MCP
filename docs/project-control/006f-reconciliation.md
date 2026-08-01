# 006F Repository Reconciliation

Date: 2026-08-01

Milestone: 006F Public Read-Only MCP Surface

## Frozen starting point

- Starting branch: `spike/external-cad-skills-interoperability`
- Starting HEAD: `a5f2c89815759eb96ff6b2a35008319362d68b2e`
- Frozen tag: `dependency-inspection-v0.6.0`
- Implementation branch: `feat/006f-public-readonly-mcp-surface`
- Working tree: no tracked or staged changes; unrelated untracked external-CAD planning files
  were present and remain outside 006F staging.
- Baseline gates: Ruff lint and formatting passed, Pyright passed after activating the local
  virtual-environment context, and 512 Pytest tests passed.

## Reused architecture

006F reuses the authenticated `127.0.0.1` bridge, strict protocol envelopes, request IDs,
2-second total deadline, 65,536-byte bridge ceiling, GUI-thread dispatcher, opaque lifecycle
identifiers, active-document summary, bounded 500-object prefix, and bounded direct `OutList`
dependency graph frozen in 006B through 006E. No frozen add-on method or wire schema changed.

## Missing components at intake

The repository had two foundation MCP tools but no public document surface, public schemas,
public error taxonomy, public pagination, tool annotations, typed client methods for all frozen
inspection operations, package version 0.7.0, client examples, 006F runtime evidence, or 006F
release documentation.

## Contract decisions

The exact public names are:

1. `cadforge_health`
2. `cadforge_capabilities`
3. `cadforge_active_document`
4. `cadforge_list_objects`
5. `cadforge_dependencies`

The `cadforge_` prefix follows the product-facing work-package convention and avoids generic
name collisions. Intent-oriented nouns were preferred over leaking internal bridge method names.
The older work product's proposed object-summary getter diverges from the controlling task: it is
006G typed-property/object-detail work and is not exposed. Legacy `health_check` and
`get_connection_status` helpers remain importable for frozen tests but are no longer registered.

## Versions and packaging

- Distribution/server version: `0.7.0`
- Public contract: `cadforge-read-only/0.7`
- Public result/error schemas: `0.7`
- Frozen bridge version: `0.1.0`
- Frozen protocol version: `0.1`
- Supported runtime for this release: FreeCAD `1.1.1` exactly
- Console entry point: `opencad-mcp`

## Compatibility results and retained limits

- The source default bridge port is `9787`; older smoke notes mentioning `8765` are not used.
- The public paginator refetches and fingerprints the frozen 500-object prefix. Documents above
  500 objects report exact upstream truncation; objects beyond that prefix are not addressable.
- Dependency depth is exactly one direct `OutList` view. No semantic hierarchy is implied.
- Codex and Claude configurations must inherit the bridge token from the environment; examples
  never store a real token.
- Real FreeCAD 1.1.1, the installed add-on, installed-package STDIO, and an actual Codex client
  passed. The installed Claude Code launcher is externally broken because its target global npm
  module is absent; no Claude pass is claimed, and the exact blocker plus protocol-harness
  fallback are recorded in `tests/evidence/public-readonly-mcp/client-compatibility.md`.
