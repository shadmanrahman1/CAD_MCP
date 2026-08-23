[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$FreeCadPath,
    [Parameter(Mandatory = $true)]
    [string]$BundleManifest,
    [string]$EvidenceRoot = "",
    [int]$StartTimeoutSeconds = 120,
    [int]$StopTimeoutSeconds = 30
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$BuildAddon = Join-Path $PSScriptRoot "build_freecad_addon.py"
$ProfileProbe = Join-Path $PSScriptRoot "freecad_006g_user_profile_probe.py"
$Bootstrap = Join-Path $PSScriptRoot "freecad_006g_runtime_bootstrap.py"
$Capture = Join-Path $PSScriptRoot "capture_006g_targeted_inspection.py"
$Validator = Join-Path $PSScriptRoot "validate_targeted_object_inspection_evidence.py"
if ([string]::IsNullOrWhiteSpace($EvidenceRoot)) {
    $EvidenceRoot = Join-Path $RepoRoot "tests\evidence\targeted-object-inspection"
}
$RuntimeParent = [IO.Path]::GetTempPath()
$RuntimeRoot = Join-Path $RuntimeParent ("cadforge-006g-" + [Guid]::NewGuid().ToString("N"))
$StagedRoot = Join-Path $RuntimeRoot "staged\OpenCADBridge"
$UserConfig = Join-Path $RuntimeRoot "user.cfg"
$SystemConfig = Join-Path $RuntimeRoot "system.cfg"
$ProbeOutput = Join-Path $RuntimeRoot "profile-probe.json"
$StartupState = Join-Path $RuntimeRoot "startup-state.json"
$OwnedProcess = $null
$ListenerPorts = New-Object Collections.Generic.List[int]
$StartupPassed = $false
$StopPassed = $false
$InstalledParity = $false
$ListenerAfter = $false
$ProfilePresentAfter = $true
$CleanupError = $null
$InstalledRoot = $null

function Test-LoopbackListener {
    param([int]$TargetPort)
    if ($TargetPort -lt 1 -or $TargetPort -gt 65535) {
        return $false
    }
    $client = New-Object Net.Sockets.TcpClient
    try {
        $task = $client.ConnectAsync("127.0.0.1", $TargetPort)
        if (-not $task.Wait(250)) {
            return $false
        }
        return $client.Connected
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
    }
}

function ConvertTo-SafeArgument {
    param([string]$Value)
    if ([string]::IsNullOrWhiteSpace($Value) -or $Value.Contains('"') -or $Value.Contains("`r") -or $Value.Contains("`n")) {
        throw "A FreeCAD process argument is invalid."
    }
    return '"' + $Value + '"'
}

function Get-TreeDigest {
    param([string]$Root)
    $resolved = (Resolve-Path -LiteralPath $Root).Path
    $rows = Get-ChildItem -LiteralPath $resolved -Recurse -File | Sort-Object FullName | ForEach-Object {
        $relative = $_.FullName.Substring($resolved.Length).TrimStart('\').Replace('\', '/')
        $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$relative`0$hash"
    }
    $bytes = [Text.Encoding]::UTF8.GetBytes(($rows -join "`n"))
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return (($sha.ComputeHash($bytes) | ForEach-Object { $_.ToString("x2") }) -join "")
    }
    finally {
        $sha.Dispose()
    }
}

function Remove-ValidatedRuntimeRoot {
    if (-not (Test-Path -LiteralPath $RuntimeRoot)) {
        return
    }
    $resolvedParent = [IO.Path]::GetFullPath($RuntimeParent).TrimEnd('\')
    $resolvedRoot = [IO.Path]::GetFullPath($RuntimeRoot)
    if (-not $resolvedRoot.StartsWith($resolvedParent + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "Runtime cleanup target escaped the temporary directory."
    }
    if (-not ([IO.Path]::GetFileName($resolvedRoot)).StartsWith("cadforge-006g-")) {
        throw "Runtime cleanup target name is invalid."
    }
    [IO.Directory]::Delete($resolvedRoot, $true)
}

function Write-JsonFile {
    param([string]$Path, [object]$Payload)
    $json = $Payload | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($Path, $json + "`n", (New-Object Text.UTF8Encoding($false)))
}

if (-not (Test-Path -LiteralPath $FreeCadPath -PathType Leaf)) {
    throw "FreeCAD path is not a file."
}
$ResolvedFreeCadPath = (Resolve-Path -LiteralPath $FreeCadPath).Path
if ([IO.Path]::GetFileName($ResolvedFreeCadPath) -ine "FreeCAD.exe") {
    throw "FreeCAD path must identify FreeCAD.exe."
}
$FreeCadCmd = Join-Path ([IO.Path]::GetDirectoryName($ResolvedFreeCadPath)) "FreeCADCmd.exe"
if (-not (Test-Path -LiteralPath $FreeCadCmd -PathType Leaf)) {
    throw "FreeCADCmd.exe is missing beside FreeCAD.exe."
}
foreach ($required in @($Python, $BuildAddon, $ProfileProbe, $Bootstrap, $Capture, $Validator, $BundleManifest)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "A required controlled runtime input is missing."
    }
}
$BundleManifest = (Resolve-Path -LiteralPath $BundleManifest).Path
if (@(Get-Process -Name FreeCAD -ErrorAction SilentlyContinue).Count -ne 0) {
    throw "FreeCAD is already running; installed add-on replacement is unsafe."
}

New-Item -ItemType Directory -Force -Path $RuntimeRoot, $EvidenceRoot | Out-Null
New-Item -ItemType File -Force -Path $UserConfig, $SystemConfig | Out-Null

try {
    $env:CADFORGE_006G_PROFILE_PROBE = $ProbeOutput
    & $FreeCadCmd $ProfileProbe | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $ProbeOutput -PathType Leaf)) {
        throw "FreeCAD user-profile discovery failed."
    }
    Remove-Item Env:CADFORGE_006G_PROFILE_PROBE -ErrorAction SilentlyContinue
    $probe = Get-Content -LiteralPath $ProbeOutput -Raw | ConvertFrom-Json
    $UserAppData = [IO.Path]::GetFullPath([string]$probe.user_app_data)
    $ResourceRoot = [IO.Path]::GetFullPath([string]$probe.resource_root)
    $UserModRoot = Join-Path $UserAppData "Mod"
    $ResourceModRoot = Join-Path $ResourceRoot "Mod"
    $InstalledRoot = Join-Path $UserModRoot "OpenCADBridge"
    $candidateRoots = @($InstalledRoot, (Join-Path $ResourceModRoot "OpenCADBridge"))
    $duplicates = @($candidateRoots | Where-Object { Test-Path -LiteralPath $_ -PathType Container })
    $resourceAddon = Join-Path $ResourceModRoot "OpenCADBridge"
    if (Test-Path -LiteralPath $resourceAddon -PathType Container) {
        throw "A system OpenCADBridge add-on would conflict with the reviewed user installation."
    }
    if ($duplicates.Count -gt 1) {
        throw "Duplicate OpenCADBridge add-ons exist in active FreeCAD scan roots."
    }

    & $Python $BuildAddon --output $StagedRoot | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Clean OpenCADBridge staging failed."
    }
    New-Item -ItemType Directory -Force -Path $UserModRoot | Out-Null
    if (Test-Path -LiteralPath $InstalledRoot) {
        $BackupParent = Join-Path $env:LOCALAPPDATA "CADForge\backups"
        New-Item -ItemType Directory -Force -Path $BackupParent | Out-Null
        $BackupRoot = Join-Path $BackupParent ("OpenCADBridge-pre-006g-" + [DateTime]::UtcNow.ToString("yyyyMMddTHHmmssZ"))
        foreach ($scanRoot in @($UserModRoot, $ResourceModRoot)) {
            $resolvedScan = [IO.Path]::GetFullPath($scanRoot).TrimEnd('\') + '\'
            if ([IO.Path]::GetFullPath($BackupRoot).StartsWith($resolvedScan, [StringComparison]::OrdinalIgnoreCase)) {
                throw "Backup root overlaps a FreeCAD add-on scan path."
            }
        }
        Move-Item -LiteralPath $InstalledRoot -Destination $BackupRoot
    }
    Copy-Item -LiteralPath $StagedRoot -Destination $InstalledRoot -Recurse
    $InstalledParity = (Get-TreeDigest -Root $StagedRoot) -eq (Get-TreeDigest -Root $InstalledRoot)
    if (-not $InstalledParity) {
        throw "Staged and installed OpenCADBridge payloads differ."
    }

    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    }
    finally {
        $rng.Dispose()
    }
    $env:OPENCAD_BRIDGE_HOST = "127.0.0.1"
    $env:OPENCAD_BRIDGE_PORT = "0"
    $env:OPENCAD_BRIDGE_TOKEN = [Convert]::ToBase64String($bytes)
    $env:OPENCAD_BRIDGE_TIMEOUT_SECONDS = "2"
    $env:CADFORGE_006G_RUNTIME_ROOT = $RuntimeRoot
    $env:CADFORGE_FREECAD_CMD = $FreeCadCmd
    $env:CADFORGE_FREECAD_ADDON_ROOT = $UserModRoot

    $processArguments = @(
        "--user-cfg", $UserConfig,
        "--system-cfg", $SystemConfig,
        "--module-path", $UserModRoot,
        "--python-path", $UserModRoot,
        $Bootstrap
    )
    $argumentText = ($processArguments | ForEach-Object { ConvertTo-SafeArgument $_ }) -join " "
    $startInfo = New-Object Diagnostics.ProcessStartInfo
    $startInfo.FileName = $ResolvedFreeCadPath
    $startInfo.Arguments = $argumentText
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    $OwnedProcess = [Diagnostics.Process]::Start($startInfo)
    if ($null -eq $OwnedProcess) {
        throw "Owned FreeCAD process did not start."
    }

    $deadline = [DateTime]::UtcNow.AddSeconds($StartTimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline -and -not (Test-Path -LiteralPath $StartupState)) {
        if ($OwnedProcess.HasExited) {
            throw "Owned FreeCAD exited before bridge startup."
        }
        Start-Sleep -Milliseconds 100
    }
    if (-not (Test-Path -LiteralPath $StartupState)) {
        throw "Owned FreeCAD did not publish startup state before the timeout."
    }
    $startup = Get-Content -LiteralPath $StartupState -Raw | ConvertFrom-Json
    if ($startup.passed -ne $true -or $startup.active_document_before -ne $false -or $startup.active_document_after_start -ne $false) {
        throw "Owned FreeCAD startup state failed the read-only runtime contract."
    }
    $initialPort = [int]$startup.port
    $ListenerPorts.Add($initialPort)
    if (-not (Test-LoopbackListener -TargetPort $initialPort)) {
        throw "Owned OpenCADBridge listener was not reachable."
    }
    $StartupPassed = $true
    $env:OPENCAD_BRIDGE_PORT = [string]$initialPort

    $captureOutput = & $Python $Capture --runtime-root $RuntimeRoot --evidence-root $EvidenceRoot --port $initialPort --bundle-manifest $BundleManifest
    if ($LASTEXITCODE -ne 0) {
        throw "Running targeted-inspection evidence capture failed."
    }
    $captureResult = $captureOutput | Select-Object -Last 1 | ConvertFrom-Json
    if ($captureResult.passed -ne $true) {
        throw "Targeted-inspection capture result is invalid."
    }
    $restartPort = [int]$captureResult.restart_port
    $ListenerPorts.Add($restartPort)

    $shutdownRequest = Join-Path $RuntimeRoot "action-request.json"
    $shutdownResponse = Join-Path $RuntimeRoot "action-8.json"
    Write-JsonFile -Path $shutdownRequest -Payload ([ordered]@{ sequence = 8; action = "shutdown" })
    $deadline = [DateTime]::UtcNow.AddSeconds($StopTimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline -and -not (Test-Path -LiteralPath $shutdownResponse)) {
        if ($OwnedProcess.HasExited) {
            break
        }
        Start-Sleep -Milliseconds 100
    }
    if (-not (Test-Path -LiteralPath $shutdownResponse)) {
        throw "Owned FreeCAD did not publish shutdown state."
    }
    $shutdown = Get-Content -LiteralPath $shutdownResponse -Raw | ConvertFrom-Json
    if ($shutdown.passed -ne $true) {
        throw "GUI-thread bridge shutdown failed."
    }
    if (-not $OwnedProcess.WaitForExit($StopTimeoutSeconds * 1000)) {
        throw "Owned FreeCAD did not exit after shutdown."
    }
    $StopPassed = $true
}
finally {
    if ($null -ne $OwnedProcess -and -not $OwnedProcess.HasExited) {
        Stop-Process -Id $OwnedProcess.Id -Force -ErrorAction SilentlyContinue
        $OwnedProcess.WaitForExit(5000) | Out-Null
    }
    foreach ($port in $ListenerPorts) {
        if (Test-LoopbackListener -TargetPort $port) {
            $ListenerAfter = $true
        }
    }
    foreach ($name in @(
        "OPENCAD_BRIDGE_TOKEN",
        "OPENCAD_BRIDGE_HOST",
        "OPENCAD_BRIDGE_PORT",
        "OPENCAD_BRIDGE_TIMEOUT_SECONDS",
        "CADFORGE_006G_RUNTIME_ROOT",
        "CADFORGE_006G_PROFILE_PROBE",
        "CADFORGE_FREECAD_CMD",
        "CADFORGE_FREECAD_ADDON_ROOT"
    )) {
        Remove-Item "Env:$name" -ErrorAction SilentlyContinue
    }
    try {
        Remove-ValidatedRuntimeRoot
        $ProfilePresentAfter = Test-Path -LiteralPath $RuntimeRoot
    }
    catch {
        $CleanupError = "temporary_profile_cleanup_failed"
    }
    $FreeCadRunningAfter = $null -ne $OwnedProcess -and -not $OwnedProcess.HasExited
    $cleanup = [ordered]@{
        schema = "cadforge.006g-cleanup/0.1"
        passed = $StartupPassed -and $StopPassed -and -not $ListenerAfter -and -not $FreeCadRunningAfter -and -not $ProfilePresentAfter -and $InstalledParity -and $null -eq $CleanupError
        listener_after = $ListenerAfter
        freecad_running_after = $FreeCadRunningAfter
        controller_running_after = $false
        temporary_profile_present_after = $ProfilePresentAfter
        token_persisted = $false
        installed_parity = $InstalledParity
    }
    $CleanupPath = Join-Path $EvidenceRoot "cleanup.json"
    Write-JsonFile -Path $CleanupPath -Payload $cleanup
    $ManifestPath = Join-Path $EvidenceRoot "manifest.json"
    if (Test-Path -LiteralPath $ManifestPath -PathType Leaf) {
        $manifest = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
        foreach ($entry in $manifest.artifacts) {
            if ($entry.name -eq "cleanup" -and $cleanup.passed) {
                $entry.status = "passed"
            }
        }
        Write-JsonFile -Path $ManifestPath -Payload $manifest
    }
}

$finalCleanup = Get-Content -LiteralPath (Join-Path $EvidenceRoot "cleanup.json") -Raw | ConvertFrom-Json
if ($finalCleanup.passed -ne $true) {
    throw "Autonomous runtime cleanup proof failed."
}
& $Python $Validator --root $EvidenceRoot
if ($LASTEXITCODE -ne 0) {
    throw "Strict targeted-inspection evidence validation failed."
}
