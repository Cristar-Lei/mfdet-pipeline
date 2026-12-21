$ErrorActionPreference = "Continue"
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\.."))
Set-Location -LiteralPath $projectRoot

$wheelDir = Join-Path $projectRoot "wheels"
New-Item -ItemType Directory -Path $wheelDir -Force | Out-Null

$wheels = @(
    @{
        Name = "torch-2.6.0+cpu-cp311-cp311-linux_x86_64.whl"
        Url = "https://mirrors.aliyun.com/pytorch-wheels/cpu/torch-2.6.0%2Bcpu-cp311-cp311-linux_x86_64.whl"
        MinBytes = 160MB
    },
    @{
        Name = "torchvision-0.21.0+cpu-cp311-cp311-linux_x86_64.whl"
        Url = "https://mirrors.aliyun.com/pytorch-wheels/cpu/torchvision-0.21.0%2Bcpu-cp311-cp311-linux_x86_64.whl"
        MinBytes = 1MB
    }
)

if (-not (Get-Command curl.exe -ErrorAction SilentlyContinue)) {
    Write-Host "curl.exe was not found. Download the two wheel URLs with a browser." -ForegroundColor Red
    exit 1
}

foreach ($wheel in $wheels) {
    $destination = Join-Path $wheelDir $wheel.Name
    if ((Test-Path -LiteralPath $destination) -and (Get-Item -LiteralPath $destination).Length -ge $wheel.MinBytes) {
        Write-Host "Already downloaded: $($wheel.Name)" -ForegroundColor Green
        continue
    }

    Write-Host "Downloading $($wheel.Name) ..."
    & curl.exe -L --fail --retry 10 --retry-delay 3 --connect-timeout 30 -C - -o $destination $wheel.Url
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Download failed. Run this script again to resume: $($wheel.Name)" -ForegroundColor Red
        exit $LASTEXITCODE
    }
}

Write-Host "PyTorch wheels are ready in $wheelDir" -ForegroundColor Green
