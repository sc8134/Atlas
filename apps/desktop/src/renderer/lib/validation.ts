/** Validation rules shared by the settings and new download forms. */

import type { SettingsUpdatePayload } from "@atlas/shared";

const MIN_CONCURRENCY = 1;
const MAX_CONCURRENCY = 8;

export interface SettingsFormValues {
  downloadDirectory: string;
  maxConcurrent: string;
  preferredEngine: string;
  myDlExecutable: string;
}

export type FormIssues = Partial<Record<keyof SettingsFormValues, string>>;

export function settingsIssues(
  values: SettingsFormValues,
  engineChoices: readonly string[],
): FormIssues {
  const issues: FormIssues = {};
  if (values.downloadDirectory.trim().length === 0) {
    issues.downloadDirectory = "a download directory is required";
  }
  const concurrency = Number.parseInt(values.maxConcurrent, 10);
  if (!Number.isInteger(concurrency) || concurrency < MIN_CONCURRENCY || concurrency > MAX_CONCURRENCY) {
    issues.maxConcurrent = `parallel downloads must be between ${MIN_CONCURRENCY} and ${MAX_CONCURRENCY}`;
  }
  const allowedEngines = new Set<string>(["auto", ...engineChoices]);
  if (!allowedEngines.has(values.preferredEngine)) {
    issues.preferredEngine = "choose one of the offered engines";
  }
  return issues;
}

export function settingsUpdateFromValues(
  values: SettingsFormValues,
): SettingsUpdatePayload {
  return {
    download_directory: values.downloadDirectory.trim(),
    max_concurrent_downloads: Number.parseInt(values.maxConcurrent, 10),
    preferred_engine: enginePreferenceFrom(values.preferredEngine),
    my_dl_executable: values.myDlExecutable.trim().length === 0 ? null : values.myDlExecutable.trim(),
  };
}

export function downloadUrlIssue(url: string): string | null {
  const trimmed = url.trim();
  if (trimmed.length === 0) {
    return "a download URL is required";
  }
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return "the URL could not be parsed";
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return "only http and https URLs can be downloaded";
  }
  return null;
}

function enginePreferenceFrom(value: string): SettingsUpdatePayload["preferred_engine"] {
  if (value === "http" || value === "my-dl") {
    return value;
  }
  return "auto";
}
