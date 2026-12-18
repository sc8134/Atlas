/**
 * HTTP client for the Atlas service API.
 *
 * All requests go to window.location.origin so the same code runs inside the
 * pywebview window and in a plain browser tab during development. Auth uses the
 * HttpOnly session cookie set by the /ui/start handoff; no token is embedded
 * in this file.
 */

export interface ApiError {
  code: string
  message: string
}

export class AtlasApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'AtlasApiError'
    this.status = status
    this.code = code
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${window.location.origin}${path}`
  const response = await fetch(url, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...init?.headers },
    ...init,
  })
  if (!response.ok) {
    let code = 'api_error'
    let message = `HTTP ${response.status}`
    try {
      const body = (await response.json()) as { error?: ApiError }
      if (body.error) {
        code = body.error.code
        message = body.error.message
      }
    } catch {
      // keep defaults
    }
    throw new AtlasApiError(response.status, code, message)
  }
  if (response.status === 204) {
    return undefined as unknown as T
  }
  return response.json() as Promise<T>
}

// --- Types ----------------------------------------------------------------

export interface ServiceHealth {
  status: string
  service: string
  version: string
  uptime_seconds: number
}

export type DownloadPriority = 'low' | 'normal' | 'high' | 'critical'

export interface DownloadItem {
  download_id: string
  url: string
  filename: string
  status: string
  priority: DownloadPriority
  engine_name: string | null
  received_bytes: number
  total_bytes: number | null
  error: string | null
  created_at: string
  updated_at: string
  speed_bytes_per_second: number
  eta_seconds: number | null
  format_option: string | null
}

export interface DownloadProgress {
  download_id: string
  status: string
  received_bytes: number
  total_bytes: number | null
  speed_bytes_per_second: number
  eta_seconds: number | null
}

export interface EngineStatus {
  name: string
  available: boolean
  capabilities: string[]
}

export interface Settings {
  download_directory: string
  max_concurrent_downloads: number
  preferred_engine: string
  my_dl_executable: string | null
  engine_choices: string[]
  global_speed_limit_bytes: number
  per_download_speed_limit_bytes: number
  max_retries: number
  chunk_count: number
  organize_by_category: boolean
  verify_checksums: boolean
}

export interface SettingsUpdate {
  download_directory?: string
  max_concurrent_downloads?: number
  preferred_engine?: string
  my_dl_executable?: string | null
  global_speed_limit_bytes?: number
  per_download_speed_limit_bytes?: number
  max_retries?: number
  chunk_count?: number
  organize_by_category?: boolean
  verify_checksums?: boolean
}

export interface CreateDownloadPayload {
  url: string
  priority?: DownloadPriority
  format_option?: string | null
}

// --- Health ---------------------------------------------------------------

export function fetchHealth(): Promise<ServiceHealth> {
  return request<ServiceHealth>('/healthz')
}

// --- Downloads ------------------------------------------------------------

export function listDownloads(status?: string): Promise<DownloadItem[]> {
  const query = status ? `?status=${encodeURIComponent(status)}` : ''
  return request<DownloadItem[]>(`/api/v1/downloads${query}`)
}

export function createDownload(payload: CreateDownloadPayload): Promise<DownloadItem> {
  return request<DownloadItem>('/api/v1/downloads', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getDownload(id: string): Promise<DownloadItem> {
  return request<DownloadItem>(`/api/v1/downloads/${id}`)
}

export function getProgress(id: string): Promise<DownloadProgress> {
  return request<DownloadProgress>(`/api/v1/downloads/${id}/progress`)
}

export function pauseDownload(id: string): Promise<DownloadItem> {
  return request<DownloadItem>(`/api/v1/downloads/${id}/pause`, { method: 'POST' })
}

export function resumeDownload(id: string): Promise<DownloadItem> {
  return request<DownloadItem>(`/api/v1/downloads/${id}/resume`, { method: 'POST' })
}

export function cancelDownload(id: string): Promise<DownloadItem> {
  return request<DownloadItem>(`/api/v1/downloads/${id}/cancel`, { method: 'POST' })
}

export function retryDownload(id: string): Promise<DownloadItem> {
  return request<DownloadItem>(`/api/v1/downloads/${id}/retry`, { method: 'POST' })
}

export function deleteDownload(id: string): Promise<void> {
  return request<void>(`/api/v1/downloads/${id}`, { method: 'DELETE' })
}

export function openFolder(id: string): Promise<void> {
  return request<void>(`/api/v1/downloads/${id}/open-folder`)
}

// --- Engines --------------------------------------------------------------

export function listEngines(): Promise<EngineStatus[]> {
  return request<EngineStatus[]>('/api/v1/engines')
}

export function refreshEngines(): Promise<{ message: string; engines: EngineStatus[] }> {
  return request<{ message: string; engines: EngineStatus[] }>('/api/v1/engines/refresh')
}

// --- Queue ----------------------------------------------------------------

export interface QueueMetrics {
  active_workers: number
  queued_items: number
  average_wait_seconds: number
}

export function getQueueMetrics(): Promise<QueueMetrics> {
  return request<QueueMetrics>('/api/v1/queue/metrics')
}

export function pauseAllDownloads(): Promise<{ affected: number; message: string }> {
  return request<{ affected: number; message: string }>('/api/v1/queue/pause-all', { method: 'POST' })
}

export function resumeAllDownloads(): Promise<{ affected: number; message: string }> {
  return request<{ affected: number; message: string }>('/api/v1/queue/resume-all', { method: 'POST' })
}

export function clearQueue(): Promise<{ affected: number; message: string }> {
  return request<{ affected: number; message: string }>('/api/v1/queue/clear', { method: 'POST' })
}

// --- Settings -------------------------------------------------------------

export function fetchSettings(): Promise<Settings> {
  return request<Settings>('/api/v1/settings')
}

export function updateSettings(patch: SettingsUpdate): Promise<Settings> {
  return request<Settings>('/api/v1/settings', {
    method: 'PUT',
    body: JSON.stringify(patch),
  })
}

// --- Agents ---------------------------------------------------------------

export interface AgentHealthInfo {
  name: string
  description: string
  version: string
  status: 'healthy' | 'degraded' | 'failed'
  last_check: string
  metrics: Record<string, unknown>
}

export interface BusStats {
  total_published: number
  total_delivered: number
  total_dead_letters: number
  active_topics: string[]
  topic_counts: Record<string, number>
}

export function listAgents(): Promise<AgentHealthInfo[]> {
  return request<AgentHealthInfo[]>('/api/v1/agents')
}

export function getAgentHealth(name: string): Promise<AgentHealthInfo> {
  return request<AgentHealthInfo>(`/api/v1/agents/${name}/health`)
}

export function restartAgent(name: string): Promise<{ status: string; agent: string }> {
  return request<{ status: string; agent: string }>(`/api/v1/agents/${name}/restart`, {
    method: 'POST',
  })
}

export function getBusStats(): Promise<BusStats> {
  return request<BusStats>('/api/v1/agents/bus/stats')
}
