$Quiet = $false
if ($args -contains "-Quiet") {
    $Quiet = $true
}

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

$env:UV_PROJECT_ENVIRONMENT = Join-Path $RepoRoot ".venv"
$env:UV_CACHE_DIR = Join-Path $RepoRoot ".cache\uv"
$env:PIP_CACHE_DIR = Join-Path $RepoRoot ".cache\pip"
$env:NPM_CONFIG_CACHE = Join-Path $RepoRoot ".cache\npm"
$env:PRE_COMMIT_HOME = Join-Path $RepoRoot ".cache\pre-commit"

$cacheDirs = @(
    $env:UV_PROJECT_ENVIRONMENT,
    $env:UV_CACHE_DIR,
    $env:PIP_CACHE_DIR,
    $env:NPM_CONFIG_CACHE,
    $env:PRE_COMMIT_HOME
)

foreach ($cacheDir in $cacheDirs) {
    New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null
}

if (-not $Quiet) {
    Write-Host "Loaded OpenCAD Forge local dev environment."
    Write-Host "Repo root: $RepoRoot"
}
