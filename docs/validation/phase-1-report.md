# Phase 1 validation report

This report describes the working tree of the commit that produced it. The
Electron and React desktop sections below are historical: the desktop shell was
removed afterwards and the tray first run is documented in
`docs/validation/tray-first-report.md`.

Date: 2025 build session on the development Windows machine.
Toolchain: Python 3.14.4 inside `.venv`, Node 26.2.0 with npm 11.13.0.

Everything below was executed against the working tree that this report
accompanies. Each item names the command that produced the evidence.

## Migration layer

- Command: `.\.venv\Scripts\python.exe -m pytest`
- Result: 26 tests passed, 0 failed.
- The migration suite applies `database/migrations/versions/0001_initial_schema.py`
  to a temporary SQLite file and asserts the `downloads`, `app_settings`, and
  `alembic_version` tables exist, then rolls back to base and asserts the Atlas
  tables are gone.

## Service unit and API integration coverage

- Command: `.\.venv\Scripts\python.exe -m pytest`
- Result: included in the 26 passing tests.
- Covered areas:
  - MY-Engine contract and registry selection, including rejection of unknown
    and unavailable engines.
  - HTTP engine streaming a payload to disk through a scripted transport plus
    the failure path for HTTP error statuses.
  - MY-DL adapter executable probing, missing runtime reporting, command line
    construction, and non-zero exit handling.
  - Domain entity transitions, settings merge semantics, and descriptor file
    round trips including corrupt file handling.
  - Settings driven engine composition reacting to MY-DL path updates.
  - API surface through the ASGI test client: public health, 401 without the
    bearer token, settings read and write persistence, 422 on out of range
    concurrency, engine availability listing, real end to end download through
    a loopback HTTP fixture server with file content and byte totals asserted,
    pause and resume lifecycle, terminal state guards, and 404 handling.

## Static analysis and typing, Python

- Command: `.\.venv\Scripts\python.exe -m mypy apps\api packages\my-engine packages\my-dl tests`
- Result: success, no issues in 47 source files.
- Command: `.\.venv\Scripts\python.exe -m ruff check .`
- Result: all checks passed.

## Service runtime smoke check

- Command: `.\.venv\Scripts\python.exe scripts\smoke_service.py`
- Result: `SMOKE PASS`. The output proved the real uvicorn boot on a reserved
  loopback port, a health payload with version and uptime, descriptor content
  with the port and pid, HTTP 401 for an unauthenticated settings call, the
  authorized settings payload, and removal of the descriptor after shutdown.

## Frozen service executable

- Command: `.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec`
- Result: build completed, producing `build/service/atlas-service.exe`.
- The executable was then started against a cold temporary state directory with
  the tray disabled. It published its descriptor, answered `/healthz` with
  status ok, and served the token authorized settings payload. The process was
  then stopped for the check.

## Desktop workspace checks

- Command: `npm run typecheck --workspace @atlas/shared` and
  `npm run build --workspace @atlas/shared`
- Result: both succeeded, emitting `packages/shared/dist/index.d.ts`.
- Command: `npm run typecheck --workspace @atlas/desktop`
- Result: both node and web TypeScript projects compiled with strict settings
  and no errors.
- Command: `npm run lint --workspace @atlas/shared` and
  `npm run lint --workspace @atlas/desktop`
- Result: ESLint passed for both workspaces.
- Command: `npm run test --workspace @atlas/desktop`
- Result: Vitest reported 3 test files and 17 tests passed, covering descriptor
  parsing and validation, descriptor path resolution from the environment,
  service client authorization headers and URL building, error envelope mapping,
  payload shape rejection, download action encoding, network failure mapping,
  settings and download URL validation rules, and progress formatting.
- Command: `npm run build --workspace @atlas/desktop`
- Result: the main and preload TypeScript compiled and Vite built the React
  bundle into `apps/desktop/dist/renderer`.

## Live desktop to service run

A full Electron launch was run against a temporary state directory with the
tray disabled and the virtual environment Python selected through
`ATLAS_PYTHON`. Evidence captured from that run:

- The Electron main process spawned the Python service, adopted the descriptor,
  and logged `[atlas] service descriptor adopted on port 56798`.
- The renderer finished loading, logged as `[atlas] renderer finished loading`.
- The health endpoint of the service spawned by Electron answered with
  `{"status":"ok","service":"atlas-service","version":"0.1.0","uptime_seconds":1.316}`.
- The authorized settings endpoint answered with the persisted settings
  document and the engine choice list.
- Both process trees were terminated after the check.

## Environment findings

Postinstall extraction of the Electron binary into this repository silently
dropped `electron.exe` and every library next to it, leaving only the `locales`
folder under `node_modules/electron/dist`. The cached Electron zip itself is
intact: extracting it to a folder outside the repository and pointing
`ELECTRON_OVERRIDE_DIST_PATH` at that folder made `npm start` run the shell
normally. This is recorded in `docs/open-points.md` as a machine local note and
does not affect repository contents.
