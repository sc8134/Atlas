/** Electron main process for the Atlas desktop shell. */

import { app, BrowserWindow, dialog, ipcMain, Menu, shell } from "electron";
import type { MenuItemConstructorOptions } from "electron";
import path from "node:path";
import { existsSync } from "node:fs";

import { AtlasIpc } from "./ipc";
import { ServiceClient } from "./serviceClient";
import { ServiceSupervisor, findRepositoryRoot } from "./serviceProcess";

const WINDOW_WIDTH = 1280;
const WINDOW_HEIGHT = 820;

let mainWindow: BrowserWindow | null = null;

function bundledServiceExecutable(): string | null {
  const candidates = [
    process.env.ATLAS_SERVICE_EXECUTABLE,
    path.join(process.resourcesPath ?? "", "atlas-service.exe"),
  ];
  return candidates.find((candidate) => candidate && existsSync(candidate)) ?? null;
}

function rendererEntry(): string {
  return path.join(__dirname, "..", "renderer", "index.html");
}

function preloadEntry(): string {
  return path.join(__dirname, "..", "preload", "preload.js");
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: WINDOW_WIDTH,
    height: WINDOW_HEIGHT,
    title: "Atlas",
    webPreferences: {
      preload: preloadEntry(),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    void shell.openExternal(url);
    return { action: "deny" };
  });
  mainWindow.webContents.on("did-finish-load", () => {
    console.log("[atlas] renderer finished loading");
  });
  void mainWindow.loadFile(rendererEntry());
}

function installApplicationMenu(): void {
  const template: MenuItemConstructorOptions[] = [
    {
      label: "File",
      submenu: [{ role: "quit" }],
    },
    { role: "editMenu" },
    {
      label: "View",
      submenu: [{ role: "reload" }, { role: "forceReload" }, { role: "toggleDevTools" }],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

async function bootstrap(): Promise<void> {
  const repositoryRoot = findRepositoryRoot(path.dirname(app.getAppPath()));
  const supervisor = new ServiceSupervisor({
    pythonCommand: process.env.ATLAS_PYTHON ?? "python",
    serviceExecutable: bundledServiceExecutable(),
    repositoryRoot,
    environment: process.env,
  });
  const descriptor = await supervisor.ensureRunning();
  console.log(`[atlas] service descriptor adopted on port ${descriptor.port}`);

  const client = new ServiceClient(descriptor);
  const ipc = new AtlasIpc(ipcMain, client, () => supervisor.activeDescriptor?.port ?? null);
  ipc.register();
  installApplicationMenu();
  createWindow();
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow !== null) {
      if (mainWindow.isMinimized()) {
        mainWindow.restore();
      }
      mainWindow.focus();
    }
  });

  app.whenReady().then(bootstrap).catch((error: unknown) => {
    dialog.showErrorBox(
      "Atlas failed to start",
      error instanceof Error ? error.message : String(error),
    );
    app.quit();
  });

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });

  app.on("window-all-closed", () => {
    // The background service keeps downloads running after the window closes,
    // matching the Atlas product contract for the foundation layer.
  });
}
