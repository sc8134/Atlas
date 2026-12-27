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
      const body = (await response.json()) as { error?: ApiError | string }
      if (body.error) {
        if (typeof body.error === 'string') {
          message = body.error
        } else {
          code = body.error.code
          message = body.error.message
        }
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
  enable_cloud_ai?: boolean
  enable_bt_seeding?: boolean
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
  enable_cloud_ai?: boolean
  enable_bt_seeding?: boolean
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

export function browseFolder(): Promise<{ path: string }> {
  return request<{ path: string }>('/api/v1/settings/browse-folder', { method: 'POST' })
}

// --- Media library --------------------------------------------------------

export interface MediaItem {
  id: string
  file_path: string
  filename: string
  media_type: 'video' | 'audio' | 'image' | 'document' | 'archive' | 'other'
  file_size_bytes: number
  created_at: string
  download_id: string | null
  duration_seconds: number | null
  codec: string | null
  resolution: string | null
  bitrate_kbps: number | null
  thumbnail_path: string | null
}

export interface ConversionJobStatus {
  id: string
  media_item_id: string
  target_format: string
  target_resolution: string | null
  target_bitrate: number | null
  status: 'pending' | 'running' | 'completed' | 'failed'
  progress_percent: number
  output_path: string | null
  error: string | null
  created_at: string
}

export interface MediaAnalytics {
  total_media_items: number
  media_by_type: Record<string, number>
  total_media_size_bytes: number
  conversion_count: number
}

export function listMedia(params?: {
  type?: string
  search?: string
  limit?: number
  offset?: number
}): Promise<MediaItem[]> {
  const q = new URLSearchParams()
  if (params?.type) q.set('type', params.type)
  if (params?.search) q.set('search', params.search)
  if (params?.limit != null) q.set('limit', String(params.limit))
  if (params?.offset != null) q.set('offset', String(params.offset))
  const qs = q.toString()
  return request<MediaItem[]>(`/api/v1/media${qs ? `?${qs}` : ''}`)
}

export function getMediaItem(id: string): Promise<MediaItem> {
  return request<MediaItem>(`/api/v1/media/${id}`)
}

export function deleteMediaItem(id: string): Promise<void> {
  return request<void>(`/api/v1/media/${id}`, { method: 'DELETE' })
}

export function requestConversion(
  id: string,
  payload: { target_format: string; target_resolution?: string; target_bitrate_kbps?: number },
): Promise<{ job_id: string; status: string }> {
  return request<{ job_id: string; status: string }>(`/api/v1/media/${id}/convert`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getConversionJob(jobId: string): Promise<ConversionJobStatus> {
  return request<ConversionJobStatus>(`/api/v1/media/convert/${jobId}`)
}

export function scanMedia(directory?: string): Promise<{ scanned: number; directory: string }> {
  return request<{ scanned: number; directory: string }>('/api/v1/media/scan', {
    method: 'POST',
    body: JSON.stringify({ directory: directory ?? null }),
  })
}

export function getMediaAnalytics(): Promise<MediaAnalytics> {
  return request<MediaAnalytics>('/api/v1/analytics/media')
}

export interface StorageAnalytics {
  download_directory: string
  total_bytes: number
  free_bytes: number
  used_bytes: number
  media_library_bytes: number
}

export function getStorageAnalytics(): Promise<StorageAnalytics> {
  return request<StorageAnalytics>('/api/v1/analytics/storage')
}

export interface AgentSearchResult {
  title: string
  url: string
  snippet: string
  source: string
  thumbnail?: string
  duration?: string
  view_count?: number
}

export interface AgentSearchResponse {
  query: string
  results: AgentSearchResult[]
}

export function searchContent(query: string, source: string = 'all'): Promise<AgentSearchResponse> {
  const qs = new URLSearchParams({ q: query, source })
  return request<AgentSearchResponse>(`/api/v1/search?${qs.toString()}`)
}

export function mediaStreamUrl(id: string): string {
  return `${window.location.origin}/api/v1/media/${id}/stream`
}

export function mediaThumbnailUrl(id: string): string {
  return `${window.location.origin}/api/v1/media/${id}/thumbnail`
}

// --- LLM ------------------------------------------------------------------

export interface LLMStatus {
  status: 'not_downloaded' | 'downloading' | 'loading' | 'ready' | 'error' | 'disabled'
  model: string
  ready: boolean
  download_progress: number
  error: string | null
  groq_available: boolean
}

export function getLLMStatus(): Promise<LLMStatus> {
  return request<LLMStatus>('/api/v1/ai/llm/status')
}

export function getTinyLLMStatus(): Promise<LLMStatus> {
  return request<LLMStatus>('/api/v1/ai/tiny/status')
}

export function initLLM(): Promise<{ status: string; message: string }> {
  return request<{ status: string; message: string }>('/api/v1/ai/llm/init', { method: 'POST' })
}

// --- Model download status ------------------------------------------------

export interface ModelDownloadStatus {
  state: 'not_started' | 'downloading' | 'ready' | 'error'
  progress_pct: number
  downloaded_mb: number
  total_mb: number
  speed_mbps: number
  eta_seconds: number
}

export function getModelDownloadStatus(): Promise<ModelDownloadStatus> {
  return request<ModelDownloadStatus>('/api/v1/ai/model-status')
}

export function startModelDownload(): Promise<{ started: boolean }> {
  return request<{ started: boolean }>('/api/v1/ai/model-start', { method: 'POST' })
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

// --- Media Search ---------------------------------------------------------

export interface MediaSearchResult {
  title: string
  url: string
  thumbnail_url: string | null
  duration_seconds: number | null
  view_count: number | null
  channel: string | null
  platform: string
  description_short: string | null
}

export interface FormatInfo {
  format_id: string
  ext: string
  resolution: string
  vcodec: string | null
  acodec: string | null
  filesize_approx: number | null
  tbr_kbps: number | null
  is_video: boolean
  is_audio: boolean
  label: string
}

export interface MediaInspectResult {
  title: string
  thumbnail_url: string | null
  duration_seconds: number | null
  description: string | null
  uploader: string | null
  formats: FormatInfo[]
  best_video: FormatInfo | null
  best_audio: FormatInfo | null
  best_combined: FormatInfo | null
}

export interface MediaSearchResponse {
  query: string
  results: MediaSearchResult[]
}

export function searchMedia(
  query: string,
  platform: string = 'all',
  limit: number = 12,
): Promise<MediaSearchResponse> {
  const qs = new URLSearchParams({
    q: query,
    platform,
    limit: String(limit),
  })
  return request<MediaSearchResponse>(`/api/v1/search/media?${qs.toString()}`)
}

export function inspectUrl(url: string): Promise<MediaInspectResult> {
  return request<MediaInspectResult>('/api/v1/search/inspect', {
    method: 'POST',
    body: JSON.stringify({ url }),
  })
}
