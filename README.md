# Atlas AI

Atlas AI is an AI powered universal download platform. This repository contains
the Phase 1 foundation layer: the FastAPI background service that owns
downloads, persistence, and the system tray, the SQLite storage layer with
Alembic migrations, and the MY-Engine download abstractions that later phases
build on.

The packaged `atlas-service.exe` is the application users run. It lives in the
system tray, keeps serving its local API for as long as it runs, and continues
download work independently of any windowed UI.

## Layout

```text
apps/
  api/        atlas_service, the FastAPI service with the tray runtime
packages/
  my-engine/  engine contracts, registry, and the HTTP engine
  my-dl/      adapter for the external MY-DL command line tool
database/     Alembic migrations
docs/         architecture notes, open points, validation reports
scripts/      packaging spec, smoke and frozen service checks, validation runner
tests/        Python unit and integration tests
```

`docs/architecture.md` explains the layering and dependency rules,
`docs/open-points.md` lists the decisions still owed by the product side, and
`docs/validation/` records what each phase verified.

## Running from source

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev]
.\.venv\Scripts\python.exe -m atlas_service
```

The service applies Alembic migrations on startup, binds to 127.0.0.1 on a
reserved port, and writes its descriptor and bearer token under
`%LOCALAPPDATA%\AtlasAI\service.json`. Set `ATLAS_DATA_DIRECTORY`,
`ATLAS_PORT`, `ATLAS_TOKEN`, `ATLAS_LOG_LEVEL`, or `ATLAS_ENABLE_TRAY` to
override those behaviors.

## Running the packaged service

Build the executable once, then run it directly:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec
.\build\service\atlas-service.exe
```

The build lands at `build\service\atlas-service.exe` as a one-file executable
with the Alembic migrations bundled inside it.

At startup the executable creates its data directory, applies migrations,
publishes the descriptor, and answers its local API. Its tray icon shows a menu
with the listening port as a status line, entries that open the data and log
folders, a descriptor entry that reports the port and where the bearer token
file lives, and a quit entry. Choosing quit stops the API and removes the
descriptor before the process exits.

The same clean stop is available programmatically: an authenticated
`POST /api/v1/service/shutdown` returns `202` and shuts the service down, which
is how the frozen service check verifies the quit path.

## Validation

`scripts/validate.ps1` runs the full loop once: Alembic upgrade against a
temporary database, pytest, mypy, ruff, the service socket smoke check, a fresh
PyInstaller build, and the cold start check of the frozen executable. Pass
`-SkipFrozenBuild` to limit the run to the Python checks. The outcome of the
latest run is recorded in `docs/validation/`.
