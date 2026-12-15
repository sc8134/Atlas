# Atlas AI

Atlas AI is an AI powered universal download platform. This repository contains
the Phase 2 layer: the FastAPI background service, a React/Vite web UI served
by that service, a pywebview desktop window that shows the UI, the SQLite
storage layer with Alembic migrations, and the MY-Engine download abstractions
that later phases build on.

The packaged `atlas-service.exe` is the application users run. It opens a
native desktop window, shows a system tray icon, keeps serving its local API
for as long as it runs, and continues download work independently of the window.

## Layout

```text
apps/
  api/        atlas_service, the FastAPI service with tray and window runtime
  web/        React/Vite frontend (npm workspace @atlas/web)
packages/
  my-engine/  engine contracts, registry, and the HTTP engine
  my-dl/      adapter for the external MY-DL command line tool
database/     Alembic migrations
docs/         architecture notes, open points, validation reports
scripts/      packaging spec, smoke and frozen service checks, validation runner
tests/        Python unit and integration tests
```

`docs/architecture.md` explains the layering, the UI session scheme, and
dependency rules. `docs/open-points.md` lists open product decisions.
`docs/validation/` records what each phase verified.

## Running from source

**Python service:**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev]
.\.venv\Scripts\python.exe -m atlas_service
```

The service applies Alembic migrations on startup, binds to 127.0.0.1 on a
reserved port, opens a pywebview window pointed at `/ui`, and writes its
descriptor and bearer token under `%LOCALAPPDATA%\AtlasAI\service.json`.

Set `ATLAS_DATA_DIRECTORY`, `ATLAS_PORT`, `ATLAS_SERVICE_TOKEN`,
`ATLAS_LOG_LEVEL`, `ATLAS_ENABLE_TRAY`, or `ATLAS_OPEN_WINDOW_ON_START` to
override those behaviors.

**Frontend (dev mode):**

```powershell
npm install
cd apps\web
npm run dev
```

The Vite dev server proxies `/api` and `/ui/start` to the running Python
service, so you can iterate on UI code while the real service runs separately.

## Building the packaged executable

The npm build must run first because PyInstaller bundles the compiled assets:

```powershell
# 1. Build the React app
npm install
npm run build

# 2. Package the service (includes apps/web/dist as bundled web assets)
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec
```

The build lands at `build\service\atlas-service.exe` as a one-file executable
with both the Alembic migrations and the React app bundled inside it.

## Validation

`scripts/validate.ps1` runs the full loop once: Alembic upgrade against a
temporary database, pytest, mypy, ruff, the service socket smoke check, a fresh
npm build, a fresh PyInstaller build, and the cold start check of the frozen
executable. Pass `-SkipFrozenBuild` to limit the run to the Python and
TypeScript checks.

```powershell
.\scripts\validate.ps1
# or for a faster loop:
.\scripts\validate.ps1 -SkipFrozenBuild
```

The outcome of the latest run is recorded in `docs/validation/`.
