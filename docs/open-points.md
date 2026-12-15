# Open points

These points need a product decision before the next phase starts. Resolved
points stay listed so the reasoning behind the current shape is on record.

## Resolved: desktop build tooling

The Electron and React desktop shell, the shared TypeScript package, and the
npm workspace wiring were removed. The shipped application is the packaged
Python service: one PyInstaller built `atlas-service.exe` that runs from the
system tray, applies migrations, and keeps the local API alive independently of
any UI. The tray menu is the primary interaction surface until a replacement UI
is decided.

## Resolved: IPC transport

Loopback HTTP with a per-run bearer token, discovered through the descriptor
file in the Atlas state directory, stays the transport. Removing the desktop
shell removed the only candidate named pipe client, so no second transport
implementation is warranted now. The descriptor and token contract is unchanged
so future local clients can adopt it as is.

## Open: replacement UI for the removed desktop UI

The removed Electron window needs a successor eventually. The leading option is
a web UI served by the FastAPI service itself, which keeps one process and one
deployment story. Deciding whether that lands now or in a later phase, and
which component approach it uses, belongs to the product side. Until then the
tray menu plus the token guarded local API are the whole interaction surface.

## Open: MY-DL runtime

MY-DL itself does not exist in this repository yet. The integration boundary
in `packages/my-dl` resolves an executable path, reports availability honestly,
and executes the documented command contract when the runtime is present.
Shipping the actual MY-DL runtime, including its download semantics and
progress reporting, is the open item. Until it ships, engine selection falls
back to the HTTP engine and the engine listing reports MY-DL as not installed.

## Open: release hardening for the service executable

The service builds to `build/service/atlas-service.exe` as a one-file frozen
executable with the Alembic migrations bundled. Code signing and an auto update
channel for that executable are still undecided. Deciding the signing and
update story early avoids reworking the spec as the release matrix grows.
