/**
 * Types shared by the Atlas desktop main, preload, and renderer processes.
 * The module intentionally carries types only, so no process bundles code
 * from another layer through it.
 */

export type EnginePreference = "auto" | "http" | "my-dl";

export type DownloadStatus = "pending" | "downloading" | "paused" | "completed" | "failed";

export interface ServiceDescriptor {
  port: number;
  token: string;
  pid: number;
  started_at: string;
}

export interface ServiceHealth {
  status: string;
  service: string;
  version: string;
  uptime_seconds: number;
}

export interface SettingsPayload {
  download_directory: string;
  max_concurrent_downloads: number;
  preferred_engine: EnginePreference;
  my_dl_executable: string | null;
  engine_choices: string[];
}

export interface SettingsUpdatePayload {
  download_directory?: string;
  max_concurrent_downloads?: number;
  preferred_engine?: EnginePreference;
  my_dl_executable?: string | null;
}

export interface EngineStatus {
  name: string;
  available: boolean;
}

export interface DownloadRecord {
  download_id: string;
  url: string;
  filename: string;
  status: DownloadStatus;
  priority: string;
  engine_name: string | null;
  received_bytes: number;
  total_bytes: number | null;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ServiceConnectionState {
  running: boolean;
  port: number | null;
  detail: string | null;
}

export interface ServiceErrorBody {
  code: string;
  message: string;
}

export interface AtlasBridge {
  getHealth(): Promise<ServiceHealth>;
  getConnectionState(): Promise<ServiceConnectionState>;
  getSettings(): Promise<SettingsPayload>;
  updateSettings(payload: SettingsUpdatePayload): Promise<SettingsPayload>;
  listEngines(): Promise<EngineStatus[]>;
  listDownloads(): Promise<DownloadRecord[]>;
  createDownload(url: string): Promise<DownloadRecord>;
  pauseDownload(downloadId: string): Promise<DownloadRecord>;
  resumeDownload(downloadId: string): Promise<DownloadRecord>;
  retryDownload(downloadId: string): Promise<DownloadRecord>;
}
