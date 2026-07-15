[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "dev-env.ps1") -Quiet

function Invoke-TextCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,
        [Parameter(Mandatory = $true)]
        [string[]]$ArgumentList
    )

    try {
        $output = & $FilePath @ArgumentList 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $output) {
            return $null
        }

        return (($output | Select-Object -First 1).ToString().Trim())
    }
    catch {
        return $null
    }
}

function Find-FreeCadCmd {
    $commandNames = @("FreeCADCmd.exe", "FreeCADCmd", "freecadcmd.exe", "freecadcmd")

    foreach ($commandName in $commandNames) {
        $command = Get-Command $commandName -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command -and $command.Source) {
            return $command.Source
        }
    }

    if ($env:OPENCAD_SKIP_FREECAD_REGISTRY_DISCOVERY -ne "1") {
        $registryPaths = @(
            "HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*",
            "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*"
        )

        foreach ($registryPath in $registryPaths) {
            $freeCadEntries = Get-ItemProperty $registryPath -ErrorAction SilentlyContinue |
                Where-Object { $_.DisplayName -like "*FreeCAD*" }

            foreach ($entry in $freeCadEntries) {
                foreach ($candidate in @($entry.DisplayIcon, $entry.InstallLocation, $entry.UninstallString)) {
                    $freeCadCmd = Resolve-FreeCadCmdCandidate -Candidate $candidate
                    if ($freeCadCmd) {
                        return $freeCadCmd
                    }
                }
            }
        }
    }

    $roots = @(
        $env:ProgramFiles,
        [Environment]::GetEnvironmentVariable("ProgramFiles(x86)"),
        $env:LOCALAPPDATA
    ) | Where-Object { $_ }

    foreach ($root in $roots) {
        $candidateRoots = Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like "FreeCAD*" }

        foreach ($candidateRoot in $candidateRoots) {
            $candidate = Join-Path $candidateRoot.FullName "bin\FreeCADCmd.exe"
            if (Test-Path -LiteralPath $candidate) {
                return $candidate
            }
        }
    }

    return $null
}

function Resolve-FreeCadCmdCandidate {
    param(
        [AllowNull()]
        [object]$Candidate
    )

    if ($null -eq $Candidate) {
        return $null
    }

    $candidateText = $Candidate.ToString().Trim()
    if (-not $candidateText) {
        return $null
    }

    if ($candidateText.StartsWith('"')) {
        $parts = $candidateText -split '"'
        if ($parts.Count -ge 2) {
            $candidateText = $parts[1]
        }
    }
    else {
        $candidateText = ($candidateText -split ",")[0].Trim()
    }

    if (-not $candidateText) {
        return $null
    }

    if (Test-Path -LiteralPath $candidateText -PathType Container) {
        foreach ($relativePath in @("bin\FreeCADCmd.exe", "FreeCADCmd.exe")) {
            $freeCadCmd = Join-Path $candidateText $relativePath
            if (Test-Path -LiteralPath $freeCadCmd -PathType Leaf) {
                return $freeCadCmd
            }
        }
        return $null
    }

    if (-not (Test-Path -LiteralPath $candidateText -PathType Leaf)) {
        return $null
    }

    $fileName = [System.IO.Path]::GetFileName($candidateText)
    if ($fileName -ieq "FreeCADCmd.exe") {
        return $candidateText
    }

    $directory = Split-Path -Parent $candidateText
    if (-not $directory) {
        return $null
    }

    if ($fileName -ieq "FreeCAD.exe") {
        $freeCadCmd = Join-Path $directory "FreeCADCmd.exe"
        if (Test-Path -LiteralPath $freeCadCmd -PathType Leaf) {
            return $freeCadCmd
        }
    }

    if ($fileName -like "*Uninstall-FreeCAD*") {
        $freeCadCmd = Join-Path (Split-Path -Parent $directory) "bin\FreeCADCmd.exe"
        if (Test-Path -LiteralPath $freeCadCmd -PathType Leaf) {
            return $freeCadCmd
        }
    }

    return $null
}

