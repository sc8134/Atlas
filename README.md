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
scripts/      packaging spec, smoke check, validation runner
tests/        Python unit and integration tests
```

`docs/architecture.md` explains the layering and dependency rules,
`docs/open-points.md` lists the decisions still owed by the product side, and
`docs/validation/phase-1-report.md` records what was verified for this phase.

## Running locally

The service and the desktop shell each run from their own toolchain.

```powershell
# Python toolchain
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .[dev]
.\.venv\Scripts\python.exe -m atlas_service
```

The service applies Alembic migrations on startup, binds to 127.0.0.1 on a
reserved port, writes its descriptor and bearer token under
`%LOCALAPPDATA%\AtlasAI\service.json`, and shows a tray entry with a quit item.
Set `ATLAS_DATA_DIRECTORY`, `ATLAS_PORT`, `ATLAS_ENABLE_TRAY`, or
`ATLAS_TOKEN` to override those behaviors.

```powershell
# Node toolchain
npm install
npm run build --workspace @atlas/shared
npm run build --workspace @atlas/desktop
npm run start --workspace @atlas/desktop
```

The shell spawns the packaged service executable when one is available and
otherwise runs `python -m atlas_service` from this checkout, using `ATLAS_PYTHON`
for the interpreter. It keeps downloads running after the window closes, which
matches the Atlas product contract for the foundation layer.

On machines where the repository sits under OneDrive, Electron postinstall can
silently drop the executable while extracting into `node_modules`. Extract the
cached Electron zip to a folder outside the repository once and set
`ELECTRON_OVERRIDE_DIST_PATH` to that folder before `npm start`.

## Packaging

The background service builds into a one-file executable with the migrations
bundled:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec
```

The desktop package carries an `electron-builder` configuration that expects the
service executable at `build/service/atlas-service.exe` as an extra resource.
Producing signed installers is deliberately left open, see the open points.

## Validation

`scripts/validate.ps1` runs the full loop once: Alembic upgrade against a
temporary database, pytest, mypy, ruff, the service socket smoke check, then the
shared and desktop type checks, lint, Vitest, and production builds. Pass
`-SkipFrontend` to limit the run to the Python side. The outcome of the latest
run is recorded in `docs/validation/`.
