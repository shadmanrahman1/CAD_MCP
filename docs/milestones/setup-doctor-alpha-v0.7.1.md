# Setup Doctor and Alpha Packaging v0.7.1

Milestone 006F.1 adds a read-only setup diagnostic and a verifiable public-alpha distribution
without changing the frozen 006F MCP or bridge contract.

## Implemented

- `cadforge doctor` with human/JSON output, verbose evidence, strict mode, stable status/check/exit
  contracts, and sanitized internal/usage failures.
- Bounded deterministic Windows FreeCAD discovery and fixed trusted FreeCADCmd metadata probe.
- Central compatibility policy: validated 1.1.1, supported-unvalidated 1.1.x, unsupported, unknown.
- Safe OpenCADBridge discovery, required-file/version/source parity, duplicate/backup/nested/case/
  legacy/reparse classification, and no discovered-code import.
- Loopback endpoint, listener identity, credential, bridge/protocol/version checks using only the
  typed read-only handshake.
- Distribution, entrypoint, Python/MCP SDK, actual MCP startup, exact five-tool discovery, clean
  stdout, timeout, and shutdown checks.
- Product/distribution/add-on/bridge/protocol/bundle/source-commit alignment with editable-mode
  detection.
- Internal typed installer foundation for component/layout/manifest/path/hash/dry-run/backup/
  atomic-copy-plan/rollback metadata. It performs no installation.
- Deterministic durable alpha directory and ZIP, strict manifest, component checksums, adjacent
  archive checksum, portable client configuration, and manual setup/removal guidance.

## Preserved boundaries

The public MCP surface remains exactly five read-only tools. There is no 006G object/property
inspection, semantic relationship work, mutation, arbitrary Python, import/export, CAD Skills
integration, remote bridge, automatic repair, full installer, updater, automatic uninstaller,
telemetry, analytics, or external-client installation.

The product version is 0.7.1. Bridge 0.1.0, protocol 0.1, and the public
`cadforge-read-only/0.7` contract remain unchanged.

## Evidence summary

- Frozen pre-change baseline: 560 tests passed; Ruff and Pyright passed; 006F tag/commit/artifact
  hashes matched.
- Expanded automated suite, lint, type, security, vulnerability, bundle, isolated install, and
  actual Codex checks pass. Exact final counts are recorded in the automated-test report.
- Real Windows bridge-stopped doctor, isolated listener/auth/protocol/mismatch/duplicate scenarios,
  and fresh bundle installation pass without token disclosure or CAD-document access.
- Real running-bridge authentication and protocol checks pass against an owned FreeCAD process
  and disposable profile. A FreeCAD startup script called the same internal lifecycle service as
  the GUI commands on the GUI thread. The capture sent only `bridge.handshake`, opened no CAD
  document, performed no mutation, and verified the bridge, process, profile, and credential were
  removed afterward without touching the pre-existing user FreeCAD session.
- Claude Code remains an optional external missing-module blocker; no pass is claimed and no
  launcher repair was attempted.
