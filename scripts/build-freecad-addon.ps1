[CmdletBinding()]
param(
    [string]$Output = ""
)

$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "dev-env.ps1") -Quiet
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

$argsList = @((Join-Path $RepoRoot "scripts/build_freecad_addon.py"))
if ($Output) {
    $argsList += @("--output", $Output)
}

uv run python @argsList
