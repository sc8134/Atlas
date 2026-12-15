# Runs the full Phase 1 validation loop for the Atlas repository.
param(
    [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Virtual environment not found at $python. Run python -m venv .venv first."
}

Push-Location $root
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

    if (-not $SkipFrontend) {
        npm install --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw "npm install failed" }

        npm run typecheck --workspaces --if-present
        if ($LASTEXITCODE -ne 0) { throw "typecheck failed" }

        npm run lint --workspaces --if-present
        if ($LASTEXITCODE -ne 0) { throw "lint failed" }

        npm run test --workspaces --if-present
        if ($LASTEXITCODE -ne 0) { throw "vitest failed" }

        npm run build --workspaces --if-present
        if ($LASTEXITCODE -ne 0) { throw "vite build failed" }
    }
}
finally {
    Pop-Location
}

Write-Host "Atlas validation completed successfully."
