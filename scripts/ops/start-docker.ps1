[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$NoBuild,
    [ValidateRange(15, 600)]
    [int]$WaitSeconds = 180
)

$ErrorActionPreference = "Stop"
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\.."))
Set-Location -LiteralPath $projectRoot

function Read-DotEnvValue {
    param(
        [string]$Key,
        [string]$Default
    )

    $environmentValue = [Environment]::GetEnvironmentVariable($Key)
    if (-not [string]::IsNullOrWhiteSpace($environmentValue)) {
        return $environmentValue.Trim()
    }

    $envPath = Join-Path $projectRoot ".env"
    if (Test-Path -LiteralPath $envPath) {
        foreach ($line in [IO.File]::ReadAllLines($envPath, [Text.Encoding]::UTF8)) {
            if ($line -match "^\s*([^#][^=]*)=(.*)$") {
                $name = $Matches[1].Trim()
                if ($name -eq $Key) {
                    $value = $Matches[2].Trim()
                    if (
                        $value.Length -ge 2 -and
                        (($value.StartsWith('"') -and $value.EndsWith('"')) -or
                         ($value.StartsWith("'") -and $value.EndsWith("'")))
                    ) {
                        $value = $value.Substring(1, $value.Length - 2)
                    }
                    if (-not [string]::IsNullOrWhiteSpace($value)) {
                        return $value
                    }
                }
            }
        }
    }
    return $Default
}

function ConvertTo-ProcessArgument {
    param([string]$Value)

    if ($null -eq $Value) {
        return '""'
    }
    if ($Value -notmatch '[\s"]') {
        return $Value
    }
    return '"' + ($Value -replace '"', '\"') + '"'
}

function Invoke-DockerCapture {
    param(
        [string]$DockerExe,
        [string[]]$Arguments
    )

    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $DockerExe
    $startInfo.Arguments = ($Arguments | ForEach-Object { ConvertTo-ProcessArgument $_ }) -join " "
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true

    $process = New-Object System.Diagnostics.Process
    $process.StartInfo = $startInfo
    if (-not $process.Start()) {
        return 1
    }

    $stdoutTask = $process.StandardOutput.ReadToEndAsync()
    $stderrTask = $process.StandardError.ReadToEndAsync()
    $process.WaitForExit()
    $exitCode = $process.ExitCode
    [void]$stdoutTask.Result
    [void]$stderrTask.Result
    $process.Dispose()
    return $exitCode
}

function Invoke-DockerPassthrough {
    param(
        [string]$DockerExe,
        [string[]]$Arguments
    )

    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $DockerExe
    $startInfo.Arguments = ($Arguments | ForEach-Object { ConvertTo-ProcessArgument $_ }) -join " "
    $startInfo.UseShellExecute = $false

    $process = [System.Diagnostics.Process]::Start($startInfo)
    $process.WaitForExit()
    $exitCode = $process.ExitCode
    $process.Dispose()
    return $exitCode
}

function Test-DockerDaemon {
    param([string]$DockerExe)

    return ((Invoke-DockerCapture -DockerExe $DockerExe -Arguments @("info")) -eq 0)
}

