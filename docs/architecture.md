# Atlas Phase 1 architecture notes

## App shape

Atlas ships as one executable. `atlas-service.exe` is a PyInstaller build of the
Python service; it hosts the local API, owns the SQLite database and the
download queue, and shows the system tray menu that is the primary interaction
surface for this phase. There is no separate desktop shell process.

## Layering

The repository follows the layout from the Atlas architecture document:

```text
apps/
  api/       atlas_service, the FastAPI service with the tray runtime
packages/
  my-engine/ engine contracts, selection registry, HTTP engine
  my-dl/     adapter for the external MY-DL command line tool
database/    Alembic migrations for the local SQLite database
scripts/    packaging spec, smoke and frozen service checks, validation runner
tests/       Python unit and integration tests
```

Inside the service the Clean Architecture layers read as follows:

- Domain (`atlas_service.domain`): the Download entity, status vocabulary,
  settings model, domain errors, and repository plus engine selection ports.
  Nothing in the domain imports FastAPI, SQLAlchemy, or engine code.
- Application (`atlas_service.application`): settings and download use cases
  plus the shutdown signal that coordinates a stop. They depend on the domain
  ports only and orchestrate queue workers.
- Infrastructure (`atlas_service.infrastructure`): SQLAlchemy models and
  repositories, the Alembic runner, engine composition, and the descriptor file
  used for service discovery. It implements the domain ports.
- API (`atlas_service.api`): FastAPI routers, request and response payloads,
  bearer token guard, and uniform error envelopes. It depends on the container
  and application services, never on infrastructure directly.
- Runtime (`atlas_service.runtime`): hosting concerns, currently the pystray
  tray menu owned by the service.

Dependency wiring is constructor injection. `build_container` in
`atlas_service.container.py` composes settings, repositories, use cases, the
engine gateway, the token guard, and the shutdown signal; route factories
receive exactly the collaborators they need.

## MY-Engine and MY-DL

`packages/my-engine` owns the shared engine contract (`DownloadEngine`),
the selection registry, and the HTTP transfer engine. `packages/my-dl` holds
the integration boundary to the external MY-DL runtime: it resolves the
executable, reports honest availability, and executes the documented command
contract. Because MY-Engine contracts are shared platform vocabulary, the
service domain ports reference them directly, while concrete engines are only
composed inside service infrastructure.

## Tray surface

`atlas_service.runtime.tray` builds the menu as plain data before any icon
exists, which keeps the menu construction unit testable. The menu offers a read
only status line naming the listening port, entries that reveal the data and
log folders in the platform file manager, a descriptor entry that reports the
port and the descriptor file location through a pystray notification, and a
quit entry. Quit requests the application shutdown signal, which the entry
point relays to the HTTP server so the process stops after the descriptor is
removed.

## Process and transport model

The Python service owns downloads, persistence, tray presence, and logging. It
serves a loopback HTTP API guarded by a per-run bearer token, discovered
through the descriptor file written under the Atlas state directory. The tray
menu is the only human facing surface in Phase 1; whether a web UI served by
the FastAPI application replaces the removed desktop UI now or in a later phase
is recorded in `docs/open-points.md`.

## Security posture

- The service binds 127.0.0.1 only and rejects unauthenticated API calls with
  HTTP 401; only `/healthz` is public so callers can detect liveness.
- The token is generated per run and never persisted beyond the descriptor file
  in the per-user state directory.
- The service control route that stops the process sits behind the same bearer
  token guard as every other API route, so a local caller cannot stop Atlas
  without the per-run token.
- Inputs are validated at the trust boundaries: Pydantic models for requests
  and SQLAlchemy parameter binding for persistence.
