# Atlas shared types

TypeScript contracts shared by the Electron main process, the preload bridge,
and the React renderer. The package ships types only on purpose: the bridge
implementations stay in the process that owns them, so no runtime code crosses
a process boundary through this package.
