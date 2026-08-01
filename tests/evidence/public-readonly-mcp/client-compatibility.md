# 006F MCP Client Compatibility

Date: 2026-08-01

## Codex

- Executable: VS Code-bundled `codex.exe`.
- Version: `codex-cli 0.146.0-alpha.3.1`.
- Mode: `exec --ephemeral --ignore-user-config --sandbox read-only` with only the five
  `cadforge` tools enabled and bridge variables inherited from the credential-owning process.
- Result: PASS against the real FreeCAD bridge. Codex discovered exactly five tools and called
  health, capabilities, active document, object listing with limit 2, and dependencies.
- Reported state: 8/8 health layers healthy, 5/5 tools available/read-only, four active objects,
  two of four objects returned on the first page, and a four-node/four-edge direct graph.
- Evidence: `codex-active-client.md` and `active-document.json`.
- STDIO unavailable-bridge and clean-shutdown behavior: `test_mcp_stdio_protocol.py`.

The configuration keys were checked against the official Codex MCP and configuration references:
<https://developers.openai.com/codex/mcp/> and
<https://developers.openai.com/codex/config-reference/>.

## Claude Code

- `claude.cmd --version` was attempted with Node.js `v22.17.0`.
- Result: EXTERNAL BLOCKER. The installed launcher targets a missing module at the normal global
  npm package location and exits with `MODULE_NOT_FOUND` for `@anthropic-ai/claude-code/cli.js`.
- No real Claude session is claimed. Repairing or reinstalling a global user package is outside
  milestone authority.
- Closest approved fallback: the real MCP SDK STDIO subprocess harness validates discovery,
  schemas, repeated calls, unavailable bridge behavior, process interruption, and clean shutdown.
- The `.mcp.json` example was checked against Anthropic's MCP guide:
  <https://docs.anthropic.com/en/docs/claude-code/mcp>.