function Get-ProbeTimeoutSeconds {
    $defaultTimeoutSeconds = 5
    if (-not $env:OPENCAD_FREECAD_PROBE_TIMEOUT_SECONDS) {
        return $defaultTimeoutSeconds
    }

    $parsedTimeoutSeconds = 0
    if ([int]::TryParse($env:OPENCAD_FREECAD_PROBE_TIMEOUT_SECONDS, [ref]$parsedTimeoutSeconds) -and $parsedTimeoutSeconds -gt 0) {
        return $parsedTimeoutSeconds
    }

    return $defaultTimeoutSeconds
}

$FreeCadMetadataPlaceholderValues = @(
    "unknown",
    "none",
    "null",
    "n/a",
    "na",
    "-",
    "not available"
)
$FreeCadMetadataVersionPattern = '^\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9_.]+)?$'

function Test-FreeCadVersionString {
    param(
        [Parameter(Mandatory = $true, ValueFromPipeline = $true)]
        [AllowNull()]
        [object]$Value
    )

    if ($null -eq $Value -or -not ($Value -is [string])) {
        return $false
    }

    $cleaned = $Value.Trim()
    if (-not $cleaned) {
        return $false
    }

    if ($FreeCadMetadataPlaceholderValues -contains $cleaned.ToLowerInvariant()) {
        return $false
    }

    return [regex]::IsMatch($cleaned, $FreeCadMetadataVersionPattern)
}

function Test-FreeCadMetadataObject {
    param(
        [Parameter(Mandatory = $true)]
        [AllowNull()]
        [object]$Metadata
    )

    if ($null -eq $Metadata -or $Metadata -isnot [pscustomobject]) {
        return $false
    }

    $expectedProperties = @("freecad_version", "freecad_python_version", "occt_version")
    $propertyNames = @($Metadata.PSObject.Properties.Name)
    if ($propertyNames.Count -ne $expectedProperties.Count) {
        return $false
    }

    foreach ($expectedProperty in $expectedProperties) {
        if ($propertyNames -notcontains $expectedProperty) {
            return $false
        }
    }

    return $true
}

function ConvertTo-ValidatedFreeCadMetadata {
    param(
        [Parameter(Mandatory = $true)]
        [AllowNull()]
        [object]$Metadata,
        [Parameter(Mandatory = $true)]
        [string]$FreeCadCmdPath
    )

    if (-not (Test-Path -LiteralPath $FreeCadCmdPath -PathType Leaf)) {
        return $null
    }

    if (-not (Test-FreeCadMetadataObject -Metadata $Metadata)) {
        return $null
    }

    if (-not (Test-FreeCadVersionString -Value $Metadata.freecad_version)) {
        return $null
    }
    if (-not (Test-FreeCadVersionString -Value $Metadata.freecad_python_version)) {
        return $null
    }
    if (-not (Test-FreeCadVersionString -Value $Metadata.occt_version)) {
        return $null
    }

    return [pscustomobject]@{
        freecad_version = $Metadata.freecad_version.Trim()
        freecad_python_version = $Metadata.freecad_python_version.Trim()
        occt_version = $Metadata.occt_version.Trim()
    }
}

function Get-FreeCadMetadata {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FreeCadCmdPath
    )

    $probePath = Join-Path $env:TEMP ("opencad-freecad-diagnose-{0}.py" -f $PID)
    $timeoutSeconds = Get-ProbeTimeoutSeconds
    $process = $null
    $stdoutTask = $null
    $stderrTask = $null
    $probe = @'
import json
import platform

metadata = {
    "freecad_version": None,
    "freecad_python_version": platform.python_version(),
    "occt_version": None,
}

try:
    import FreeCAD  # type: ignore

    version = FreeCAD.Version()
    if isinstance(version, (list, tuple)):
        metadata["freecad_version"] = ".".join(str(part) for part in version[:3])
    else:
        metadata["freecad_version"] = str(version)
except Exception:
    pass

