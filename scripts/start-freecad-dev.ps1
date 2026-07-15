[CmdletBinding()]
param(
    [string]$FreeCadPath = "",
    [int]$Port = 9787
)

$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "dev-env.ps1") -Quiet

function Find-FreeCadGui {
    if ($FreeCadPath) {
        if (-not (Test-Path -LiteralPath $FreeCadPath -PathType Leaf)) {
            throw "FreeCAD path must point to FreeCAD.exe."
        }
        $resolvedFreeCadPath = (Resolve-Path -LiteralPath $FreeCadPath).Path
        if ([System.IO.Path]::GetFileName($resolvedFreeCadPath) -ine "FreeCAD.exe") {
            throw "FreeCAD path must point to FreeCAD.exe."
        }
        return $resolvedFreeCadPath
    }

    $command = Get-Command "FreeCAD.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command -and $command.Source) {
        return $command.Source
    }

    $roots = @(
        $env:ProgramFiles,
        [Environment]::GetEnvironmentVariable("ProgramFiles(x86)"),
        $env:LOCALAPPDATA
    ) | Where-Object { $_ }

    foreach ($root in $roots) {
        $candidateRoots = Get-ChildItem -Path $root -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like "FreeCAD*" }

        foreach ($candidateRoot in $candidateRoots) {
            $candidate = Join-Path $candidateRoot.FullName "bin\FreeCAD.exe"
            if (Test-Path -LiteralPath $candidate) {
                return $candidate
            }
        }
    }

    return $null
}

$bytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $rng.GetBytes($bytes)
}
finally {
    $rng.Dispose()
}

$env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
$env:OPENCAD_BRIDGE_PORT = [string]$Port
$env:OPENCAD_BRIDGE_TOKEN = [Convert]::ToBase64String($bytes)
$env:OPENCAD_BRIDGE_TIMEOUT_SECONDS = "2"

$freeCadExe = Find-FreeCadGui
if (-not $freeCadExe) {
    throw "FreeCAD.exe was not found. Pass -FreeCadPath with the full FreeCAD.exe path."
}

Start-Process -FilePath $freeCadExe -WindowStyle Normal

Write-Host "FreeCAD launched for OpenCAD bridge development."
Write-Host "Bridge host: $env:OPENCAD_BRIDGE_HOST"
Write-Host "Bridge port: $env:OPENCAD_BRIDGE_PORT"
Write-Host "The session token is set in this PowerShell process and was not printed."
