/** Preload script exposing the typed Atlas bridge to the renderer. */

import { contextBridge, ipcRenderer } from "electron";

import type { AtlasBridge } from "@atlas/shared";

import { ATLAS_IPC } from "../shared/ipcChannels";

const bridge: AtlasBridge = {
  getHealth: () => ipcRenderer.invoke(ATLAS_IPC.health),
  getConnectionState: () => ipcRenderer.invoke(ATLAS_IPC.connectionState),
  getSettings: () => ipcRenderer.invoke(ATLAS_IPC.settingsGet),
  updateSettings: (payload) => ipcRenderer.invoke(ATLAS_IPC.settingsUpdate, payload),
  listEngines: () => ipcRenderer.invoke(ATLAS_IPC.enginesList),
  listDownloads: () => ipcRenderer.invoke(ATLAS_IPC.downloadsList),
  createDownload: (url) => ipcRenderer.invoke(ATLAS_IPC.downloadsCreate, url),
  pauseDownload: (downloadId) => ipcRenderer.invoke(ATLAS_IPC.downloadsPause, downloadId),
  resumeDownload: (downloadId) => ipcRenderer.invoke(ATLAS_IPC.downloadsResume, downloadId),
  retryDownload: (downloadId) => ipcRenderer.invoke(ATLAS_IPC.downloadsRetry, downloadId),
};

contextBridge.exposeInMainWorld("atlas", bridge);