function Wait-DockerDaemon {
    param(
        [string]$DockerExe,
        [int]$Seconds
    )

    $deadline = (Get-Date).AddSeconds($Seconds)
    do {
        if (Test-DockerDaemon -DockerExe $DockerExe) {
            return $true
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    return $false
}

$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
if (-not $dockerCommand) {
    Write-Host "[ERROR] Docker was not found." -ForegroundColor Red
    Write-Host "Install and start Docker Desktop, then run this launcher again."
    Write-Host "Manual Python setup: README.md -> local development"
    exit 1
}

$dockerExe = if ($dockerCommand.Source) { $dockerCommand.Source } else { "docker" }

if (-not (Wait-DockerDaemon -DockerExe $dockerExe -Seconds 1)) {
    $dockerDesktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (Test-Path -LiteralPath $dockerDesktop) {
        Write-Host "[1/4] Docker Desktop is not running. Starting it..."
        Start-Process -FilePath $dockerDesktop -WindowStyle Hidden
        if (-not (Wait-DockerDaemon -DockerExe $dockerExe -Seconds 90)) {
            Write-Host "[ERROR] Docker Desktop did not become ready within 90 seconds." -ForegroundColor Red
            Write-Host "Open Docker Desktop manually, wait for Engine running, then retry."
            exit 1
        }
    } else {
        Write-Host "[ERROR] Docker Desktop is not running and could not be started automatically." -ForegroundColor Red
        Write-Host "Open Docker Desktop, wait for Engine running, then retry."
        exit 1
    }
}

$composeVersionExit = Invoke-DockerCapture -DockerExe $dockerExe -Arguments @("compose", "version")
if ($composeVersionExit -ne 0) {
    Write-Host "[ERROR] Docker Compose v2 is required." -ForegroundColor Red
    exit 1
}

$portText = Read-DotEnvValue -Key "MFDET_PORT" -Default "5000"
$port = 0
if (-not [int]::TryParse($portText, [ref]$port) -or $port -lt 1 -or $port -gt 65535) {
    Write-Host "[ERROR] MFDET_PORT must be an integer between 1 and 65535. Current value: $portText" -ForegroundColor Red
    exit 1
}

$baseUrl = "http://127.0.0.1:$port"
$healthUrl = "$baseUrl/api/health"
$agentUrl = "$baseUrl/api/agent/status"

Write-Host "[2/4] Starting MFDet with Docker Compose..."
$composeArgs = @("compose", "up", "-d")
if (-not $NoBuild) {
    $composeArgs += "--build"
}
$composeExit = Invoke-DockerPassthrough -DockerExe $dockerExe -Arguments $composeArgs
if ($composeExit -ne 0) {
    Write-Host "[ERROR] Docker Compose failed to build or start MFDet." -ForegroundColor Red
    exit $composeExit
}

Write-Host "[3/4] Waiting for health check: $healthUrl"
$deadline = (Get-Date).AddSeconds($WaitSeconds)
$ready = $false
$lastHealthMessage = "service did not respond yet"

while ((Get-Date) -lt $deadline) {
    try {
        $health = Invoke-RestMethod -Uri $healthUrl -Method Get -TimeoutSec 3
        if ($health.status -eq "ok" -and $health.frontend_built -eq $true) {
            $ready = $true
            break
        }
        if ($health.status -eq "ok" -and $health.frontend_built -ne $true) {
            $lastHealthMessage = "API is healthy, but the frontend build is missing"
        } else {
            $lastHealthMessage = "health response: $($health | ConvertTo-Json -Compress)"
        }
    } catch {
        $lastHealthMessage = $_.Exception.Message
    }
    Start-Sleep -Seconds 2
}

if (-not $ready) {
    Write-Host "[ERROR] MFDet did not become ready within $WaitSeconds seconds." -ForegroundColor Red
    Write-Host "Last health result: $lastHealthMessage"
    Write-Host ""
    Write-Host "Container status:"
    [void](Invoke-DockerPassthrough -DockerExe $dockerExe -Arguments @("compose", "ps", "-a"))
    Write-Host ""
    Write-Host "Recent logs:"
    [void](Invoke-DockerPassthrough -DockerExe $dockerExe -Arguments @("compose", "logs", "--tail", "80", "mfdet-inspection-workbench"))
    exit 1
}

$agentReady = $false
try {
    $agent = Invoke-RestMethod -Uri $agentUrl -Method Get -TimeoutSec 5
    $agentReady = ($agent.success -eq $true)
} catch {
    $agentReady = $false
}

if (-not $NoBrowser) {
    Start-Process $baseUrl
}

Write-Host "[4/4] MFDet is ready."
Write-Host "  Workbench: $baseUrl"
Write-Host "  Health:    $healthUrl"
Write-Host "  Agent API: $agentUrl"
if ($agentReady) {
    Write-Host "  Agent:     ready"
} else {
    Write-Host "  Agent:     API responded, but status check did not return success" -ForegroundColor Yellow
}
Write-Host "  Stop:      docker compose down"
exit 0
