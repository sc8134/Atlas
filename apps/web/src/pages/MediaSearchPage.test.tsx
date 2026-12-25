/**
 * Tests for the MediaSearchPage (implemented as SearchPage).
 *
 * Covers:
 * - Empty state renders 'Discover and download anything'
 * - Platform toggle changes selected platform
 * - URL paste detection calls inspectUrl
 * - Recent searches stored in localStorage after submit
 * - MediaInspectModal renders format rows from mock data
 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, fireEvent, act } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import SearchPage from './SearchPage'
import type { MediaInspectResult, MediaSearchResponse } from '../api/client'

// --- Mock api/client -------------------------------------------------------

vi.mock('../api/client', () => ({
  searchMedia: vi.fn(),
  inspectUrl: vi.fn(),
  createDownload: vi.fn(),
  AtlasApiError: class AtlasApiError extends Error {
    status: number
    code: string
    constructor(status: number, code: string, message: string) {
      super(message)
      this.status = status
      this.code = code
    }
  },
}))

import * as clientModule from '../api/client'

const mockSearchMedia = vi.mocked(clientModule.searchMedia)
const mockInspectUrl = vi.mocked(clientModule.inspectUrl)
const mockCreateDownload = vi.mocked(clientModule.createDownload)

const MOCK_INSPECT_RESULT: MediaInspectResult = {
  title: 'Test Video',
  thumbnail_url: null,
  duration_seconds: 120,
  description: 'A test video description',
  uploader: 'Test Uploader',
  formats: [
    {
      format_id: '22',
      ext: 'mp4',
      resolution: '720p',
      vcodec: 'avc1',
      acodec: 'mp4a',
      filesize_approx: 10_000_000,
      tbr_kbps: 2000,
      is_video: true,
      is_audio: true,
      label: '720p MP4',
    },
    {
      format_id: '140',
      ext: 'm4a',
      resolution: 'audio',
      vcodec: null,
      acodec: 'mp4a',
      filesize_approx: 5_000_000,
      tbr_kbps: 128,
      is_video: false,
      is_audio: true,
      label: 'Audio M4A 128kbps',
    },
  ],
  best_video: null,
  best_audio: null,
  best_combined: {
    format_id: '22',
    ext: 'mp4',
    resolution: '720p',
    vcodec: 'avc1',
    acodec: 'mp4a',
    filesize_approx: 10_000_000,
    tbr_kbps: 2000,
    is_video: true,
    is_audio: true,
    label: '720p MP4',
  },
}

const MOCK_SEARCH_RESPONSE: MediaSearchResponse = {
  query: 'lofi music',
  results: [
    {
      title: 'Lofi Hip Hop Radio',
      url: 'https://www.youtube.com/watch?v=abc',
      thumbnail_url: null,
      duration_seconds: 3600,
      view_count: 1_000_000,
      channel: 'ChillHop',
      platform: 'youtube',
      description_short: 'Relaxing beats',
    },
  ],
}

function renderPage() {
  return render(
    <MemoryRouter>
      <SearchPage />
    </MemoryRouter>,
  )
}

// --- localStorage mock (jsdom may not expose real localStorage in all environments) ---

const localStorageMock = (() => {
  let store: Record<string, string> = {}
  return {
    getItem: (key: string) => store[key] ?? null,
    setItem: (key: string, value: string) => { store[key] = value },
    removeItem: (key: string) => { delete store[key] },
    clear: () => { store = {} },
    get length() { return Object.keys(store).length },
    key: (i: number) => Object.keys(store)[i] ?? null,
  }
})()

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe('SearchPage (MediaSearchHub)', () => {
  beforeEach(() => {
    Object.defineProperty(window, 'localStorage', {
      value: localStorageMock,
      writable: true,
    })
    localStorageMock.clear()
    vi.clearAllMocks()
  })

  afterEach(() => {
    localStorageMock.clear()
    vi.clearAllMocks()
  })

  it('renders empty state with tagline', () => {
    renderPage()
    expect(screen.getByText('Discover and download anything')).toBeInTheDocument()
  })

  it('renders all platform toggle pills', () => {
    renderPage()
    expect(screen.getByRole('button', { name: 'All' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'YouTube' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'SoundCloud' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Web' })).toBeInTheDocument()
  })

  it('platform toggle changes selected platform styling', async () => {
    renderPage()
    const ytBtn = screen.getByRole('button', { name: 'YouTube' })
    await act(async () => {
      fireEvent.click(ytBtn)
    })
    // After clicking YouTube the border should be purple (jsdom normalizes hex to rgb)
    const border = ytBtn.style.border
    expect(border.includes('#7c3aed') || border.includes('rgb(124, 58, 237)')).toBe(true)
  })

  it('URL paste calls inspectUrl immediately', async () => {
    mockInspectUrl.mockResolvedValue(MOCK_INSPECT_RESULT)

    renderPage()
    const input = screen.getByPlaceholderText(/Search music/)

    await act(async () => {
      fireEvent.change(input, {
        target: { value: 'https://www.youtube.com/watch?v=test' },
      })
    })

    await waitFor(() => {
      expect(mockInspectUrl).toHaveBeenCalledWith(
        'https://www.youtube.com/watch?v=test',
      )
    })
  })

  it('stores recent search in localStorage after form submit', async () => {
    mockSearchMedia.mockResolvedValue(MOCK_SEARCH_RESPONSE)

    renderPage()
    const input = screen.getByPlaceholderText(/Search music/)

    await act(async () => {
      fireEvent.change(input, { target: { value: 'lofi music' } })
      fireEvent.submit(input.closest('form')!)
    })

    await waitFor(() => {
      expect(mockSearchMedia).toHaveBeenCalled()
    })

    const stored = JSON.parse(localStorageMock.getItem('atlas_recent_searches') ?? '[]') as string[]
    expect(stored).toContain('lofi music')
  })

  it('shows search results after successful search', async () => {
    mockSearchMedia.mockResolvedValue(MOCK_SEARCH_RESPONSE)

    renderPage()
    const input = screen.getByPlaceholderText(/Search music/)

    await act(async () => {
      fireEvent.change(input, { target: { value: 'lofi music' } })
      fireEvent.submit(input.closest('form')!)
    })

    await waitFor(() => {
      expect(screen.getByText('Lofi Hip Hop Radio')).toBeInTheDocument()
    })
  })

  it('renders MediaInspectModal with format rows when inspect is triggered', async () => {
    mockInspectUrl.mockResolvedValue(MOCK_INSPECT_RESULT)
    mockCreateDownload.mockResolvedValue({
      download_id: 'dl-1',
      url: 'https://www.youtube.com/watch?v=test',
      filename: 'video.mp4',
      status: 'pending',
      priority: 'normal',
      engine_name: null,
      received_bytes: 0,
      total_bytes: null,
      error: null,
      created_at: '',
      updated_at: '',
      speed_bytes_per_second: 0,
      eta_seconds: null,
      format_option: null,
    })

    renderPage()
    const input = screen.getByPlaceholderText(/Search music/)

    await act(async () => {
      fireEvent.change(input, {
        target: { value: 'https://www.youtube.com/watch?v=test' },
      })
    })

    await waitFor(() => {
      expect(mockInspectUrl).toHaveBeenCalled()
    })

    await waitFor(() => {
      expect(screen.getByText('720p MP4')).toBeInTheDocument()
    })

    expect(screen.getByText('Audio M4A 128kbps')).toBeInTheDocument()
    expect(screen.getByText('Download Selected Format')).toBeInTheDocument()
  })

  it('closes the inspect modal when Escape is pressed', async () => {
    mockInspectUrl.mockResolvedValue(MOCK_INSPECT_RESULT)

    renderPage()
    const input = screen.getByPlaceholderText(/Search music/)

    await act(async () => {
      fireEvent.change(input, {
        target: { value: 'https://www.youtube.com/watch?v=test' },
      })
    })

    await waitFor(() => {
      expect(screen.getByText('Download Selected Format')).toBeInTheDocument()
    })

    await act(async () => {
      fireEvent.keyDown(window, { key: 'Escape' })
    })

    await waitFor(() => {
      expect(screen.queryByText('Download Selected Format')).not.toBeInTheDocument()
    })
  })
})
