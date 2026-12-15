# Atlas Phase 2 architecture notes

## App shape

Atlas ships as one executable. `atlas-service.exe` is a PyInstaller build of the
Python service; it hosts the local API, owns the SQLite database and the
download queue, shows the system tray menu, and opens a pywebview desktop
window aimed at its own loopback origin. The built React app is bundled inside
the executable as static assets served by the FastAPI layer.

## Layering

The repository follows the layout from the Atlas architecture document:

```text
apps/
  api/       atlas_service, the FastAPI service with the tray and window runtime
  web/       React/Vite frontend, built to apps/web/dist
packages/
  my-engine/ engine contracts, selection registry, HTTP engine
  my-dl/     adapter for the external MY-DL command line tool
database/    Alembic migrations for the local SQLite database
scripts/     packaging spec, smoke and frozen service checks, validation runner
tests/       Python unit and integration tests
```

Inside the service the Clean Architecture layers read as follows:

- Domain (`atlas_service.domain`): the Download entity, status vocabulary,
  settings model, domain errors, and repository plus engine selection ports.
  Nothing in the domain imports FastAPI, SQLAlchemy, or engine code.
- Application (`atlas_service.application`): settings and download use cases,
  the shutdown signal, and the UI access service that manages handoff and session
  tokens. They depend on the domain ports only.
- Infrastructure (`atlas_service.infrastructure`): SQLAlchemy models and
  repositories, the Alembic runner, engine composition, and the descriptor file
  used for service discovery. It implements the domain ports.
- API (`atlas_service.api`): FastAPI routers, request and response payloads,
  bearer token guard, uniform error envelopes, static file mounting, and the
  UI handoff endpoint. It depends on the container and application services.
- Runtime (`atlas_service.runtime`): hosting concerns, the pystray tray menu
  and the pywebview desktop window owned by the service.

Dependency wiring is constructor injection. `build_container` in
`atlas_service/container.py` composes settings, repositories, use cases, the
engine gateway, the token guard, the UI access service, and the shutdown signal;
route factories receive exactly the collaborators they need.

## MY-Engine and MY-DL

`packages/my-engine` owns the shared engine contract (`DownloadEngine`),
the selection registry, and the HTTP transfer engine. `packages/my-dl` holds
the integration boundary to the external MY-DL runtime: it resolves the
executable, reports honest availability, and executes the documented command
contract.

## Tray and window surface

The tray menu offers a status line, entries that reveal the data and log
folders, a descriptor info entry, an Open Atlas entry that opens or focuses the
window, and a quit entry. Closing the window does not stop the service or the
download queue; the tray stays active. A new window can be opened at any time
through the tray.

The window is owned by `atlas_service.runtime.window.ServiceWindow`. Each time
the window opens, a fresh one-time handoff token is minted by `UiAccess` and
carried in the launch URL. The page exchanges the token once for a session
cookie; the token is not reusable and expires after 120 seconds.

## Web UI

The frontend lives under `apps/web` and is built with React 18, TypeScript,
Vite, and Tailwind CSS. The build output goes to `apps/web/dist`. The FastAPI
service mounts that directory at `/ui` and registers a `GET /` redirect to
`/ui`, so the same origin serves both the JSON API and the browser UI.

All API calls from the page target `window.location.origin` so the code works
identically inside the pywebview window and in a plain browser tab during
development.

## UI session scheme

Browser access to the guarded `/api/v1` routes is authorized through an
HttpOnly, SameSite=Strict session cookie named `atlas_ui_session`.

The flow is:

1. On window open, the service calls `UiAccess.issue_handoff()` to mint a
   one-time handoff code (default lifetime 120 seconds) and embeds it in the
   window URL as `/ui/start?token=<code>`.
2. The browser hits `GET /ui/start?token=<code>`. The service calls
   `UiAccess.exchange_handoff(code)`, which consumes the code, creates a
   session token (default lifetime 12 hours), and sets the `atlas_ui_session`
   cookie, then redirects to `/ui`.
3. Subsequent requests from the page carry the cookie automatically. The
   `ServiceTokenGuard` accepts either the per-run bearer token or a live session
   cookie, so the JSON API works for both browser and non-browser callers.

The per-run bearer token is not changed and is still used by any non-browser
callers such as smoke scripts and tests.

## Process and transport model

The Python service owns downloads, persistence, tray presence, window
management, and logging. It serves a loopback HTTP API guarded by a per-run
bearer token, discovered through the descriptor file written under the Atlas
state directory. The pywebview window and the tray run concurrently in the same
process; closing the window does not affect the download queue.

## Security posture

- The service binds 127.0.0.1 only and rejects unauthenticated API calls with
  HTTP 401; only `/healthz` and the UI routes (`/`, `/ui/*`, `/ui/start`) are
  public so browsers can reach them without a header.
- Handoff tokens are one-time use and expire quickly. Session tokens expire
  after 12 hours and are stored in memory only, never on disk.
- The bearer token is generated per run and stored only in the descriptor file
  in the per-user state directory. It is not embedded in any source file or
  bundled asset.
- Inputs are validated at the trust boundaries: Pydantic models for requests
  and SQLAlchemy parameter binding for persistence.
