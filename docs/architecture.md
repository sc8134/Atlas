# Atlas Phase 1 architecture notes

## Layering

The repository follows the layout from the Atlas architecture document:

```text
apps/
  api/       atlas_service, the FastAPI background service
  desktop/   Electron shell with a React renderer
packages/
  my-engine/ engine contracts, selection registry, HTTP engine
  my-dl/     adapter for the external MY-DL command line tool
  shared/    TypeScript types shared across desktop processes
database/    Alembic migrations for the local SQLite database
scripts/    packaging specs, smoke checks, validation runner
tests/       Python unit and integration tests
```

Inside the service the Clean Architecture layers read as follows:

- Domain (`atlas_service.domain`): the Download entity, status vocabulary,
  settings model, domain errors, and repository plus engine selection ports.
  Nothing in the domain imports FastAPI, SQLAlchemy, or engine code.
- Application (`atlas_service.application`): settings and download use cases.
  They depend on the domain ports only and orchestrate queue workers.
- Infrastructure (`atlas_service.infrastructure`): SQLAlchemy models and
  repositories, the Alembic runner, engine composition, and the descriptor file
  used for service discovery. It implements the domain ports.
- API (`atlas_service.api`): FastAPI routers, request and response payloads,
  bearer token guard, and uniform error envelopes. It depends on the container
  and application services, never on infrastructure directly.
- Runtime (`atlas_service.runtime`): hosting concerns, currently the pystray
  tray owned by the service.

Dependency wiring is constructor injection. `build_container` in
`atlas_service.container.py` composes settings, repositories, use cases, the
engine gateway, and the token guard; route factories receive exactly the
collaborators they need.

## MY-Engine and MY-DL

`packages/my-engine` owns the shared engine contract (`DownloadEngine`),
the selection registry, and the HTTP transfer engine. `packages/my-dl` holds
the integration boundary to the external MY-DL runtime: it resolves the
executable, reports honest availability, and executes the documented command
contract. Because MY-Engine contracts are shared platform vocabulary, the
service domain ports reference them directly, while concrete engines are only
composed inside service infrastructure.

## Process and transport model

The desktop shell owns the window and the renderer. The Python service owns
downloads, persistence, tray presence, and logging. They communicate over
loopback HTTP guarded by a per-run bearer token, discovered through the
descriptor file written under the Atlas state directory. The renderer never
talks HTTP itself; it calls the typed bridge exposed by the preload script,
which forwards over Electron IPC to the main process service client. That
keeps network concerns and business rules out of the UI layer.

## Security posture

- The service binds 127.0.0.1 only and rejects unauthenticated API calls with
  HTTP 401; only `/healthz` is public so the shell can detect liveness.
- The token is generated per run and never persisted beyond the descriptor file
  in the per-user state directory.
- Inputs are validated at the trust boundaries: Pydantic models for requests,
  SQLAlchemy parameter binding for persistence, and payload shape validation in
  the Electron service client before any renderer state is built from it.
