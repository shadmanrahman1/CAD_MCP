# 006F/006F.1 MCP Client Configuration

These examples use the repository environment. Replace the repository path for another install.
Set the bridge variables in the client process environment; never write the real token into a
tracked file or shell history.

```powershell
$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "9787"
$env:OPENCAD_BRIDGE_TOKEN = "<ephemeral-local-token>"
$env:OPENCAD_BRIDGE_TIMEOUT_SECONDS = "2"
```

## Codex

Current Codex configuration uses `[mcp_servers.<name>]` with `command`, `args`, `cwd`, `env`, or
`env_vars` for STDIO servers. The following belongs in user `~/.codex/config.toml`, or in trusted
project `.codex/config.toml` when project policy permits:

```toml
[mcp_servers.cadforge]
command = "F:\\Skill_WORK\\CODE\\MCP\\.venv\\Scripts\\opencad-mcp.exe"
args = []
cwd = "F:\\Skill_WORK\\CODE\\MCP"
enabled = true
required = false
startup_timeout_sec = 10
tool_timeout_sec = 10
env_vars = [
  "OPENCAD_BRIDGE_HOST",
  "OPENCAD_BRIDGE_PORT",
  "OPENCAD_BRIDGE_TOKEN",
  "OPENCAD_BRIDGE_TIMEOUT_SECONDS",
]
enabled_tools = [
  "cadforge_health",
  "cadforge_capabilities",
  "cadforge_active_document",
  "cadforge_list_objects",
  "cadforge_dependencies",
]
```

Check with `codex mcp list --json` and `/mcp`. The official Codex MCP and configuration pages are
<https://developers.openai.com/codex/mcp/> and
<https://developers.openai.com/codex/config-reference/>.

The 006F.1 bundle uses `python -m opencad_mcp.server` so one portable template works after wheel
installation. The configuration contract above remains valid for repository development.

## Claude Code

Claude Code project configuration uses `.mcp.json`. On Windows JSON backslashes must be doubled.
Environment expansion keeps the token out of the file:

```json
{
  "mcpServers": {
    "cadforge": {
      "type": "stdio",
      "command": "F:\\Skill_WORK\\CODE\\MCP\\.venv\\Scripts\\opencad-mcp.exe",
      "args": [],
      "env": {
        "OPENCAD_BRIDGE_HOST": "${OPENCAD_BRIDGE_HOST:-127.0.0.1}",
        "OPENCAD_BRIDGE_PORT": "${OPENCAD_BRIDGE_PORT:-9787}",
        "OPENCAD_BRIDGE_TOKEN": "${OPENCAD_BRIDGE_TOKEN}",
        "OPENCAD_BRIDGE_TIMEOUT_SECONDS": "${OPENCAD_BRIDGE_TIMEOUT_SECONDS:-2}"
      }
    }
  }
}
```

Use `claude mcp get cadforge` or `/mcp` after approving the project-scoped server. Anthropic's
current MCP guide is <https://docs.anthropic.com/en/docs/claude-code/mcp>.

## Windows notes

- The `opencad-mcp.exe` console entry point avoids shell quoting and PowerShell execution-policy
  issues.
- Use absolute paths in client configuration. The server does not require a writable cache on
  `C:` and writes no protocol logs to stdout.
- The bridge is fixed to `127.0.0.1`; remote hosts are rejected.
- A configured client can still discover health/capabilities when FreeCAD is unavailable. The
  other tools return safe structured errors.
