# Phase 1 open points

These points need a product decision before Phase 2 starts. Each one names
the current Phase 1 behavior so the decision has a baseline to compare with.

## Electron build tooling

The desktop package carries an `electron-builder` configuration block with the
service executable wired as an extra resource. No installer has been produced
yet. The alternative is `electron-forge`, which bundles less packaging
machinery per platform. Deciding this locks the release pipeline for every
later phase, so it should be settled before the Phase 2 build matrix grows.

## IPC transport choice

Phase 1 uses loopback HTTP with a per-run bearer token, discovered through a
descriptor file in the Atlas state directory. Named pipes would remove the
socket surface entirely but would need a second client implementation in the
Electron main process and a transport abstraction in the service. Keep HTTP,
move to named pipes, or run both behind one client interface is a decision for
the team, not something to settle silently inside a build step.

## Depth of PyInstaller packaging in Phase 1

The service builds to `build/service/atlas-service.exe` as a one-file frozen
executable with the Alembic migrations bundled. The Electron installer side of
packaging, code signing, and auto update channels are not part of Phase 1.
Deciding the signing and update story early avoids reworking the spec later.

## MY-DL runtime

MY-DL itself does not exist in this repository yet. The integration boundary
in `packages/my-dl` resolves an executable path, reports availability
honestly, and executes the documented command contract when the runtime is
present. Shipping the actual MY-DL runtime, including its download semantics
and progress reporting, is the open item. Until it ships, engine selection
falls back to the HTTP engine and the settings page marks MY-DL as not
installed.

## UI component library

The architecture document lists Shadcn UI in the frontend stack. Phase 1 uses
Tailwind classes with locally owned components so the foundation could land
without pulling a generated component set. Adopting Shadcn properly, including
its accessibility defaults, belongs to the Phase 2 UI polish pass.

## Local OneDrive note

On this machine the repository lives under OneDrive, which silently dropped the
Electron executable during `node_modules` postinstall extraction. Running the
shell locally requires extracting the Electron zip once to a folder outside
the repository and setting `ELECTRON_OVERRIDE_DIST_PATH` to that folder. See
`docs/validation/phase-1-report.md` for the exact commands used.
