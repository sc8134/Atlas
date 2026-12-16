import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { sendChatMessage, getSession, deleteSession } from './chat'

const mockFetch = vi.fn()

beforeEach(() => {
  vi.stubGlobal('fetch', mockFetch)
  // jsdom sets location.origin to http://localhost
  Object.defineProperty(window, 'location', {
    value: { origin: 'http://localhost' },
    writable: true,
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

function mockResponse(body: unknown, status = 200) {
  mockFetch.mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  })
}

describe('chat API client', () => {
  it('sendChatMessage posts to /api/v1/ai/chat', async () => {
    mockResponse({
      intent: 'greet',
      confidence: 0.95,
      action_type: 'SystemStatus',
      reply: 'Hello!',
      clarification_needed: false,
      clarification_question: null,
      download_card: null,
      session_id: 'sid-1',
    })
    const result = await sendChatMessage('sid-1', 'hello')
    expect(mockFetch).toHaveBeenCalledWith(
      'http://localhost/api/v1/ai/chat',
      expect.objectContaining({ method: 'POST' }),
    )
    expect(result.intent).toBe('greet')
    expect(result.reply).toBe('Hello!')
  })

  it('sendChatMessage sends session_id and message in the body', async () => {
    mockResponse({ intent: 'download_file', confidence: 0.9, action_type: 'StartDownload',
      reply: 'ok', clarification_needed: false, clarification_question: null,
      download_card: null, session_id: 'sid-2' })
    await sendChatMessage('sid-2', 'download file.zip')
    const body = JSON.parse(mockFetch.mock.calls[0][1].body as string)
    expect(body.session_id).toBe('sid-2')
    expect(body.message).toBe('download file.zip')
  })

  it('getSession calls GET /api/v1/ai/sessions/{id}', async () => {
    mockResponse({
      session_id: 'sid-3', intent: 'greet', slots: {}, awaiting_slot: null,
      history: [], created_at: '', last_active: '',
    })
    const session = await getSession('sid-3')
    expect(mockFetch).toHaveBeenCalledWith(
      'http://localhost/api/v1/ai/sessions/sid-3',
      expect.any(Object),
    )
    expect(session.session_id).toBe('sid-3')
  })

  it('deleteSession calls DELETE /api/v1/ai/sessions/{id}', async () => {
    mockResponse({}, 204)
    await deleteSession('sid-4')
    expect(mockFetch).toHaveBeenCalledWith(
      'http://localhost/api/v1/ai/sessions/sid-4',
      expect.objectContaining({ method: 'DELETE' }),
    )
  })

  it('throws AtlasApiError on non-ok response', async () => {
    mockFetch.mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ error: { code: 'unauthorized', message: 'Not authorized' } }),
    })
    await expect(sendChatMessage('sid', 'hi')).rejects.toMatchObject({
      status: 401,
      code: 'unauthorized',
    })
  })
})
