# build-installer.ps1
# Builds the full Atlas AI Windows installer (Atlas-Setup.exe).
#
# Usage (from repo root):
#   .\scripts\build-installer.ps1
#
# What it does:
#   1. Builds the React frontend (npm run build)
#   2. Builds atlas-service.exe via PyInstaller (--clean)
#   3. Compiles the NSIS installer script -> installer\Atlas-Setup.exe
#
# Requirements:
#   - .venv in repo root with all Python deps
#   - Node 18+ and npm
#   - NSIS 3.x installed at default location
#   - vendor\aria2\aria2c.exe present

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  Atlas AI Installer Build" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""

# ---- Step 1: Frontend ----
Write-Host "[1/3] Building React frontend..." -ForegroundColor Yellow
Push-Location "$root\apps\web"
try {
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }
    Write-Host "      Frontend built." -ForegroundColor Green
} finally {
    Pop-Location
}

# ---- Step 2: PyInstaller ----
Write-Host ""
Write-Host "[2/3] Building atlas-service.exe (PyInstaller)..." -ForegroundColor Yellow
Push-Location $root
try {
    # Kill any running instance so the exe can be overwritten
    Stop-Process -Name "atlas-service" -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1

    & "$root\.venv\Scripts\pyinstaller" `
        "$root\scripts\atlas-service.spec" `
        --distpath "$root\dist" `
        --workpath "$root\build\pyinstaller" `
        --clean
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
    $exeSize = [math]::Round((Get-Item "$root\dist\atlas-service.exe").Length / 1MB, 1)
    Write-Host "      atlas-service.exe built ($exeSize MB)." -ForegroundColor Green
} finally {
    Pop-Location
}

# ---- Step 3: NSIS ----
Write-Host ""
Write-Host "[3/3] Compiling NSIS installer..." -ForegroundColor Yellow

$makensis = "C:\Program Files (x86)\NSIS\makensis.exe"
if (-not (Test-Path $makensis)) {
    throw "NSIS not found at $makensis. Install with: winget install NSIS.NSIS"
}

New-Item -ItemType Directory -Force -Path "$root\installer" | Out-Null

& $makensis /V2 "$root\installer\atlas-setup.nsi"
if ($LASTEXITCODE -ne 0) { throw "NSIS compilation failed" }

$setupPath = "$root\installer\Atlas-Setup.exe"
$setupSize = [math]::Round((Get-Item $setupPath).Length / 1MB, 1)

Write-Host "      Atlas-Setup.exe built ($setupSize MB)." -ForegroundColor Green
Write-Host ""
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  BUILD COMPLETE" -ForegroundColor Green
Write-Host "  Installer: $setupPath" -ForegroundColor Green
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""
