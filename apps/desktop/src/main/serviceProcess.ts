/** Launching or adopting the Atlas background service from the desktop shell. */

import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

import type { ServiceDescriptor } from "@atlas/shared";

import {
  isProcessAlive,
  readServiceDescriptor,
  serviceDescriptorPath,
} from "./runtimeInfo";

const STARTUP_TIMEOUT_MS = 45000;
const STARTUP_POLL_INTERVAL_MS = 250;

export interface SupervisorOptions {
  descriptorPath?: string;
  pythonCommand: string;
  serviceExecutable: string | null;
  repositoryRoot: string | null;
  environment: NodeJS.ProcessEnv;
}

export class ServiceSupervisor {
  private descriptor: ServiceDescriptor | null = null;

  constructor(private readonly options: SupervisorOptions) {}

  get activeDescriptor(): ServiceDescriptor | null {
    return this.descriptor;
  }

  async ensureRunning(): Promise<ServiceDescriptor> {
    const descriptorPath = this.options.descriptorPath ?? serviceDescriptorPath();
    const existing = readServiceDescriptor(descriptorPath);
    if (existing !== null && isProcessAlive(existing.pid)) {
      this.descriptor = existing;
      return existing;
    }
    await startService(this.options, descriptorPath);
    const started = await waitForDescriptor(descriptorPath);
    this.descriptor = started;
    return started;
  }
}

export function findRepositoryRoot(startDir: string): string | null {
  let current = path.resolve(startDir);
  while (true) {
    if (
      existsSync(path.join(current, "pyproject.toml")) &&
      existsSync(path.join(current, "apps", "api"))
    ) {
      return current;
    }
    const parent = path.dirname(current);
    if (parent === current) {
      return null;
    }
    current = parent;
  }
}

export function buildServiceEnvironment(
  environment: NodeJS.ProcessEnv,
  repositoryRoot: string,
): NodeJS.ProcessEnv {
  const pythonPathEntries = [
    path.join(repositoryRoot, "apps", "api"),
    path.join(repositoryRoot, "packages", "my-engine"),
    path.join(repositoryRoot, "packages", "my-dl"),
  ];
  const existing = environment.PYTHONPATH ? environment.PYTHONPATH.split(path.delimiter) : [];
  return {
    ...environment,
    PYTHONPATH: [...pythonPathEntries, ...existing].join(path.delimiter),
  };
}

function startService(options: SupervisorOptions, descriptorPath: string): void {
  if (options.serviceExecutable !== null && existsSync(options.serviceExecutable)) {
    spawn(options.serviceExecutable, {
      cwd: path.dirname(options.serviceExecutable),
      detached: true,
      stdio: "ignore",
      env: { ...options.environment, ATLAS_DATA_DIRECTORY: path.dirname(descriptorPath) },
    }).unref();
    return;
  }
  if (options.repositoryRoot === null) {
    throw new Error("Atlas service executable not found and repository root is unknown");
  }
  spawn(options.pythonCommand, ["-m", "atlas_service"], {
    cwd: options.repositoryRoot,
    detached: true,
    stdio: "ignore",
    env: buildServiceEnvironment(options.environment, options.repositoryRoot),
  }).unref();
}

async function waitForDescriptor(descriptorPath: string): Promise<ServiceDescriptor> {
  const deadline = Date.now() + STARTUP_TIMEOUT_MS;
  while (Date.now() < deadline) {
    const descriptor = readServiceDescriptor(descriptorPath);
    if (descriptor !== null && isProcessAlive(descriptor.pid)) {
      return descriptor;
    }
    await delay(STARTUP_POLL_INTERVAL_MS);
  }
  throw new Error("the Atlas service did not publish its descriptor in time");
}

function delay(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}
