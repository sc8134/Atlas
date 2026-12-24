import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, waitFor, fireEvent, act } from '@testing-library/react'
import AnalyticsPage from './AnalyticsPage'
import {
  fetchHealth,
  listDownloads,
  getQueueMetrics,
  getMediaAnalytics,
  type ServiceHealth,
  type DownloadItem,
  type QueueMetrics,
  type MediaAnalytics,
} from '../api/client'

vi.mock('../api/client', () => ({
  fetchHealth: vi.fn(),
  listDownloads: vi.fn(),
  getQueueMetrics: vi.fn(),
  getMediaAnalytics: vi.fn(),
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

const mockFetchHealth = vi.mocked(fetchHealth)
const mockListDownloads = vi.mocked(listDownloads)
const mockGetQueueMetrics = vi.mocked(getQueueMetrics)
const mockGetMediaAnalytics = vi.mocked(getMediaAnalytics)

const baseHealth: ServiceHealth = {
  status: 'ok',
  service: 'atlas-service',
  version: '0.11.0',
  uptime_seconds: 3661,
}

const baseQueue: QueueMetrics = {
  active_workers: 2,
  queued_items: 5,
  average_wait_seconds: 1.2,
}

const baseDownload: DownloadItem = {
  download_id: 'd1',
  url: 'http://example.com/file.zip',
  filename: 'file.zip',
  status: 'completed',
  priority: 'normal',
  engine_name: 'http',
  received_bytes: 1_048_576,
  total_bytes: 1_048_576,
  error: null,
  created_at: '2025-01-01T00:00:00Z',
  updated_at: '2025-01-01T00:01:00Z',
  speed_bytes_per_second: 0,
  eta_seconds: null,
  format_option: null,
}

const baseMedia: MediaAnalytics = {
  total_media_items: 42,
  media_by_type: { video: 20, audio: 15, image: 7 },
  total_media_size_bytes: 10_737_418_240,
  conversion_count: 3,
}

function setupMocks(overrides: {
  health?: ServiceHealth | null
  downloads?: DownloadItem[]
  queue?: QueueMetrics
  media?: MediaAnalytics | null
} = {}) {
  const { health = baseHealth, downloads = [baseDownload], queue = baseQueue, media = baseMedia } =
    overrides

  if (health === null) {
    mockFetchHealth.mockRejectedValue(new Error('network error'))
  } else {
    mockFetchHealth.mockResolvedValue(health)
  }

  mockListDownloads.mockResolvedValue(downloads)
  mockGetQueueMetrics.mockResolvedValue(queue)

  if (media === null) {
    mockGetMediaAnalytics.mockRejectedValue(new Error('no media'))
  } else {
    mockGetMediaAnalytics.mockResolvedValue(media)
  }
}

describe('AnalyticsPage', () => {
  afterEach(() => vi.clearAllMocks())

  it('shows loading state before data arrives', async () => {
    mockFetchHealth.mockImplementation(() => new Promise(() => {}))
    mockListDownloads.mockImplementation(() => new Promise(() => {}))
    mockGetQueueMetrics.mockImplementation(() => new Promise(() => {}))
    mockGetMediaAnalytics.mockImplementation(() => new Promise(() => {}))

    await act(async () => {
      render(<AnalyticsPage />)
    })

    expect(screen.getByText('Loading analytics...')).toBeInTheDocument()
  })

  it('renders service health stats after load', async () => {
    setupMocks()
    render(<AnalyticsPage />)
    await waitFor(() => expect(screen.queryByText('Loading analytics...')).not.toBeInTheDocument())
    expect(screen.getByText('0.11.0')).toBeInTheDocument()
    expect(screen.getByText('OK')).toBeInTheDocument()
  })

  it('renders uptime from health data', async () => {
    setupMocks()
    render(<AnalyticsPage />)
    await waitFor(() => screen.getByText('1h 1m'))
  })

  it('renders active workers from queue metrics', async () => {
    setupMocks()
    render(<AnalyticsPage />)
    await waitFor(() => screen.getByText('2'))
    expect(screen.getByText(/5 queued/)).toBeInTheDocument()
  })

  it('renders download counts', async () => {
    setupMocks({ downloads: [baseDownload, { ...baseDownload, download_id: 'd2', status: 'failed' }] })
    render(<AnalyticsPage />)
    await waitFor(() => {
      const totals = screen.getAllByText('2')
      expect(totals.length).toBeGreaterThan(0)
    })
  })

  it('shows success rate stat', async () => {
    setupMocks({ downloads: [baseDownload] })
    render(<AnalyticsPage />)
    await waitFor(() => screen.getByText('100%'))
  })

  it('shows zero success rate when all failed', async () => {
    setupMocks({
      downloads: [{ ...baseDownload, status: 'failed', received_bytes: 0 }],
    })
    render(<AnalyticsPage />)
    await waitFor(() => screen.getByText('0%'))
  })

  it('renders media library section when analytics load', async () => {
    setupMocks()
    render(<AnalyticsPage />)
    await waitFor(() => screen.getByText('42'))
    expect(screen.getByText('3')).toBeInTheDocument()
  })

  it('skips media section gracefully when analytics fail', async () => {
    setupMocks({ media: null })
    render(<AnalyticsPage />)
    await waitFor(() => screen.queryByText('Loading analytics...') === null)
    expect(screen.queryByText('42')).not.toBeInTheDocument()
  })

  it('shows error banner when primary load fails', async () => {
    mockFetchHealth.mockRejectedValue(new Error('server down'))
    mockListDownloads.mockRejectedValue(new Error('server down'))
    mockGetQueueMetrics.mockRejectedValue(new Error('server down'))
    mockGetMediaAnalytics.mockRejectedValue(new Error('server down'))
    render(<AnalyticsPage />)
    await waitFor(() => screen.getByText(/Failed to load analytics/))
  })

  it('refresh button triggers a reload', async () => {
    setupMocks()
    render(<AnalyticsPage />)
    await waitFor(() => screen.queryByText('Loading analytics...') === null)
    const btn = screen.getByText('Refresh')
    fireEvent.click(btn)
    expect(mockFetchHealth).toHaveBeenCalledTimes(2)
  })
})
