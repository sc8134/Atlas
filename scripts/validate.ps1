# Runs the full Phase 1 validation loop for the Atlas repository.
param(
    [switch]$SkipFrontend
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

    if (-not $SkipFrontend) {
        npm install --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw "npm install failed" }

        npm run typecheck --workspace @atlas/shared
        if ($LASTEXITCODE -ne 0) { throw "shared typecheck failed" }

        npm run build --workspace @atlas/shared
        if ($LASTEXITCODE -ne 0) { throw "shared build failed" }

        npm run typecheck --workspace @atlas/desktop
        if ($LASTEXITCODE -ne 0) { throw "desktop typecheck failed" }

        npm run lint --workspace @atlas/shared
        if ($LASTEXITCODE -ne 0) { throw "shared lint failed" }

        npm run lint --workspace @atlas/desktop
        if ($LASTEXITCODE -ne 0) { throw "desktop lint failed" }

        npm run test --workspace @atlas/desktop
        if ($LASTEXITCODE -ne 0) { throw "desktop vitest failed" }

        npm run build --workspace @atlas/desktop
        if ($LASTEXITCODE -ne 0) { throw "desktop build failed" }
    }
}
finally {
    Remove-Item -Force $validationDb -ErrorAction SilentlyContinue
    Remove-Item -Force ($validationDb + "-wal") -ErrorAction SilentlyContinue
    Remove-Item -Force ($validationDb + "-shm") -ErrorAction SilentlyContinue
    Pop-Location
}

Write-Host "Atlas validation completed successfully."
