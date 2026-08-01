# 006F.1 Release Acceptance Matrix

Final release-gate state on 2026-08-02. Every PASS row is backed by the named tracked evidence or
the measured release command recorded in `automated-test-report.md`. The optional broken Claude
installation is isolated from core CADForge health and is not represented as a pass.

| Gate | Status | Evidence / note |
| --- | --- | --- |
| Frozen 006F baseline/tag/artifacts | PASS | `docs/project-control/006f1-reconciliation.md` |
| Doctor installed and runnable | PASS | Repository execution and clean-bundle installation |
| Human and JSON output | PASS | `bridge-stopped.json`; shared-model CLI tests |
| Stable checks/status/severity/exit codes | PASS | Doctor contract, schemas, CLI/model tests |
| Windows/FreeCAD discovery and compatibility | PASS | Real FreeCAD 1.1.1 probe plus discovery/version tests |
| Add-on installation, version, file parity | PASS | Real stopped/running doctor and add-on packaging tests |
| Duplicate/backup/reparse classification | PASS | Temporary isolated evidence and installer/discovery tests |
| Bridge endpoint, port, authentication, protocol | PASS | Stopped, running, and isolated-scenario evidence |
| Real running bridge | PASS | Owned FreeCAD; authenticated `bridge.handshake`; bridge 0.1.0/protocol 0.1 |
| MCP package, entrypoints, startup, exact five tools, shutdown | PASS | Doctor, STDIO tests, clean bundle install |
| Actual Codex | PASS | `codex-client.json`; real health and capabilities calls |
| Claude Code | ACCEPTED EXTERNAL BLOCKER | External launcher module missing; no pass or repair claimed |
| Version and source-commit alignment | PASS | Runtime versions align; editable/dirty pre-commit state is an honest warning; final bundle is rebuilt from HEAD |
| Installer foundation non-destructive | PASS | Architecture note and installer test suite |
| Durable alpha bundle/manifest/checksums | PASS | `release/`; bundle integration tests and post-commit rebuild |
| Archive safety/secret/absolute-path scan | PASS | Bundle integration and evidence sanitation tests |
| Double-build reproducibility | PASS | Byte-identical builds from identical source metadata |
| Fresh extraction/wheel install/doctor | PASS | `bundle-fresh-install.json` |
| No CAD mutation or user document | PASS | All runtime evidence records no CAD document open or mutation |
| Ruff/format/Pyright | PASS | Automated test report |
| Unit/integration/regression | PASS | 689 passed, no failures or skips |
| Bandit/pip-audit | PASS | No medium/high Bandit finding; no known dependency vulnerability |
| Runtime cleanup | PASS | `cleanup.json`; no listener, owned process, controller, profile, or credential remains |
| Documentation synchronized | PASS | Contracts, setup, troubleshooting, architecture, runtime, release, and evidence docs |
| Milestone commit/tag | PASS AT FREEZE | One scoped milestone commit and annotated tag are created only after this gate; post-commit checks verify both |
