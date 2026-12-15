/** IPC surface bridging the renderer to the service client. */

import type { IpcMain } from "electron";

import type { ServiceConnectionState, SettingsUpdatePayload } from "@atlas/shared";

import { ATLAS_IPC } from "../shared/ipcChannels";
import { ServiceClient, ServiceRequestError } from "./serviceClient";

export class AtlasIpc {
  constructor(
    private readonly ipc: IpcMain,
    private readonly client: ServiceClient,
    private readonly connectionPort: () => number | null,
  ) {}

  register(): void {
    this.ipc.handle(ATLAS_IPC.connectionState, () => this.connectionState());
    this.ipc.handle(ATLAS_IPC.health, () => this.client.getHealth());
    this.ipc.handle(ATLAS_IPC.settingsGet, () => this.client.getSettings());
    this.ipc.handle(
      ATLAS_IPC.settingsUpdate,
      (_event, payload: SettingsUpdatePayload) => this.client.updateSettings(payload),
    );
    this.ipc.handle(ATLAS_IPC.enginesList, () => this.client.listEngines());
    this.ipc.handle(ATLAS_IPC.downloadsList, () => this.client.listDownloads());
    this.ipc.handle(ATLAS_IPC.downloadsCreate, (_event, url: string) =>
      this.client.createDownload(url),
    );
    this.ipc.handle(ATLAS_IPC.downloadsPause, (_event, downloadId: string) =>
      this.client.pauseDownload(downloadId),
    );
    this.ipc.handle(ATLAS_IPC.downloadsResume, (_event, downloadId: string) =>
      this.client.resumeDownload(downloadId),
    );
    this.ipc.handle(ATLAS_IPC.downloadsRetry, (_event, downloadId: string) =>
      this.client.retryDownload(downloadId),
    );
  }

  private async connectionState(): Promise<ServiceConnectionState> {
    const port = this.connectionPort();
    if (port === null) {
      return { running: false, port: null, detail: "the Atlas service is not running" };
    }
    try {
      const health = await this.client.getHealth();
      return {
        running: health.status === "ok",
        port,
        detail: `version ${health.version}, uptime ${Math.round(health.uptime_seconds)}s`,
      };
    } catch (error) {
      return {
        running: false,
        port,
        detail: error instanceof ServiceRequestError ? error.message : String(error),
      };
    }
  }
}
