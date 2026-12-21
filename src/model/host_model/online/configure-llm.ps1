param(
    [ValidateSet("openai", "mimo", "dashscope")]
    [string]$Provider
)

$ErrorActionPreference = "Continue"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "../../../../")).Path
Set-Location -LiteralPath $projectRoot

function Set-EnvValue {
    param(
        [string]$Path,
        [string]$Key,
        [string]$Value
    )
    $lines = @(Get-Content -LiteralPath $Path -Encoding UTF8)
    $pattern = "^\s*" + [Regex]::Escape($Key) + "\s*="
    $updated = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match $pattern) {
            $lines[$i] = "$Key=$Value"
            $updated = $true
            break
        }
    }
    if (-not $updated) {
        $lines += "$Key=$Value"
    }
    [IO.File]::WriteAllText(
        $Path,
        ($lines -join "`n") + "`n",
        [Text.UTF8Encoding]::new($false)
    )
}

if (-not (Test-Path -LiteralPath ".env")) {
    Copy-Item -LiteralPath ".env.example" -Destination ".env"
    Write-Host "Created .env from .env.example"
}

if (-not $Provider) {
    Write-Host ""
    Write-Host "Select the model API to configure:"
    Write-Host "  1. Codex / OpenAI API key"
    Write-Host "  2. MiMo (Python orchestrator)"
    Write-Host "  3. DashScope / Qwen (Python orchestrator)"
    $choice = Read-Host "Enter 1, 2, or 3"
    switch ($choice) {
        "1" { $Provider = "openai" }
        "2" { $Provider = "mimo" }
        "3" { $Provider = "dashscope" }
        default {
            Write-Host "Invalid selection." -ForegroundColor Red
            exit 1
        }
    }
}

$label = switch ($Provider) {
    "openai" { "OpenAI / Codex API Key" }
    "mimo" { "MiMo API Key" }
    "dashscope" { "DashScope API Key" }
}
$secureKey = Read-Host "$label (hidden)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
try {
    $plainKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}

if ([string]::IsNullOrWhiteSpace($plainKey)) {
    Write-Host "Key cannot be empty." -ForegroundColor Red
    exit 1
}

$restartTarget = ""
try {
    switch ($Provider) {
        "openai" {
            Set-EnvValue -Path ".env" -Key "OPENAI_API_KEY" -Value $plainKey
            $codexHome = Join-Path $projectRoot "src\gateway\codex-gateway\runtime\home\.codex"
            New-Item -ItemType Directory -Path $codexHome -Force | Out-Null
            $configPath = Join-Path $codexHome "config.toml"
            if (-not (Test-Path -LiteralPath $configPath)) {
                Copy-Item `
                    -LiteralPath (Join-Path $PSScriptRoot "codex-config.openai.template.toml") `
                    -Destination $configPath
                Write-Host "Created $configPath"
            } else {
                Write-Host "Existing Codex config.toml kept: $configPath"
            }
            $restartTarget = "codex-gateway"
        }
        "mimo" {
            Set-EnvValue -Path ".env" -Key "LLM_PROVIDER" -Value "mimo"
            Set-EnvValue -Path ".env" -Key "MIMO_API_KEY" -Value $plainKey
            $restartTarget = "mfdet-inspection-workbench"
        }
        "dashscope" {
            Set-EnvValue -Path ".env" -Key "LLM_PROVIDER" -Value "dashscope"
            Set-EnvValue -Path ".env" -Key "DASHSCOPE_API_KEY" -Value $plainKey
            $restartTarget = "mfdet-inspection-workbench"
        }
    }
} finally {
    $plainKey = $null
    $secureKey = $null
}

Write-Host "$label saved to .env (value hidden)." -ForegroundColor Green

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Docker not found; configuration will take effect on next start."
    exit 0
}

docker info 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker is not running; configuration will take effect on next start."
    exit 0
}

if ($restartTarget -eq "codex-gateway") {
    $containers = @(docker ps -a --format "{{.Names}}" 2>$null)
    if ($containers -contains "mfdet-codex-gateway") {
        Write-Host "Recreating codex-gateway with the new key..."
        docker compose -f compose.yaml -f src/gateway/codex-gateway/compose.mfdet.yaml --profile codex up -d --force-recreate codex-gateway
        exit $LASTEXITCODE
    }
} else {
    $containers = @(docker ps -a --format "{{.Names}}" 2>$null)
    if ($containers -contains "mfdet-inspection-workbench") {
        Write-Host "Recreating mfdet-inspection-workbench with the new key..."
        docker compose up -d --force-recreate mfdet-inspection-workbench
        exit $LASTEXITCODE
    }
}

Write-Host "Container is not running; configuration will take effect on next start."
