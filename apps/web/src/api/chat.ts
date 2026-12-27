/**
 * Atlas AI Chat API client.
 *
 * All requests target window.location.origin so the same code runs inside
 * the pywebview window and in a plain browser tab during development.
 */

import { AtlasApiError } from './client'

export interface DownloadCard {
  download_id: string
  filename: string
  engine: string | null
  priority: string
}

export interface SearchResultItem {
  title: string
  url: string
  platform?: string
  duration?: string
}

export interface DownloadListItem {
  id: string
  filename: string
  status: string
  progress: number
  speed?: string
}

export interface SystemStatusPayload {
  health: string
  active_downloads: number
  queued: number
  disk_free_gb: number
  disk_total_gb: number
}

export interface ChatResponse {
  intent: string
  confidence: number
  action_type: string
  reply: string
  clarification_needed: boolean
  clarification_question: string | null
  download_card: DownloadCard | null
  session_id: string
  used_llm?: boolean
  used_fallback?: boolean
  ai_tier?: string
  tool_name?: string | null
  tool_result?: Record<string, unknown> | null
  search_results?: SearchResultItem[] | null
  downloads_list?: DownloadListItem[] | null
  system_status?: SystemStatusPayload | null
}

export interface SessionSlots {
  url: string | null
  quality: string | null
  priority: string | null
  format: string | null
  filename: string | null
  engine_hint: string | null
}

export interface SessionMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp: string
}

export interface SessionState {
  session_id: string
  intent: string
  slots: SessionSlots
  awaiting_slot: string | null
  history: SessionMessage[]
  created_at: string
  last_active: string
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
      const body = (await response.json()) as { error?: { code: string; message: string } }
      if (body.error) {
        code = body.error.code
        message = body.error.message
      }
    } catch {
      // keep defaults
    }
    throw new AtlasApiError(response.status, code, message)
  }
  return response.json() as Promise<T>
}

export function sendChatMessage(
  sessionId: string,
  message: string,
  context: 'drawer' | 'command' = 'command',
): Promise<ChatResponse> {
  return request<ChatResponse>('/api/v1/ai/chat', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, message, context }),
  })
}

export function getSession(sessionId: string): Promise<SessionState> {
  return request<SessionState>(`/api/v1/ai/sessions/${sessionId}`)
}

export function deleteSession(sessionId: string): Promise<void> {
  return request<void>(`/api/v1/ai/sessions/${sessionId}`, { method: 'DELETE' })
}
