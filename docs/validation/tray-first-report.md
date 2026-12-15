# Tray first validation report

This report covers the rework that removed the Electron desktop shell and made
the packaged Python service the user facing app. Every item names the command
that produced the evidence.

## Removal scope

- Command: `git status --porcelain` after `git rm -r apps/desktop packages/shared package.json package-lock.json`.
- Result: only those paths show as deleted. `apps/api`, `packages/my-engine`,
  and `packages/my-dl` remain, and `node_modules`, `build`, and the stale
  `atlas_ai.egg-info` folder were deleted from disk as untracked output.

## Alembic migration layer

- Command: `.\.venv\Scripts\python.exe -m alembic -c database\alembic.ini upgrade head`
  with `ATLAS_DATABASE_URL` pointed at a temporary SQLite file.
- Result: upgrade succeeded. Running it from the repository root required
  changing `script_location` in `database/alembic.ini` to `%(here)s/migrations`,
  which resolves the scripts folder relative to the ini file instead of the
  working directory.

## Python tests, typing, and lint

- Command: `.\.venv\Scripts\python.exe -m pytest`
- Result: 36 tests passed. The new coverage adds the tray menu construction
  (item texts, the disabled status line, callbacks firing per menu entry),
  the descriptor copy naming the port and token file location, folder reveal,
  the tray quit path, the shutdown signal latch, and the token guarded service
  control route.
- Command: `.\.venv\Scripts\python.exe -m mypy apps\api packages\my-engine packages\my-dl tests`
- Result: success, no issues in 52 source files.
- Command: `.\.venv\Scripts\python.exe -m ruff check .`
- Result: all checks passed.

## Service socket smoke check

- Command: `.\.venv\Scripts\python.exe scripts\smoke_service.py`
- Result: `SMOKE PASS`, covering the real uvicorn boot, descriptor content,
  HTTP 401 without the bearer token, the authorized settings payload, and
  descriptor cleanup after shutdown.

## Frozen service executable

- Command: `.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec`
- Result: build completed, producing `build/service/atlas-service.exe`.
- Command: `.\.venv\Scripts\python.exe scripts\check_frozen_service.py`
- Result: `FROZEN PASS`. The captured evidence shows a cold start against an
  empty state directory, the descriptor advertising its port, `/healthz`
  answering, HTTP 401 without the token, the authorized settings payload, the
  token guarded shutdown route returning 202, exit code zero, descriptor
  removal, and the tray log line `atlas tray menu is active on port <port>`.

## Scripted quit path

- The shutdown route `POST /api/v1/service/shutdown` sits behind the same
  bearer token guard as the rest of the API. The frozen check calls it and then
  asserts the process exits with code zero and removes its descriptor, so the
  clean quit path is verified without touching the tray icon.
