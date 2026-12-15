/** Discovery of the running Atlas service through its descriptor file. */

import { readFileSync } from "node:fs";
import path from "node:path";

import type { ServiceDescriptor } from "@atlas/shared";

const DATA_FOLDER_NAME = "AtlasAI";
const DESCRIPTOR_FILE_NAME = "service.json";

export function serviceDescriptorPath(): string {
  const base = process.env.ATLAS_DATA_DIRECTORY ?? stateRoot();
  return path.join(base, DESCRIPTOR_FILE_NAME);
}

export function serviceBaseUrl(descriptor: ServiceDescriptor): string {
  return `http://127.0.0.1:${descriptor.port}`;
}

export function parseServiceDescriptor(text: string): ServiceDescriptor | null {
  let payload: unknown;
  try {
    payload = JSON.parse(text);
  } catch {
    return null;
  }
  if (!isRecord(payload)) {
    return null;
  }
  const { port, token, pid, started_at } = payload;
  if (!Number.isInteger(port) || typeof port !== "number" || port < 1 || port > 65535) {
    return null;
  }
  if (typeof token !== "string" || token.length === 0) {
    return null;
  }
  if (!Number.isInteger(pid) || typeof pid !== "number" || pid < 1) {
    return null;
  }
  if (typeof started_at !== "string" || started_at.length === 0) {
    return null;
  }
  return { port, token, pid, started_at };
}

export function readServiceDescriptor(filePath: string): ServiceDescriptor | null {
  try {
    return parseServiceDescriptor(readFileSync(filePath, "utf8"));
  } catch {
    return null;
  }
}

export function isProcessAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    return (error as NodeJS.ErrnoException).code === "EPERM";
  }
}

function stateRoot(): string {
  const localAppData = process.env.LOCALAPPDATA;
  if (localAppData && localAppData.length > 0) {
    return path.join(localAppData, DATA_FOLDER_NAME);
  }
  const home = process.env.USERPROFILE ?? process.env.HOME ?? process.cwd();
  return path.join(home, DATA_FOLDER_NAME);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}
