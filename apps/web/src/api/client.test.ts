import { describe, it, expect, vi, afterEach } from 'vitest'
import {
  fetchHealth,
  listDownloads,
  createDownload,
  pauseDownload,
  resumeDownload,
  retryDownload,
  cancelDownload,
  fetchSettings,
  updateSettings,
  listEngines,
  AtlasApiError,
} from './client'

Object.defineProperty(window, 'location', {
  value: { origin: 'http://127.0.0.1:8765' },
  writable: true,
})

function mockFetch(body: unknown, status = 200) {
  return vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: vi.fn().mockResolvedValue(body),
  })
}

describe('fetchHealth', () => {
  afterEach(() => vi.restoreAllMocks())

  it('returns health data on success', async () => {
    const data = { status: 'ok', service: 'atlas-service', version: '0.1.0', uptime_seconds: 42 }
    vi.stubGlobal('fetch', mockFetch(data))
    const result = await fetchHealth()
    expect(result.status).toBe('ok')
    expect(result.uptime_seconds).toBe(42)
  })

  it('calls the correct endpoint', async () => {
    const spy = mockFetch({ status: 'ok', service: 'x', version: '0', uptime_seconds: 0 })
    vi.stubGlobal('fetch', spy)
    await fetchHealth()
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/healthz',
      expect.objectContaining({ credentials: 'same-origin' }),
    )
  })
})

describe('listDownloads', () => {
  afterEach(() => vi.restoreAllMocks())

  it('returns an array of downloads', async () => {
    const data = [
      {
        download_id: 'abc',
        url: 'http://example.com/f',
        filename: 'f',
        status: 'pending',
        priority: 'normal',
        engine_name: null,
        received_bytes: 0,
        total_bytes: null,
        error: null,
        created_at: '2025-01-01T00:00:00Z',
        updated_at: '2025-01-01T00:00:00Z',
        speed_bytes_per_second: 0,
        eta_seconds: null,
        format_option: null,
      },
    ]
    vi.stubGlobal('fetch', mockFetch(data))
    const result = await listDownloads()
    expect(result).toHaveLength(1)
    expect(result[0].download_id).toBe('abc')
  })

  it('appends a status filter to the query string', async () => {
    const spy = mockFetch([])
    vi.stubGlobal('fetch', spy)
    await listDownloads('pending')
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/api/v1/downloads?status=pending',
      expect.anything(),
    )
  })
})

describe('createDownload', () => {
  afterEach(() => vi.restoreAllMocks())

  it('POSTs to the downloads endpoint with payload', async () => {
    const data = {
      download_id: 'xyz',
      url: 'http://x.com/file.bin',
      filename: 'file.bin',
      status: 'pending',
      priority: 'high',
      engine_name: null,
      received_bytes: 0,
      total_bytes: null,
      error: null,
      created_at: '2025-01-01T00:00:00Z',
      updated_at: '2025-01-01T00:00:00Z',
      speed_bytes_per_second: 0,
      eta_seconds: null,
      format_option: 'audio-only',
    }
    const spy = vi.fn().mockResolvedValue({ ok: true, status: 201, json: vi.fn().mockResolvedValue(data) })
    vi.stubGlobal('fetch', spy)
    const result = await createDownload({ url: 'http://x.com/file.bin', priority: 'high', format_option: 'audio-only' })
    expect(result.download_id).toBe('xyz')
    expect(result.format_option).toBe('audio-only')
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/api/v1/downloads',
      expect.objectContaining({ method: 'POST' }),
    )
  })
})

