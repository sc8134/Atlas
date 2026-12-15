# Phase 2 validation report: pywebview and React frontend

## Summary

Phase 2 adds a React/Vite web frontend served by the FastAPI service, a
pywebview desktop window that opens that UI on startup, a UI session scheme
that authenticates the browser without exposing the bearer token, and updated
PyInstaller packaging that bundles the compiled React app inside the exe.

## Checks run

### Python tests

Command: `.venv\Scripts\python.exe -m pytest -v`

Result: 44 passed, 0 failed

Covers domain logic, migrations, engine selection, API routes, service control,
tray menu, UI handoff/session, static serving, and window open behavior.

### mypy

Command: `.venv\Scripts\python.exe -m mypy apps\api packages\my-engine packages\my-dl tests`

Result: Success, no issues found in 59 source files

### ruff

Command: `.venv\Scripts\python.exe -m ruff check .`

Result: All checks passed

### Frontend TypeScript check

Command: `npm run check --workspace @atlas/web`

Result: Exit 0, no type errors

### ESLint

Command: `npm run lint --workspace @atlas/web`

Result: Exit 0, no warnings

### Vitest

Command: `npm run test --workspace @atlas/web`

Result: 3 test files, 20 tests passed

Covers: API client functions (fetch, errors, all CRUD paths), StatusPage
component (loading, data render, error state), DownloadsPage component
(loading, empty, item render, action buttons, add form).

### npm build

Command: `npm run build` (from repo root, delegates to @atlas/web)

Result: Vite build completed successfully, output written to `apps/web/dist`

### PyInstaller build

Command: `.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --workpath build\pyinstaller --distpath build\service scripts\atlas-service.spec`

Result: Build complete, `build\service\atlas-service.exe` produced

The spec bundles `apps/web/dist` as the `web` data directory. The spec checks
that `apps/web/dist/index.html` exists before building so the packaging step
fails fast if the npm build was skipped.

### Frozen service cold start

Command: `.venv\Scripts\python.exe scripts\check_frozen_service.py`

Result: FROZEN PASS: cold start, migrations, UI, API, window, tray, and quit verified

Verified steps:
- Descriptor written at boot (port, pid, token)
- GET /healthz returns 200 with valid health payload
- GET /api/v1/settings without token returns 401
- GET /ui/ returns 200 with the React app index page (id="root" present)
- GET /ui with query string serves the React app
- GET /ui/start with unknown token returns 401
- GET /api/v1/settings with bearer token returns 200
- POST /api/v1/service/shutdown with bearer token returns 202
- Process exits with code 0
- Descriptor removed after shutdown
- Tray and window activity confirmed in process log

## What changed

### New: apps/web

React 18, TypeScript, Vite 5, Tailwind CSS 3 frontend.

Pages:
- Status: service health, version, uptime
- Downloads: list, add, pause/resume/retry
- Settings: view and update all settings

API client in `src/api/client.ts` sends all requests to
`window.location.origin` with `credentials: same-origin` so the session cookie
is included automatically. No token is embedded in any source file.

Build output goes to `apps/web/dist`. Vite `base` is `/ui/` so all asset URLs
are rooted under `/ui`.

### New: package.json (repo root)

Workspace config listing `apps/web`. Scripts delegate to the workspace.

### Modified: apps/api/atlas_service/api/static.py

Now mounts the web bundle at `/ui` (not `/`) and registers a `GET /` redirect
to `/ui`. The redirect route is only installed when the bundle is present.

### Modified: apps/api/atlas_service/api/routes/ui.py

The handoff endpoint redirects to `/ui` instead of `/` after setting the
session cookie.

### Modified: apps/api/atlas_service/config.py

`bundled_web_directory` now returns `Path(base) / "web"` to match the data
directory name used in the PyInstaller spec.

### Modified: scripts/atlas-service.spec

Already contained the web bundle entry and pywebview hidden imports from
earlier preparatory work. No further changes were needed.

### Modified: scripts/check_frozen_service.py

Updated UI verification steps to use `follow_redirects=True` for httpx calls,
and changed the handoff rejection check to use the actual `GET /ui/start`
endpoint instead of a stale `POST /api/v1/ui/session` path.

### Modified: tests/test_web_ui.py

Updated session cookie test to use `follow_redirects=False` for the redirect
assertion, check for `/ui` as the redirect target, and use a fresh handoff for
the cookie/API assertion step. Updated bundle serving test to verify `/ui` and
`/ui/assets/` paths.

### Modified: docs/architecture.md, docs/open-points.md, README.md

Architecture notes now document the web UI layer, session scheme, and
pywebview window lifecycle. The open UI replacement point is marked resolved.
README documents the two-step build (npm build then PyInstaller) and the dev
workflow.
