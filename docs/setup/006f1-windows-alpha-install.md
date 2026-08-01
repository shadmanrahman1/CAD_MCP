# CADForge 0.7.1 Windows Public-Alpha Manual Installation

This is a manual, backup-first workflow. There is no full installer, updater, repair command, or
automatic uninstaller in 006F.1.

## Naming map

| Name | Meaning |
| --- | --- |
| CADForge | Product and `cadforge doctor` CLI. |
| `opencad-forge` | Python distribution installed from the wheel. |
| `opencad_mcp` | Python import package containing the MCP server and setup library. |
| `opencad-mcp` | STDIO MCP server process/console entry point. |
| OpenCADBridge / OpenCAD Bridge | FreeCAD add-on and workbench. |
| Bridge listener | Authenticated localhost socket owned by the running add-on. |
| Bridge protocol | Internal version 0.1 contract; not an MCP tool surface. |
| Codex / Claude Code | Optional external MCP clients; neither is installed by CADForge. |

Historical OpenCAD and CAD MCP names may appear in older material. They do not authorize a
repository-wide rename or a separate component.

## Prerequisites

- Windows 10 or 11, 64-bit.
- FreeCAD 1.1.1 for validated release behavior. Other 1.1.x versions are unvalidated.
- Python 3.11. Do not use Python 3.12 for this alpha.
- A project-drive directory for the extracted bundle, environment, and caches.

Set the bundle location without hardcoding a personal drive:

```powershell
$BundleRoot = (Resolve-Path ".\cadforge-alpha-0.7.1").Path
$EnvironmentRoot = Join-Path (Split-Path $BundleRoot -Parent) ".cadforge-alpha-venv"
$env:UV_CACHE_DIR = Join-Path (Split-Path $BundleRoot -Parent) ".uv-cache"
```

Before extraction, compare the archive SHA-256 with the adjacent `.zip.sha256` file. Reject an
archive with a different checksum.

## Python package

```powershell
uv venv --python 3.11 $EnvironmentRoot
$Python = Join-Path $EnvironmentRoot "Scripts\python.exe"
$Wheel = Get-ChildItem -LiteralPath (Join-Path $BundleRoot "artifacts") -Filter "*.whl" |
    Select-Object -Single
uv pip install --python $Python $Wheel.FullName
& $Python -m opencad_mcp.cli --version
```

## FreeCAD add-on

Close FreeCAD before changing its Mod directory. Locate the version-specific user Mod root from
FreeCAD's documented user application-data location. If `OpenCADBridge` already exists, move it
to a clearly named backup outside every FreeCAD Mod/load path. Do not delete an ambiguous copy.

Copy the complete directory:

```text
<bundle>\freecad\OpenCADBridge  ->  <FreeCAD user Mod root>\OpenCADBridge
```

Do not merge directories. The copied payload must preserve every file listed in the bundle
manifest.

## Bridge environment

Generate an ephemeral local token in the PowerShell process that will launch FreeCAD and the MCP
client. The workbench never displays or logs it. Do not save it in a tracked file or shell
history. A PowerShell 5.1-compatible example is:

```powershell
$bytes = New-Object byte[] 32
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$rng.Dispose()
$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = "9787"
$env:OPENCAD_BRIDGE_TOKEN = [Convert]::ToBase64String($bytes)
$env:OPENCAD_BRIDGE_TIMEOUT_SECONDS = "2"
```

Launch FreeCAD from that same PowerShell process, select the OpenCADBridge workbench, and click
**Start Bridge** once for normal interactive use. The release runtime test uses an internal
disposable-profile controller and does not change this public manual workflow.

## Doctor

```powershell
& $Python -m opencad_mcp.cli doctor
& $Python -m opencad_mcp.cli doctor --format json
```

Exit 0 is healthy, 1 is usable with warnings, 2 is blocked or failed, 64 is usage error, and 70 is
an internal failure. Doctor never performs a fix. Follow its bounded remediation and rerun it.

## Codex and Claude Code

Copy `config/codex-config.toml` into a trusted Codex configuration and replace `<PYTHON_3_11>`
with `$Python`. The current Codex contract uses an `[mcp_servers.cadforge]` stdio table, forwards
the four bridge variable names with `env_vars`, and allowlists the exact five tools.

Copy `config/claude-mcp.json` into the intended Claude Code project and replace the same Python
placeholder. Claude Code is optional and separately installed. A broken Claude launcher is an
external-client issue, not proof that CADForge package startup failed.

## Manual removal

Stop Bridge, close FreeCAD, remove the CADForge client configuration entry, and uninstall
`opencad-forge` from the dedicated alpha environment. Remove only the exact installed
`OpenCADBridge` directory after confirming its manifest and backup. Restore a known backup by
copying it back as one complete directory. Delete the dedicated environment and cache only if
their resolved paths are the exact alpha paths you created. Remove
`OPENCAD_BRIDGE_TOKEN` from the shell environment and clear the temporary byte array. No automatic
uninstaller exists.

```powershell
Remove-Item Env:OPENCAD_BRIDGE_TOKEN -ErrorAction SilentlyContinue
[Array]::Clear($bytes, 0, $bytes.Length)
```