describe('download actions', () => {
  afterEach(() => vi.restoreAllMocks())

  const item = {
    download_id: 'q1',
    url: 'http://x.com/f',
    filename: 'f',
    status: 'paused',
    priority: 'normal',
    engine_name: null,
    received_bytes: 0,
    total_bytes: null,
    error: null,
    created_at: '2025-01-01T00:00:00Z',
    updated_at: '2025-01-01T00:00:00Z',
    speed_bytes_per_second: 0,
    eta_seconds: null,
    format_option: null,
  }

  it('pauseDownload calls the pause endpoint', async () => {
    const spy = mockFetch({ ...item, status: 'paused' })
    vi.stubGlobal('fetch', spy)
    const result = await pauseDownload('q1')
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/api/v1/downloads/q1/pause',
      expect.objectContaining({ method: 'POST' }),
    )
    expect(result.status).toBe('paused')
  })

  it('resumeDownload calls the resume endpoint', async () => {
    const spy = mockFetch({ ...item, status: 'downloading' })
    vi.stubGlobal('fetch', spy)
    await resumeDownload('q1')
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/api/v1/downloads/q1/resume',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('retryDownload calls the retry endpoint', async () => {
    const spy = mockFetch({ ...item, status: 'pending' })
    vi.stubGlobal('fetch', spy)
    await retryDownload('q1')
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/api/v1/downloads/q1/retry',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('cancelDownload calls the cancel endpoint', async () => {
    const spy = mockFetch({ ...item, status: 'failed' })
    vi.stubGlobal('fetch', spy)
    await cancelDownload('q1')
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/api/v1/downloads/q1/cancel',
      expect.objectContaining({ method: 'POST' }),
    )
  })
})

describe('listEngines', () => {
  afterEach(() => vi.restoreAllMocks())

  it('returns engine list with capabilities', async () => {
    const data = [
      { name: 'http', available: true, capabilities: ['http', 'https'] },
      { name: 'yt-dlp', available: true, capabilities: ['video', 'media_sites'] },
    ]
    vi.stubGlobal('fetch', mockFetch(data))
    const result = await listEngines()
    expect(result).toHaveLength(2)
    expect(result[0].capabilities).toContain('http')
  })
})

describe('fetchSettings', () => {
  afterEach(() => vi.restoreAllMocks())

  it('returns settings', async () => {
    const data = {
      download_directory: '/tmp',
      max_concurrent_downloads: 3,
      preferred_engine: 'auto',
      my_dl_executable: null,
      engine_choices: ['auto', 'http'],
      global_speed_limit_bytes: 0,
      per_download_speed_limit_bytes: 0,
      max_retries: 3,
      chunk_count: 4,
      organize_by_category: true,
      verify_checksums: false,
    }
    vi.stubGlobal('fetch', mockFetch(data))
    const result = await fetchSettings()
    expect(result.preferred_engine).toBe('auto')
    expect(result.global_speed_limit_bytes).toBe(0)
    expect(result.organize_by_category).toBe(true)
  })
})

describe('updateSettings', () => {
  afterEach(() => vi.restoreAllMocks())

  it('PUTs the patch and returns updated settings', async () => {
    const data = {
      download_directory: '/home/user/dl',
      max_concurrent_downloads: 5,
      preferred_engine: 'http',
      my_dl_executable: null,
      engine_choices: ['auto', 'http'],
      global_speed_limit_bytes: 1_000_000,
      per_download_speed_limit_bytes: 0,
      max_retries: 3,
      chunk_count: 4,
      organize_by_category: true,
      verify_checksums: false,
    }
    const spy = mockFetch(data)
    vi.stubGlobal('fetch', spy)
    const result = await updateSettings({ max_concurrent_downloads: 5, global_speed_limit_bytes: 1_000_000 })
    expect(result.max_concurrent_downloads).toBe(5)
    expect(result.global_speed_limit_bytes).toBe(1_000_000)
    expect(spy).toHaveBeenCalledWith(
      'http://127.0.0.1:8765/api/v1/settings',
      expect.objectContaining({ method: 'PUT' }),
    )
  })
})

describe('AtlasApiError', () => {
  afterEach(() => vi.restoreAllMocks())

  it('throws AtlasApiError on non-ok response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: vi.fn().mockResolvedValue({ error: { code: 'unauthorized', message: 'no token' } }),
      }),
    )
    await expect(fetchHealth()).rejects.toBeInstanceOf(AtlasApiError)
  })

  it('includes status and code on the error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        json: vi.fn().mockResolvedValue({ error: { code: 'not_found', message: 'gone' } }),
      }),
    )
    try {
      await fetchHealth()
    } catch (err) {
      expect(err).toBeInstanceOf(AtlasApiError)
      const e = err as AtlasApiError
      expect(e.status).toBe(404)
      expect(e.code).toBe('not_found')
    }
  })
})
