# Runs the full Python validation loop for the Atlas repository.
param(
    [switch]$SkipFrozenBuild
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$validationDb = Join-Path $env:TEMP ("atlas-validation-" + [guid]::NewGuid().ToString('N') + ".db")

if (-not (Test-Path $python)) {
    throw "Virtual environment not found at $python. Run python -m venv .venv first."
}

Push-Location $root
$env:ATLAS_DATABASE_URL = "sqlite+pysqlite:///$validationDb"
try {
    & $python -m pip install -e ".[dev]" --quiet
    & $python -m alembic -c database\alembic.ini upgrade head
    if ($LASTEXITCODE -ne 0) { throw "alembic upgrade failed" }

    & $python -m pytest
    if ($LASTEXITCODE -ne 0) { throw "pytest failed" }

    & $python -m mypy apps\api packages\my-engine packages\my-dl tests
    if ($LASTEXITCODE -ne 0) { throw "mypy failed" }

    & $python -m ruff check .
    if ($LASTEXITCODE -ne 0) { throw "ruff failed" }

    & $python scripts\smoke_service.py
    if ($LASTEXITCODE -ne 0) { throw "service smoke check failed" }

    if (-not $SkipFrozenBuild) {
        & $python -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec
        if ($LASTEXITCODE -ne 0) { throw "pyinstaller build failed" }

        & $python scripts\check_frozen_service.py
        if ($LASTEXITCODE -ne 0) { throw "frozen service check failed" }
    }
}
finally {
    Remove-Item -Force $validationDb -ErrorAction SilentlyContinue
    Remove-Item -Force ($validationDb + "-wal") -ErrorAction SilentlyContinue
    Remove-Item -Force ($validationDb + "-shm") -ErrorAction SilentlyContinue
    Pop-Location
}

Write-Host "Atlas validation completed successfully."
