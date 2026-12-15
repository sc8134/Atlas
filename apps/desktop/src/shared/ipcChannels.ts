/** Channel names shared by the Electron main process and the preload script. */

export const ATLAS_IPC = {
  connectionState: "atlas:connection-state",
  health: "atlas:health",
  settingsGet: "atlas:settings:get",
  settingsUpdate: "atlas:settings:update",
  enginesList: "atlas:engines:list",
  downloadsList: "atlas:downloads:list",
  downloadsCreate: "atlas:downloads:create",
  downloadsPause: "atlas:downloads:pause",
  downloadsResume: "atlas:downloads:resume",
  downloadsRetry: "atlas:downloads:retry",
} as const;
