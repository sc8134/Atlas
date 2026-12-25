import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, waitFor, fireEvent, act } from '@testing-library/react'
import DownloadsPage from './DownloadsPage'
import {
  listDownloads,
  createDownload,
  pauseDownload,
  type DownloadItem,
} from '../api/client'

vi.mock('../api/client', () => ({
  listDownloads: vi.fn(),
  createDownload: vi.fn(),
  pauseDownload: vi.fn(),
  resumeDownload: vi.fn(),
  cancelDownload: vi.fn(),
  retryDownload: vi.fn(),
  deleteDownload: vi.fn(),
  openFolder: vi.fn(),
  fetchHealth: vi.fn().mockResolvedValue({ status: 'ok', service: 'atlas-service', version: '0.5.0', uptime_seconds: 0 }),
  getLLMStatus: vi.fn().mockResolvedValue({ status: 'disabled', model: 'none', ready: false, download_progress: 0, error: null, groq_available: false }),
  getStorageAnalytics: vi.fn().mockResolvedValue({ download_directory: '/tmp', total_bytes: 107374182400, free_bytes: 53687091200, used_bytes: 53687091200, media_library_bytes: 0 }),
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

const mockList = vi.mocked(listDownloads)
const mockCreate = vi.mocked(createDownload)
const mockPause = vi.mocked(pauseDownload)

const baseItem: DownloadItem = {
  download_id: 'd1',
  url: 'http://example.com/file.zip',
  filename: 'file.zip',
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
}

describe('DownloadsPage', () => {
  afterEach(() => vi.clearAllMocks())

  it('shows loading state initially', async () => {
    mockList.mockImplementation(() => new Promise(() => {}))
    await act(async () => {
      render(<DownloadsPage />)
    })
    expect(screen.getByText('Loading downloads…')).toBeInTheDocument()
  })

  it('shows empty state when no downloads', async () => {
    mockList.mockResolvedValue([])
    render(<DownloadsPage />)
    await waitFor(() => expect(screen.queryByText('Loading downloads…')).not.toBeInTheDocument())
    expect(screen.getByText(/No downloads/)).toBeInTheDocument()
  })

  it('renders a download item', async () => {
    mockList.mockResolvedValue([baseItem])
    render(<DownloadsPage />)
    await waitFor(() => expect(screen.getByText('file.zip')).toBeInTheDocument())
    expect(screen.getByText('pending')).toBeInTheDocument()
  })

  it('shows priority badge for each item', async () => {
    mockList.mockResolvedValue([{ ...baseItem, priority: 'high' }])
    render(<DownloadsPage />)
    await waitFor(() => screen.getByText('high'))
    expect(screen.getByText('high')).toBeInTheDocument()
  })

  it('shows pause button for downloading items', async () => {
    mockList.mockResolvedValue([{ ...baseItem, status: 'downloading' }])
    render(<DownloadsPage />)
    await waitFor(() => screen.getByText('Pause'))
    expect(screen.getByText('Pause')).toBeInTheDocument()
  })

  it('calls pauseDownload when Pause is clicked', async () => {
    mockList.mockResolvedValue([{ ...baseItem, status: 'downloading' }])
    mockPause.mockResolvedValue({ ...baseItem, status: 'paused' })
    render(<DownloadsPage />)
    const btn = await screen.findByText('Pause')
    fireEvent.click(btn)
    await waitFor(() => expect(mockPause).toHaveBeenCalledWith('d1'))
  })

  it('shows progress bar when downloading with known total', async () => {
    mockList.mockResolvedValue([
      { ...baseItem, status: 'downloading', received_bytes: 500, total_bytes: 1000 },
    ])
    render(<DownloadsPage />)
    await waitFor(() => screen.getByText('downloading'))
    const bar = document.querySelector('.bg-sky-500')
    expect(bar).toBeInTheDocument()
  })

  it('shows speed and ETA when available', async () => {
    mockList.mockResolvedValue([
      {
        ...baseItem,
        status: 'downloading',
        speed_bytes_per_second: 1_000_000,
        eta_seconds: 30,
        received_bytes: 0,
        total_bytes: 30_000_000,
      },
    ])
    render(<DownloadsPage />)
    await waitFor(() => screen.getAllByText(/1\.0 MB\/s/))
    expect(screen.getByText(/ETA/)).toBeInTheDocument()
  })

  it('adds a download when the form is submitted', async () => {
    mockList.mockResolvedValue([])
    mockCreate.mockResolvedValue({
      ...baseItem,
      url: 'http://example.com/new.zip',
      filename: 'new.zip',
    })
    render(<DownloadsPage />)
    await waitFor(() => screen.getByPlaceholderText(/https:\/\/example/))
    const input = screen.getByPlaceholderText(/https:\/\/example/)
    fireEvent.change(input, { target: { value: 'http://example.com/new.zip' } })
    fireEvent.submit(input.closest('form')!)
    await waitFor(() =>
      expect(mockCreate).toHaveBeenCalledWith(
        expect.objectContaining({ url: 'http://example.com/new.zip' }),
      ),
    )
  })
})
