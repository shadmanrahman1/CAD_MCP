# CADForge cross-platform installation script.
# Creates an isolated venv, installs pinned dependencies, and qualifies the runtime.
# Usage: .\scripts\install_cadforge.ps1 [-InstallRoot <path>] [-WorkspaceRoot <path>]
# SAC note: if Smart App Control blocks unsigned OCCT DLLs, the user must
# manually disable SAC or use a machine whose policy permits the dependency.

param(
    [string]$InstallRoot = "$env:LOCALAPPDATA\CADForge\runtime",
    [string]$WorkspaceRoot = "$env:LOCALAPPDATA\CADForge\data",
    [switch]$SkipQualification
)

$ErrorActionPreference = "Stop"

Write-Host "=== CADForge Installation ==="
Write-Host "Install root: $InstallRoot"
Write-Host "Workspace root: $WorkspaceRoot"

if (Test-Path (Join-Path $InstallRoot ".cadforge-installed")) {
    Write-Host "CADForge is already installed at $InstallRoot"
    Write-Host "Use -Force to reinstall or remove the directory first."
    exit 0
}

New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null
New-Item -ItemType Directory -Force -Path $WorkspaceRoot | Out-Null

$repoRoot = Split-Path (Split-Path $PSScriptRoot) -Parent
$wheel = Get-ChildItem (Join-Path $repoRoot "dist") -Filter "*.whl" |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1

if (-not $wheel) {
    Write-Error "No wheel found in dist/. Run 'uv build' first."
    exit 1
}

Write-Host "Installing wheel: $($wheel.Name)"

& uv venv $InstallRoot --python 3.11 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "uv venv failed"; exit 1 }

& uv pip install --python (Join-Path $InstallRoot "Scripts\python.exe") $wheel.FullName 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "wheel install failed"; exit 1 }

& uv pip install --python (Join-Path $InstallRoot "Scripts\python.exe") `
    "build123d>=0.10,<0.12" `
    "cadquery-ocp-novtk!=7.9.3.1.1" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "dependency install failed"; exit 1 }

$marker = Join-Path $InstallRoot ".cadforge-installed"
@{
    installed_at = (Get-Date).ToUniversalTime().ToString("o")
    wheel = $wheel.Name
    install_root = $InstallRoot
    workspace_root = $WorkspaceRoot
} | ConvertTo-Json | Set-Content $marker

if (-not $SkipQualification) {
    Write-Host "Running post-install qualification..."
    $qualScript = Join-Path $PSScriptRoot "qualify_cadforge_install.py"
    & (Join-Path $InstallRoot "Scripts\python.exe") $qualScript ``
        --workspace $WorkspaceRoot 2>&1 | Write-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Post-install qualification reported issues."
    }
}

Write-Host "=== CADForge installed successfully ==="