try:
    import Part  # type: ignore

    metadata["occt_version"] = getattr(Part, "OCC_VERSION", None)
except Exception:
    pass

print(json.dumps(metadata, sort_keys=True))
'@

    try {
        Set-Content -LiteralPath $probePath -Value $probe -Encoding UTF8

        $startInfo = New-Object System.Diagnostics.ProcessStartInfo
        $startInfo.FileName = $FreeCadCmdPath
        $startInfo.Arguments = '"' + $probePath + '"'
        $startInfo.UseShellExecute = $false
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true
        $process = New-Object System.Diagnostics.Process
        $process.StartInfo = $startInfo

        [void]$process.Start()
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($timeoutSeconds * 1000)) {
            try {
                $process.Kill($true)
            }
            catch {
                try {
                    $process.Kill()
                }
                catch {
                }
            }
            [void]$process.WaitForExit(1000)
            return [pscustomobject]@{
                status = "timeout"
                metadata = $null
            }
        }

        $raw = $stdoutTask.GetAwaiter().GetResult()
        [void]$stderrTask.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 0 -or -not $raw) {
            return [pscustomobject]@{
                status = "probe_failed"
                metadata = $null
            }
        }

        $jsonLine = $raw -split "`r?`n" | Where-Object { $_ -match "^\{" } | Select-Object -Last 1
        if (-not $jsonLine) {
            return [pscustomobject]@{
                status = "invalid_output"
                metadata = $null
            }
        }

        try {
            $metadata = $jsonLine | ConvertFrom-Json -ErrorAction Stop
        }
        catch {
            return [pscustomobject]@{
                status = "invalid_output"
                metadata = $null
            }
        }

        $validatedMetadata = ConvertTo-ValidatedFreeCadMetadata -Metadata $metadata -FreeCadCmdPath $FreeCadCmdPath
        if ($null -eq $validatedMetadata) {
            return [pscustomobject]@{
                status = "invalid_metadata"
                metadata = $null
            }
        }

        return [pscustomobject]@{
            status = "success"
            metadata = $validatedMetadata
        }
    }
    catch {
        return [pscustomobject]@{
            status = "probe_failed"
            metadata = $null
        }
    }
    finally {
        if ($process) {
            $process.Dispose()
        }
        Remove-Item -LiteralPath $probePath -Force -ErrorAction SilentlyContinue
    }
}

$pythonVersion = Invoke-TextCommand -FilePath "uv" -ArgumentList @(
    "run",
    "python",
    "-c",
    "import platform; print(platform.python_version())"
)

$mcpVersion = Invoke-TextCommand -FilePath "uv" -ArgumentList @(
    "run",
    "python",
    "-c",
    "from importlib.metadata import version; print(version('mcp'))"
)

$freeCadPath = Find-FreeCadCmd
$freeCadMetadata = $null
$freeCadProbeStatus = "not_found"
if ($freeCadPath) {
    $freeCadProbe = Get-FreeCadMetadata -FreeCadCmdPath $freeCadPath
    $freeCadProbeStatus = $freeCadProbe.status
    $freeCadMetadata = $freeCadProbe.metadata
}
$freeCadDetected = [bool]($freeCadPath -and $freeCadProbeStatus -eq "success" -and $freeCadMetadata)

$result = [ordered]@{
    project_root = $RepoRoot
    python_version = $pythonVersion
    mcp_version = $mcpVersion
    os = "Windows"
    freecad_candidate_found = [bool]$freeCadPath
    freecad_detected = $freeCadDetected
    freecad_probe_status = $freeCadProbeStatus
    freecad_path = $freeCadPath
    freecad_version = if ($freeCadMetadata) { $freeCadMetadata.freecad_version } else { $null }
    freecad_python_version = if ($freeCadMetadata) { $freeCadMetadata.freecad_python_version } else { $null }
    occt_version = if ($freeCadMetadata) { $freeCadMetadata.occt_version } else { $null }
}

$result | ConvertTo-Json -Depth 5
