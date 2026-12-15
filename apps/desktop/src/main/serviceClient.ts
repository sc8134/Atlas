/** Typed HTTP client the Electron main process uses to talk to the service. */

import type {
  DownloadRecord,
  EngineStatus,
  ServiceDescriptor,
  ServiceHealth,
  SettingsPayload,
  SettingsUpdatePayload,
} from "@atlas/shared";

import { serviceBaseUrl } from "./runtimeInfo";

const REQUEST_TIMEOUT_MS = 8000;

export class ServiceRequestError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly statusCode: number,
  ) {
    super(message);
    this.name = "ServiceRequestError";
  }
}

type FetchLike = (url: string, init: RequestInit) => Promise<Response>;

export class ServiceClient {
  constructor(
    private readonly descriptor: ServiceDescriptor,
    private readonly fetchImpl: FetchLike = defaultFetch,
    private readonly timeoutMs: number = REQUEST_TIMEOUT_MS,
  ) {}

  async getHealth(): Promise<ServiceHealth> {
    return this.requestJson("/healthz", { method: "GET" }, asServiceHealth);
  }

  async getSettings(): Promise<SettingsPayload> {
    return this.requestJson("/api/v1/settings", { method: "GET" }, asSettings);
  }

  async updateSettings(payload: SettingsUpdatePayload): Promise<SettingsPayload> {
    return this.requestJson(
      "/api/v1/settings",
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      asSettings,
    );
  }

  async listEngines(): Promise<EngineStatus[]> {
    return this.requestJson("/api/v1/engines", { method: "GET" }, asEngineList);
  }

  async listDownloads(): Promise<DownloadRecord[]> {
    return this.requestJson("/api/v1/downloads", { method: "GET" }, asDownloadList);
  }

  async createDownload(url: string): Promise<DownloadRecord> {
    return this.requestJson(
      "/api/v1/downloads",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      },
      asDownloadRecord,
    );
  }

  async pauseDownload(downloadId: string): Promise<DownloadRecord> {
    return this.postDownloadAction(downloadId, "pause");
  }

  async resumeDownload(downloadId: string): Promise<DownloadRecord> {
    return this.postDownloadAction(downloadId, "resume");
  }

  async retryDownload(downloadId: string): Promise<DownloadRecord> {
    return this.postDownloadAction(downloadId, "retry");
  }

  private async postDownloadAction(
    downloadId: string,
    action: "pause" | "resume" | "retry",
  ): Promise<DownloadRecord> {
    return this.requestJson(
      `/api/v1/downloads/${encodeURIComponent(downloadId)}/${action}`,
      { method: "POST" },
      asDownloadRecord,
    );
  }

  private async requestJson<T>(
    servicePath: string,
    init: RequestInit,
    validate: (value: unknown) => T,
  ): Promise<T> {
    const url = `${serviceBaseUrl(this.descriptor)}${servicePath}`;
    let response: Response;
    try {
      response = await this.fetchImpl(url, {
        ...init,
        headers: {
          ...(init.headers ?? {}),
          Authorization: `Bearer ${this.descriptor.token}`,
        },
        signal: AbortSignal.timeout(this.timeoutMs),
      });
    } catch (error) {
      throw new ServiceRequestError("network_error", describe(error), 0);
    }
    const payload: unknown = await readJson(response);
    if (!response.ok) {
      const body = extractErrorBody(payload);
      throw new ServiceRequestError(body?.code ?? "http_error", body?.message ?? response.statusText, response.status);
    }
    return validate(payload);
  }
}

async function defaultFetch(url: string, init: RequestInit): Promise<Response> {
  return fetch(url, init);
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function extractErrorBody(payload: unknown): { code: string; message: string } | null {
  if (!isRecord(payload) || !isRecord(payload.error)) {
    return null;
  }
  const code = payload.error.code;
  const message = payload.error.message;
  if (typeof code !== "string" || typeof message !== "string") {
    return null;
  }
  return { code, message };
}

function describe(error: unknown): string {
  if (error instanceof Error) {
    return error.message;
  }
  return "the Atlas service could not be reached";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function asServiceHealth(value: unknown): ServiceHealth {
  assertRecord(value, "health");
  const { status, service, version, uptime_seconds } = value;
  if (
    typeof status !== "string" ||
    typeof service !== "string" ||
    typeof version !== "string" ||
    typeof uptime_seconds !== "number"
  ) {
    throw new ServiceRequestError("invalid_payload", "health payload has unexpected shape", 200);
  }
  return { status, service, version, uptime_seconds };
}

function asSettings(value: unknown): SettingsPayload {
  assertRecord(value, "settings");
  const {
    download_directory,
    max_concurrent_downloads,
    preferred_engine,
    my_dl_executable,
    engine_choices,
  } = value;
  if (
    typeof download_directory !== "string" ||
    typeof max_concurrent_downloads !== "number" ||
    typeof preferred_engine !== "string" ||
    (my_dl_executable !== null && typeof my_dl_executable !== "string") ||
    !Array.isArray(engine_choices) ||
    engine_choices.some((entry) => typeof entry !== "string")
  ) {
    throw new ServiceRequestError("invalid_payload", "settings payload has unexpected shape", 200);
  }
  return {
    download_directory,
    max_concurrent_downloads,
    preferred_engine: preferred_engine as SettingsPayload["preferred_engine"],
    my_dl_executable,
    engine_choices,
  };
}

function asEngineList(value: unknown): EngineStatus[] {
  if (!Array.isArray(value)) {
    throw new ServiceRequestError("invalid_payload", "engine payload has unexpected shape", 200);
  }
  return value.map((entry) => {
    assertRecord(entry, "engine entry");
    if (typeof entry.name !== "string" || typeof entry.available !== "boolean") {
      throw new ServiceRequestError("invalid_payload", "engine entry has unexpected shape", 200);
    }
    return { name: entry.name, available: entry.available };
  });
}

function asDownloadList(value: unknown): DownloadRecord[] {
  if (!Array.isArray(value)) {
    throw new ServiceRequestError("invalid_payload", "download payload has unexpected shape", 200);
  }
  return value.map(asDownloadRecord);
}

function asDownloadRecord(value: unknown): DownloadRecord {
  assertRecord(value, "download");
  const {
    download_id,
    url,
    filename,
    status,
    priority,
    engine_name,
    received_bytes,
    total_bytes,
    error,
    created_at,
    updated_at,
  } = value;
  if (
    typeof download_id !== "string" ||
    typeof url !== "string" ||
    typeof filename !== "string" ||
    typeof status !== "string" ||
    typeof priority !== "string" ||
    (engine_name !== null && typeof engine_name !== "string") ||
    typeof received_bytes !== "number" ||
    (total_bytes !== null && typeof total_bytes !== "number") ||
    (error !== null && typeof error !== "string") ||
    typeof created_at !== "string" ||
    typeof updated_at !== "string"
  ) {
    throw new ServiceRequestError("invalid_payload", "download payload has unexpected shape", 200);
  }
  return {
    download_id,
    url,
    filename,
    status: status as DownloadRecord["status"],
    priority,
    engine_name,
    received_bytes,
    total_bytes,
    error,
    created_at,
    updated_at,
  };
}

function assertRecord(
  value: unknown,
  label: string,
): asserts value is Record<string, unknown> {
  if (!isRecord(value)) {
    throw new ServiceRequestError("invalid_payload", `${label} payload has unexpected shape`, 200);
  }
}
