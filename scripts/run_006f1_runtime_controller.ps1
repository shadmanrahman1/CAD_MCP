[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$FreeCadPath,
    [string]$BundleManifest = "",
    [string]$EvidenceOutput = "",
    [string]$CleanupEvidenceOutput = "",
    [int]$StartTimeoutSeconds = 120,
    [int]$StopTimeoutSeconds = 30
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$BuildAddon = Join-Path $PSScriptRoot "build_freecad_addon.py"
$Bootstrap = Join-Path $PSScriptRoot "freecad_006f1_runtime_bootstrap.py"
$Capture = Join-Path $PSScriptRoot "capture_006f1_bridge_running.py"
$EvidenceRoot = Join-Path $RepoRoot "tests\evidence\setup-doctor"
if ([string]::IsNullOrWhiteSpace($EvidenceOutput)) {
    $EvidenceOutput = Join-Path $EvidenceRoot "bridge-running.json"
}
if ([string]::IsNullOrWhiteSpace($CleanupEvidenceOutput)) {
    $CleanupEvidenceOutput = Join-Path $EvidenceRoot "cleanup.json"
}
$RuntimeParent = [IO.Path]::GetTempPath()
$RuntimeRoot = Join-Path $RuntimeParent ("cadforge-006f1-" + [Guid]::NewGuid().ToString("N"))
$ProfileRoot = Join-Path $RuntimeRoot "profile"
$ModRoot = Join-Path $ProfileRoot "Mod"
$AddonRoot = Join-Path $ModRoot "OpenCADBridge"
$UserConfig = Join-Path $RuntimeRoot "user.cfg"
$SystemConfig = Join-Path $RuntimeRoot "system.cfg"
$StartupState = Join-Path $RuntimeRoot "startup-state.json"
$StoppedState = Join-Path $RuntimeRoot "stopped-state.json"
$StopRequest = Join-Path $RuntimeRoot "stop.request"
$OwnedProcess = $null
$ListenerPort = $null
$StartupPassed = $false
$StopPassed = $false
$ListenerAfter = $false
$ProfilePresentAfter = $true
$CleanupError = $null
$PreexistingFreeCadCount = @(Get-Process -Name FreeCAD -ErrorAction SilentlyContinue).Count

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

function Remove-ValidatedRuntimeRoot {
    if (-not (Test-Path -LiteralPath $RuntimeRoot)) {
        return
    }
    $resolvedParent = [IO.Path]::GetFullPath($RuntimeParent).TrimEnd('\')
    $resolvedRoot = [IO.Path]::GetFullPath($RuntimeRoot)
    if (-not $resolvedRoot.StartsWith($resolvedParent + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "Runtime cleanup target escaped the temporary directory."
    }
    if (-not ([IO.Path]::GetFileName($resolvedRoot)).StartsWith("cadforge-006f1-")) {
        throw "Runtime cleanup target name is invalid."
    }
    [IO.Directory]::Delete($resolvedRoot, $true)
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
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Project Python environment is missing."
}
if ([string]::IsNullOrWhiteSpace($BundleManifest)) {
    $BundleManifest = Join-Path $RepoRoot "release\cadforge-alpha-0.7.1\manifest.json"
}
if (-not (Test-Path -LiteralPath $BundleManifest -PathType Leaf)) {
    throw "Alpha-bundle manifest is missing."
}
$BundleManifest = (Resolve-Path -LiteralPath $BundleManifest).Path

New-Item -ItemType Directory -Force -Path $ModRoot, (Split-Path $EvidenceOutput -Parent), (Split-Path $CleanupEvidenceOutput -Parent) | Out-Null
New-Item -ItemType File -Force -Path $UserConfig, $SystemConfig | Out-Null

try {
    & $Python $BuildAddon --output $AddonRoot | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Disposable OpenCADBridge staging failed."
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
    $env:CADFORGE_006F1_RUNTIME_ROOT = $RuntimeRoot
    $env:CADFORGE_FREECAD_CMD = $FreeCadCmd
    $env:CADFORGE_FREECAD_ADDON_ROOT = $ModRoot

    $processArguments = @(
        "--user-cfg", $UserConfig,
        "--system-cfg", $SystemConfig,
        "--module-path", $ModRoot,
        "--python-path", $ModRoot,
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
    $ListenerPort = [int]$startup.port
    if (-not (Test-LoopbackListener -TargetPort $ListenerPort)) {
        throw "Owned OpenCADBridge listener was not reachable."
    }
    $StartupPassed = $true
    $env:OPENCAD_BRIDGE_PORT = [string]$ListenerPort

    & $Python $Capture --manifest $BundleManifest --output $EvidenceOutput
    if ($LASTEXITCODE -ne 0) {
        throw "Running bridge evidence capture failed."
    }

    New-Item -ItemType File -Force -Path $StopRequest | Out-Null
    $deadline = [DateTime]::UtcNow.AddSeconds($StopTimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline -and -not (Test-Path -LiteralPath $StoppedState)) {
        if ($OwnedProcess.HasExited) {
            break
        }
        Start-Sleep -Milliseconds 100
    }
    if (-not (Test-Path -LiteralPath $StoppedState)) {
        throw "Owned FreeCAD did not publish stopped state before the timeout."
    }
    $stopped = Get-Content -LiteralPath $StoppedState -Raw | ConvertFrom-Json
    if ($stopped.passed -ne $true -or $stopped.active_document_after_stop -ne $false) {
        throw "Owned FreeCAD stop state failed the read-only runtime contract."
    }
    if (-not $OwnedProcess.WaitForExit($StopTimeoutSeconds * 1000)) {
        throw "Owned FreeCAD did not exit after the GUI-thread stop request."
    }
    $StopPassed = $true
}
finally {
    if ($null -ne $OwnedProcess -and -not $OwnedProcess.HasExited) {
        Stop-Process -Id $OwnedProcess.Id -Force -ErrorAction SilentlyContinue
        $OwnedProcess.WaitForExit(5000) | Out-Null
    }
    if ($null -ne $ListenerPort) {
        $ListenerAfter = Test-LoopbackListener -TargetPort $ListenerPort
    }
    Remove-Item Env:OPENCAD_BRIDGE_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:OPENCAD_BRIDGE_HOST -ErrorAction SilentlyContinue
    Remove-Item Env:OPENCAD_BRIDGE_PORT -ErrorAction SilentlyContinue
    Remove-Item Env:OPENCAD_BRIDGE_TIMEOUT_SECONDS -ErrorAction SilentlyContinue
    Remove-Item Env:CADFORGE_006F1_RUNTIME_ROOT -ErrorAction SilentlyContinue
    Remove-Item Env:CADFORGE_FREECAD_CMD -ErrorAction SilentlyContinue
    Remove-Item Env:CADFORGE_FREECAD_ADDON_ROOT -ErrorAction SilentlyContinue
    try {
        Remove-ValidatedRuntimeRoot
        $ProfilePresentAfter = Test-Path -LiteralPath $RuntimeRoot
    }
    catch {
        $CleanupError = "temporary_profile_cleanup_failed"
    }
    $FreeCadRunningAfter = $null -ne $OwnedProcess -and -not $OwnedProcess.HasExited
    $cleanup = [ordered]@{
        schema = "cadforge.006f1-cleanup/0.1"
        passed = $StartupPassed -and $StopPassed -and -not $ListenerAfter -and -not $FreeCadRunningAfter -and -not $ProfilePresentAfter -and $null -eq $CleanupError
        listener_after = $ListenerAfter
        freecad_running_after = $FreeCadRunningAfter
        controller_running_after = $false
        preexisting_freecad_count = $PreexistingFreeCadCount
        preexisting_processes_targeted = $false
        temporary_profile_present_after = $ProfilePresentAfter
        token_persisted = $false
        error = $CleanupError
    }
    $cleanupJson = $cleanup | ConvertTo-Json
    [IO.File]::WriteAllText($CleanupEvidenceOutput, $cleanupJson + "`n", (New-Object Text.UTF8Encoding($false)))
}

$finalCleanup = Get-Content -LiteralPath $CleanupEvidenceOutput -Raw | ConvertFrom-Json
if ($finalCleanup.passed -ne $true) {
    throw "Autonomous runtime cleanup proof failed."
}
