# build-installer.ps1
# Builds the full Atlas AI Windows installer (Atlas-Setup.exe).
#
# Usage (from repo root):
#   .\scripts\build-installer.ps1
#
# Optional code signing (steps 2 and 3):
#   Set ATLAS_SIGN_CERT to a PFX path and ATLAS_SIGN_PASSWORD to its password,
#   or set ATLAS_SIGN_THUMBPRINT to an installed certificate thumbprint.
#   Both atlas-service.exe and Atlas-Setup.exe will be signed with signtool.exe.
#   Without these variables the build proceeds unsigned (development only).
#
#   Example:
#     $env:ATLAS_SIGN_CERT     = "C:\certs\atlas-ev.pfx"
#     $env:ATLAS_SIGN_PASSWORD = "secret"
#     .\scripts\build-installer.ps1
#
# What it does:
#   1. Builds the React frontend (npm run build)
#   2. Builds atlas-service.exe via PyInstaller (--clean), then signs it
#   3. Compiles the NSIS installer script -> installer\Atlas-Setup.exe, then signs it
#
# Requirements:
#   - .venv in repo root with all Python deps
#   - Node 18+ and npm
#   - NSIS 3.x installed at default location
#   - vendor\aria2\aria2c.exe present
#   - Optional: installer\plugins\x86-unicode\InetC.dll enables the
#     install-time AI model download page (see installer\README.md). Without
#     it the installer still builds; models download lazily on first AI use.
#   - Windows SDK signtool.exe on PATH (or at default SDK location) for signing

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent

# ---- Code-signing helper ----
# Locates signtool.exe and returns a scriptblock that signs one file.
# Returns $null when signing is not configured (unsigned development build).
function Get-Signer {
    $cert      = $env:ATLAS_SIGN_CERT
    $password  = $env:ATLAS_SIGN_PASSWORD
    $thumbprint = $env:ATLAS_SIGN_THUMBPRINT

    if (-not $cert -and -not $thumbprint) {
        return $null
    }

    # Locate signtool.exe: PATH first, then the default Windows SDK location.
    $signtool = Get-Command signtool.exe -ErrorAction SilentlyContinue |
                Select-Object -ExpandProperty Source
    if (-not $signtool) {
        $sdkDir = "C:\Program Files (x86)\Windows Kits\10\bin"
        $signtool = Get-ChildItem -Path $sdkDir -Recurse -Filter "signtool.exe" -ErrorAction SilentlyContinue |
                    Sort-Object FullName -Descending |
                    Select-Object -First 1 -ExpandProperty FullName
    }
    if (-not $signtool) {
        Write-Warning "signtool.exe not found; skipping code signing."
        return $null
    }

    if ($thumbprint) {
        return {
            param([string]$FilePath)
            & $signtool sign /sha1 $thumbprint /tr http://timestamp.digicert.com /td sha256 /fd sha256 $FilePath
            if ($LASTEXITCODE -ne 0) { throw "signtool failed for $FilePath" }
        }.GetNewClosure()
    }

    return {
        param([string]$FilePath)
        & $signtool sign /f $cert /p $password /tr http://timestamp.digicert.com /td sha256 /fd sha256 $FilePath
        if ($LASTEXITCODE -ne 0) { throw "signtool failed for $FilePath" }
    }.GetNewClosure()
}

$signer = Get-Signer
if ($signer) {
    Write-Host "  Code signing: enabled" -ForegroundColor Green
} else {
    Write-Host "  Code signing: disabled (set ATLAS_SIGN_CERT or ATLAS_SIGN_THUMBPRINT to enable)" -ForegroundColor DarkYellow
}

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

    if ($signer) {
        Write-Host "      Signing atlas-service.exe..." -ForegroundColor Yellow
        & $signer "$root\dist\atlas-service.exe"
        Write-Host "      atlas-service.exe signed." -ForegroundColor Green
    }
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

# Optional INetC plugin (install-time AI model download page). When the repo
# bundles the plugin but NSIS does not have it, try to copy it into the NSIS
# plugins folder; if that fails (e.g. no admin rights), pass the repo plugin
# directory to makensis via /DATLAS_PLUGIN_DIR so the page is still built.
$nsisPluginsDir = "C:\Program Files (x86)\NSIS\Plugins\x86-unicode"
$repoInetC      = "$root\installer\plugins\x86-unicode\InetC.dll"
$makensisArgs   = @("/V2")
if ((Test-Path $repoInetC) -and -not (Test-Path "$nsisPluginsDir\InetC.dll")) {
    New-Item -ItemType Directory -Force -Path $nsisPluginsDir | Out-Null
    try {
        Copy-Item $repoInetC $nsisPluginsDir -Force
        Write-Host "      Bundled InetC plugin copied into NSIS." -ForegroundColor Green
    } catch {
        Write-Warning "Could not copy InetC.dll into NSIS ($($_.Exception.Message)); passing plugin dir to makensis instead."
        $makensisArgs += "/DATLAS_PLUGIN_DIR=$root\installer\plugins"
    }
}
& $makensis @makensisArgs "$root\installer\atlas-setup.nsi"
if ($LASTEXITCODE -ne 0) { throw "NSIS compilation failed" }

$setupPath = "$root\installer\Atlas-Setup.exe"
$setupSize = [math]::Round((Get-Item $setupPath).Length / 1MB, 1)

Write-Host "      Atlas-Setup.exe built ($setupSize MB)." -ForegroundColor Green

if ($signer) {
    Write-Host "      Signing Atlas-Setup.exe..." -ForegroundColor Yellow
    & $signer $setupPath
    Write-Host "      Atlas-Setup.exe signed." -ForegroundColor Green
}
Write-Host ""
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  BUILD COMPLETE" -ForegroundColor Green
Write-Host "  Installer: $setupPath" -ForegroundColor Green
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""
