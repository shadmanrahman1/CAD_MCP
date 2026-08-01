# 006F.1 External Client Evidence

Date: 2026-08-02 (Asia/Dhaka).

## Codex

- Client: `codex-cli 0.146.0-alpha.3.1` from the available VS Code installation.
- Installation under test: the alpha-bundle wheel installed into a disposable Python 3.11
  environment by `scripts/smoke_006f1_codex_client.py`.
- Execution: ephemeral, user configuration ignored, read-only sandbox, exact five-tool allowlist,
  no shell/filesystem/browser request, and no bridge credential.
- Structurally observed completed MCP calls: `cadforge_health` and
  `cadforge_capabilities`; order is intentionally not significant.
- Result: CADForge 0.7.1, exactly five tools, all read-only, writes disabled, calls succeeded.
- Bridge state: intentionally unavailable; health reported that state honestly.
- Evidence: `codex-client.json`.
- Cleanup: disposable Python environment and Codex session files removed; no repository write was
  requested.

## Claude Code

- Launcher: user npm PowerShell/cmd shim present.
- Node.js: 22.17.0.
- `claude.cmd --version`: **EXTERNAL BLOCKER** with `MODULE_NOT_FOUND` for the separately installed
  `@anthropic-ai/claude-code/cli.js` entry point.
- No Claude session or Claude MCP pass is claimed.
- The launcher was not installed, repaired, removed, or modified. This optional external blocker
  does not convert a passing CADForge package/STDIO gate into a failure or a Claude pass.
