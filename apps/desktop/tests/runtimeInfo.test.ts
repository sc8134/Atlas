import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { describe, expect, it } from "vitest";

import {
  parseServiceDescriptor,
  readServiceDescriptor,
  serviceBaseUrl,
  serviceDescriptorPath,
} from "../src/main/runtimeInfo";

const VALID_DESCRIPTOR = JSON.stringify({
  port: 53123,
  token: "token-value",
  pid: 4242,
  started_at: "2025-09-12T10:00:00+00:00",
});

describe("service descriptor parsing", () => {
  it("accepts a well formed descriptor", () => {
    const descriptor = parseServiceDescriptor(VALID_DESCRIPTOR);
    expect(descriptor).toEqual({
      port: 53123,
      token: "token-value",
      pid: 4242,
      started_at: "2025-09-12T10:00:00+00:00",
    });
  });

  it("builds the loopback base url from a descriptor", () => {
    expect(
      serviceBaseUrl({ port: 53123, token: "t", pid: 1, started_at: "s" }),
    ).toBe("http://127.0.0.1:53123");
  });

  it("rejects malformed or incomplete descriptors", () => {
    expect(parseServiceDescriptor("not json")).toBeNull();
    expect(parseServiceDescriptor(JSON.stringify({ port: 0, token: "t", pid: 1 }))).toBeNull();
    expect(
      parseServiceDescriptor(JSON.stringify({ port: 70000, token: "t", pid: 1, started_at: "s" })),
    ).toBeNull();
    expect(parseServiceDescriptor(JSON.stringify({ port: 80, token: "", pid: 1, started_at: "s" }))).toBeNull();
    expect(
      parseServiceDescriptor(JSON.stringify({ port: 80, token: "t", pid: 1.5, started_at: "s" })),
    ).toBeNull();
    expect(parseServiceDescriptor(JSON.stringify([1, 2, 3]))).toBeNull();
  });

  it("honours the environment override for the state directory", () => {
    const previous = process.env.ATLAS_DATA_DIRECTORY;
    process.env.ATLAS_DATA_DIRECTORY = path.join("D:", "atlas-state");
    try {
      expect(serviceDescriptorPath()).toBe(path.join("D:", "atlas-state", "service.json"));
    } finally {
      if (previous === undefined) {
        delete process.env.ATLAS_DATA_DIRECTORY;
      } else {
        process.env.ATLAS_DATA_DIRECTORY = previous;
      }
    }
  });

  it("returns null for missing or corrupt descriptor files", () => {
    const directory = mkdtempSync(path.join(tmpdir(), "atlas-runtime-"));
    expect(readServiceDescriptor(path.join(directory, "absent.json"))).toBeNull();

    const corrupt = path.join(directory, "corrupt.json");
    writeFileSync(corrupt, "{ broken", "utf8");
    expect(readServiceDescriptor(corrupt)).toBeNull();

    const valid = path.join(directory, "valid.json");
    writeFileSync(valid, VALID_DESCRIPTOR, "utf8");
    expect(readServiceDescriptor(valid)?.port).toBe(53123);
  });
});
