[CmdletBinding()]
param(
    [switch]$SkipSync
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

. (Join-Path $PSScriptRoot "dev-env.ps1")

Set-Location $RepoRoot

uv python install 3.11
uv python pin 3.11

if (-not $SkipSync) {
    uv sync --all-groups
}

Write-Host "OpenCAD Forge local environment is ready."
Write-Host "Virtual environment: $env:UV_PROJECT_ENVIRONMENT"
Write-Host "uv cache: $env:UV_CACHE_DIR"
Write-Host "npm cache: $env:NPM_CONFIG_CACHE"
