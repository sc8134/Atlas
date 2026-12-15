import { describe, expect, it } from "vitest";

import type { DownloadRecord, ServiceHealth } from "@atlas/shared";

import { ServiceClient, ServiceRequestError } from "../src/main/serviceClient";

const DESCRIPTOR = { port: 53123, token: "token-value", pid: 4242, started_at: "s" };

const HEALTH: ServiceHealth = {
  status: "ok",
  service: "atlas-service",
  version: "0.1.0",
  uptime_seconds: 3.5,
};

const DOWNLOAD: DownloadRecord = {
  download_id: "abc",
  url: "http://atlas.test/file.bin",
  filename: "file.bin",
  status: "completed",
  priority: "normal",
  engine_name: "http",
  received_bytes: 12,
  total_bytes: 12,
  error: null,
  created_at: "2025-09-12T10:00:00+00:00",
  updated_at: "2025-09-12T10:00:01+00:00",
};

function jsonResponse(status: number, payload: unknown): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("service client", () => {
  it("sends authorized requests and validates payloads", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const client = new ServiceClient(DESCRIPTOR, async (url, init) => {
      calls.push({ url, init });
      return jsonResponse(200, HEALTH);
    });
    await expect(client.getHealth()).resolves.toEqual(HEALTH);
    expect(calls[0].url).toBe("http://127.0.0.1:53123/healthz");
    expect((calls[0].init.headers as Record<string, string>).Authorization).toBe(
      "Bearer token-value",
    );
  });

  it("maps error envelopes to typed failures", async () => {
    const client = new ServiceClient(DESCRIPTOR, async () =>
      jsonResponse(404, { error: { code: "download_not_found", message: "missing" } }),
    );
    const failure = client.getSettings();
    await expect(failure).rejects.toBeInstanceOf(ServiceRequestError);
    await failure.catch((error: ServiceRequestError) => {
      expect(error.code).toBe("download_not_found");
      expect(error.message).toBe("missing");
      expect(error.statusCode).toBe(404);
    });
  });

  it("rejects payloads with an unexpected shape", async () => {
    const client = new ServiceClient(DESCRIPTOR, async () => jsonResponse(200, { wrong: true }));
    await expect(client.getHealth()).rejects.toThrow("unexpected shape");
  });

  it("posts download actions with encoded identifiers", async () => {
    const calls: Array<{ url: string; init: RequestInit }> = [];
    const client = new ServiceClient(DESCRIPTOR, async (url, init) => {
      calls.push({ url, init });
      return jsonResponse(200, DOWNLOAD);
    });
    await expect(client.pauseDownload("a b/1")).resolves.toEqual(DOWNLOAD);
    expect(calls[0].url).toBe("http://127.0.0.1:53123/api/v1/downloads/a%20b%2F1/pause");
    expect(calls[0].init.method).toBe("POST");
  });

  it("reports network failures as service errors", async () => {
    const client = new ServiceClient(DESCRIPTOR, async () => {
      throw new Error("connection refused");
    });
    const attempt = client.listEngines();
    await expect(attempt).rejects.toBeInstanceOf(ServiceRequestError);
    await attempt.catch((error: ServiceRequestError) => {
      expect(error.code).toBe("network_error");
      expect(error.message).toBe("connection refused");
    });
  });
});
