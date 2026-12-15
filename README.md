# Atlas AI

Atlas AI is an AI powered universal download platform. This repository contains
the Phase 1 foundation layer: the Electron and React desktop shell, the FastAPI
background service, the SQLite storage layer with Alembic migrations, and the
MY-Engine download abstractions that later phases build on.

## Layout

```text
apps/
  api/        FastAPI service (atlas_service python package)
  desktop/    Electron shell with a React renderer
packages/
  my-engine/  engine contracts, registry, and the HTTP engine
  my-dl/      adapter for the external MY-DL command line tool
  shared/     TypeScript types shared by the desktop processes
database/     Alembic migrations
docs/         architecture notes, open points, validation reports
scripts/      packaging and validation scripts
tests/        Python unit and integration tests
```

## Running locally

The service and the desktop shell each run from their own toolchain.

```powershell
# Python toolchain
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev]
.\.venv\Scripts\python.exe -m alembic -c database\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m atlas_service

# Node toolchain
npm install
npm run build --workspace @atlas/desktop
```

## Validation

`scripts/validate.ps1` runs the full Phase 1 validation loop: Alembic
migrations, pytest, mypy, ruff, the TypeScript type checks, ESLint, and the
Vitest suites. The outcome of the latest run is recorded in
`docs/validation/`.
