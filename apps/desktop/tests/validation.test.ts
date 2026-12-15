import { describe, expect, it } from "vitest";

import {
  downloadUrlIssue,
  settingsIssues,
  settingsUpdateFromValues,
} from "../src/renderer/lib/validation";
import { formatBytes, formatProgress, progressPercent } from "../src/renderer/lib/format";

const ENGINE_CHOICES = ["my-dl", "http"];

const VALID_VALUES = {
  downloadDirectory: "C:/Downloads",
  maxConcurrent: "3",
  preferredEngine: "auto",
  myDlExecutable: "",
};

describe("settings form validation", () => {
  it("accepts a complete valid form", () => {
    expect(settingsIssues(VALID_VALUES, ENGINE_CHOICES)).toEqual({});
  });

  it("flags a missing directory and out of range concurrency", () => {
    const issues = settingsIssues(
      { ...VALID_VALUES, downloadDirectory: "   ", maxConcurrent: "9" },
      ENGINE_CHOICES,
    );
    expect(issues.downloadDirectory).toContain("required");
    expect(issues.maxConcurrent).toContain("between 1 and 8");
  });

  it("flags an engine that is not offered", () => {
    const issues = settingsIssues(
      { ...VALID_VALUES, preferredEngine: "aria2" },
      ENGINE_CHOICES,
    );
    expect(issues.preferredEngine).toContain("offered engines");
  });

  it("maps form values onto the settings update payload", () => {
    expect(settingsUpdateFromValues(VALID_VALUES)).toEqual({
      download_directory: "C:/Downloads",
      max_concurrent_downloads: 3,
      preferred_engine: "auto",
      my_dl_executable: null,
    });
    expect(
      settingsUpdateFromValues({ ...VALID_VALUES, preferredEngine: "my-dl", myDlExecutable: " C:/tools/my-dl.exe " }),
    ).toMatchObject({ preferred_engine: "my-dl", my_dl_executable: "C:/tools/my-dl.exe" });
  });
});

describe("download url validation", () => {
  it("accepts http and https urls", () => {
    expect(downloadUrlIssue("https://atlas.test/file.iso")).toBeNull();
    expect(downloadUrlIssue("http://127.0.0.1:8080/payload.bin")).toBeNull();
  });

  it("rejects empty, unparsable, and unsupported schemes", () => {
    expect(downloadUrlIssue("   ")).toContain("required");
    expect(downloadUrlIssue("atlas.test/file")).toContain("parsed");
    expect(downloadUrlIssue("ftp://atlas.test/file")).toContain("http and https");
  });
});

describe("progress formatting", () => {
  it("formats byte counts and progress pairs", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
    expect(formatProgress(10, null)).toBe("10 B");
    expect(formatProgress(512, 1024)).toBe("512 B of 1.0 KB");
    expect(progressPercent(512, 1024)).toBe(50);
    expect(progressPercent(10, null)).toBe(0);
  });
});
