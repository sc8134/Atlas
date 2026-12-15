import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import DownloadsPage from './DownloadsPage'
import * as client from '../api/client'

vi.mock('../api/client', () => ({
  listDownloads: vi.fn(),
  createDownload: vi.fn(),
  pauseDownload: vi.fn(),
  resumeDownload: vi.fn(),
  retryDownload: vi.fn(),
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

const mockList = vi.mocked(client.listDownloads)
const mockCreate = vi.mocked(client.createDownload)
const mockPause = vi.mocked(client.pauseDownload)

const baseItem: client.DownloadItem = {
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
}

describe('DownloadsPage', () => {
  afterEach(() => vi.clearAllMocks())

  it('shows loading state initially', () => {
    mockList.mockImplementation(() => new Promise(() => {}))
    render(<DownloadsPage />)
    expect(screen.getByText('Loading...')).toBeInTheDocument()
  })

  it('shows empty state when no downloads', async () => {
    mockList.mockResolvedValue([])
    render(<DownloadsPage />)
    await waitFor(() => expect(screen.queryByText('Loading...')).not.toBeInTheDocument())
    expect(screen.getByText('No downloads yet.')).toBeInTheDocument()
  })

  it('renders a download item', async () => {
    mockList.mockResolvedValue([baseItem])
    render(<DownloadsPage />)
    await waitFor(() => expect(screen.getByText('file.zip')).toBeInTheDocument())
    expect(screen.getByText('pending')).toBeInTheDocument()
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

  it('adds a download when the form is submitted', async () => {
    mockList.mockResolvedValue([])
    mockCreate.mockResolvedValue({ ...baseItem, url: 'http://example.com/new.zip', filename: 'new.zip' })
    render(<DownloadsPage />)
    await waitFor(() => screen.getByPlaceholderText(/https:\/\/example/))
    const input = screen.getByPlaceholderText(/https:\/\/example/)
    fireEvent.change(input, { target: { value: 'http://example.com/new.zip' } })
    fireEvent.submit(input.closest('form')!)
    await waitFor(() => expect(mockCreate).toHaveBeenCalledWith('http://example.com/new.zip'))
  })
})
