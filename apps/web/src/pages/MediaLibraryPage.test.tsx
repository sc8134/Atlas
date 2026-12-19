import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import MediaLibraryPage from './MediaLibraryPage'
import * as client from '../api/client'
import type { MediaItem } from '../api/client'

vi.mock('../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof client>()
  return {
    ...actual,
    listMedia: vi.fn(),
    deleteMediaItem: vi.fn(),
    scanMedia: vi.fn(),
    requestConversion: vi.fn(),
    mediaStreamUrl: (id: string) => `http://localhost/api/v1/media/${id}/stream`,
    mediaThumbnailUrl: (id: string) => `http://localhost/api/v1/media/${id}/thumbnail`,
  }
})

const SAMPLE_ITEM: MediaItem = {
  id: 'abc-123',
  file_path: '/downloads/video.mp4',
  filename: 'video.mp4',
  media_type: 'video',
  file_size_bytes: 10_485_760,
  created_at: '2026-12-19T12:00:00Z',
  download_id: null,
  duration_seconds: 125,
  codec: 'h264',
  resolution: '1920x1080',
  bitrate_kbps: 2000,
  thumbnail_path: null,
}

function renderPage() {
  return render(
    <MemoryRouter>
      <MediaLibraryPage />
    </MemoryRouter>,
  )
}

describe('MediaLibraryPage', () => {
  beforeEach(() => {
    vi.mocked(client.listMedia).mockResolvedValue([SAMPLE_ITEM])
    vi.mocked(client.deleteMediaItem).mockResolvedValue(undefined)
    vi.mocked(client.scanMedia).mockResolvedValue({ scanned: 3, directory: '/downloads' })
    vi.mocked(client.requestConversion).mockResolvedValue({ job_id: 'job-xyz', status: 'pending' })
  })

  it('renders the page title', async () => {
    renderPage()
    await waitFor(() => expect(screen.getByText('Media Library')).toBeInTheDocument())
  })

  it('shows media item filename after load', async () => {
    renderPage()
    await waitFor(() => expect(screen.getByText('video.mp4')).toBeInTheDocument())
  })

  it('shows codec / resolution badge', async () => {
    renderPage()
    await waitFor(() => expect(screen.getByText('1920x1080')).toBeInTheDocument())
  })

  it('shows duration badge', async () => {
    renderPage()
    // 125 s = 2:05
    await waitFor(() => expect(screen.getByText('2:05')).toBeInTheDocument())
  })

  it('shows file size', async () => {
    renderPage()
    await waitFor(() => expect(screen.getByText('10.0 MB')).toBeInTheDocument())
  })

  it('shows empty state when no items', async () => {
    vi.mocked(client.listMedia).mockResolvedValue([])
    renderPage()
    await waitFor(() =>
      expect(screen.getByText('Media library is empty')).toBeInTheDocument(),
    )
  })

  it('filter tabs are rendered', async () => {
    renderPage()
    await waitFor(() => {
      expect(screen.getByText('All')).toBeInTheDocument()
      expect(screen.getByText('Videos')).toBeInTheDocument()
      expect(screen.getByText('Audio')).toBeInTheDocument()
    })
  })

  it('calls deleteMediaItem when delete button clicked', async () => {
    const user = userEvent.setup()
    renderPage()
    await waitFor(() => screen.getByText('video.mp4'))
    // Find the trash/delete button (title="Remove from library")
    const deleteBtn = screen.getByTitle('Remove from library')
    await user.click(deleteBtn)
    expect(client.deleteMediaItem).toHaveBeenCalledWith('abc-123')
  })

  it('calls scanMedia when Scan Downloads button clicked', async () => {
    const user = userEvent.setup()
    renderPage()
    await waitFor(() => screen.getByText('video.mp4'))
    const scanBtn = screen.getByText('Scan Downloads')
    await user.click(scanBtn)
    expect(client.scanMedia).toHaveBeenCalled()
  })
})
