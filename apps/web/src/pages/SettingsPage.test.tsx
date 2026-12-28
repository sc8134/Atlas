import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, waitFor, fireEvent, act } from '@testing-library/react'
import SettingsPage from './SettingsPage'
import { fetchSettings, updateSettings, browseFolder, type Settings } from '../api/client'

vi.mock('../api/client', () => ({
  fetchSettings: vi.fn(),
  updateSettings: vi.fn(),
  browseFolder: vi.fn(),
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

// Feature flags endpoint is called directly via fetch inside the component
const mockFetch = vi.fn()
vi.stubGlobal('fetch', mockFetch)

const mockFetchSettings = vi.mocked(fetchSettings)
const mockUpdateSettings = vi.mocked(updateSettings)
const mockBrowseFolder = vi.mocked(browseFolder)

const baseSettings: Settings = {
  download_directory: 'C:\\Users\\user\\Downloads',
  max_concurrent_downloads: 3,
  preferred_engine: 'auto',
  my_dl_executable: null,
  engine_choices: ['auto', 'http', 'yt-dlp', 'aria2', 'my-dl'],
  global_speed_limit_bytes: 0,
  per_download_speed_limit_bytes: 0,
  max_retries: 3,
  chunk_count: 4,
  organize_by_category: true,
  verify_checksums: false,
}

function setupMocks(settings: Settings = baseSettings) {
  mockFetchSettings.mockResolvedValue(settings)
  mockFetch.mockResolvedValue({
    ok: true,
    json: () =>
      Promise.resolve({
        enable_llm: true,
        enable_media_agent: true,
        enable_verification_agent: true,
        enable_cloud_ai: false,
        enable_bt_seeding: false,
        groq_key_available: false,
        max_concurrent_downloads: 3,
        max_concurrent_conversions: 2,
        low_spec_mode: false,
      }),
  })
}

describe('SettingsPage', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('shows loading state initially', async () => {
    mockFetchSettings.mockImplementation(() => new Promise(() => {}))
    mockFetch.mockResolvedValue({ ok: false })

    await act(async () => {
      render(<SettingsPage />)
    })

    expect(screen.getByText('Loading...')).toBeInTheDocument()
  })

  it('renders settings form after load', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => expect(screen.queryByText('Loading...')).not.toBeInTheDocument())
    expect(screen.getByText('Settings')).toBeInTheDocument()
    expect(screen.getByText('Save Settings')).toBeInTheDocument()
  })

  it('shows the current download directory', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    const input = screen.getByDisplayValue('C:\\Users\\user\\Downloads')
    expect(input).toBeInTheDocument()
  })

  it('shows error state when settings fail to load', async () => {
    mockFetchSettings.mockRejectedValue(new Error('network error'))
    mockFetch.mockResolvedValue({ ok: false })
    render(<SettingsPage />)
    await waitFor(() => screen.getByText(/Failed to load settings/i))
  })

  it('calls updateSettings on form submit', async () => {
    setupMocks()
    mockUpdateSettings.mockResolvedValue(baseSettings)
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    const btn = screen.getByText('Save Settings')
    fireEvent.click(btn)
    await waitFor(() => expect(mockUpdateSettings).toHaveBeenCalledOnce())
  })

  it('shows saved confirmation after successful save', async () => {
    setupMocks()
    mockUpdateSettings.mockResolvedValue(baseSettings)
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    fireEvent.click(screen.getByText('Save Settings'))
    await waitFor(() => screen.getByText('Settings saved.'))
  })

  it('shows error after failed save', async () => {
    setupMocks()
    mockUpdateSettings.mockRejectedValue(new Error('save failed'))
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    fireEvent.click(screen.getByText('Save Settings'))
    await waitFor(() => screen.getByText(/Failed to save settings/i))
  })

  it('renders engine choices in the select', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    const options = screen.getAllByRole('option')
    const optionValues = options.map((o) => o.textContent)
    expect(optionValues).toContain('auto')
    expect(optionValues).toContain('http')
    expect(optionValues).toContain('yt-dlp')
  })

  it('calls browseFolder when Browse button is clicked', async () => {
    setupMocks()
    mockBrowseFolder.mockResolvedValue({ path: 'C:\\NewFolder' })
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    fireEvent.click(screen.getByText('Browse'))
    await waitFor(() => expect(mockBrowseFolder).toHaveBeenCalledOnce())
  })

  it('updates the directory input when browse returns a path', async () => {
    setupMocks()
    mockBrowseFolder.mockResolvedValue({ path: 'D:\\MyDownloads' })
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    fireEvent.click(screen.getByText('Browse'))
    await waitFor(() => screen.getByDisplayValue('D:\\MyDownloads'))
  })

  it('resets directory to default when Reset button is clicked', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)

    const input = screen.getByDisplayValue('C:\\Users\\user\\Downloads') as HTMLInputElement
    fireEvent.change(input, { target: { value: 'Z:\\Somewhere' } })
    expect(input.value).toBe('Z:\\Somewhere')

    fireEvent.click(screen.getByText('Reset to default'))
    expect(input.value).toBe('C:\\Users\\user\\Downloads')
  })

  it('renders the cloud AI toggle with the Groq key hint', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    expect(
      screen.getByText('Use cloud AI for complex queries (requires Groq API key)'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Groq API key not set — set ATLAS_GROQ_API_KEY to enable/i),
    ).toBeInTheDocument()
  })

  it('labels the cloud AI toggle as opt-in once a Groq key is configured', async () => {
    mockFetchSettings.mockResolvedValue(baseSettings)
    mockFetch.mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          enable_llm: true,
          enable_media_agent: true,
          enable_verification_agent: true,
          enable_cloud_ai: false,
          enable_bt_seeding: false,
          groq_key_available: true,
          max_concurrent_downloads: 3,
          max_concurrent_conversions: 2,
          low_spec_mode: false,
        }),
    })
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    expect(
      screen.getByText(/Opt-in: escalate hard queries to Groq \(Llama 3\.3 70B\)/i),
    ).toBeInTheDocument()
  })

  it('patches enable_cloud_ai when the cloud AI toggle is switched on', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)

    const checkboxes = screen.getAllByRole('checkbox')
    fireEvent.click(checkboxes[checkboxes.length - 1])

    await waitFor(() => {
      const patchCall = mockFetch.mock.calls.find(
        ([, init]) => (init as RequestInit | undefined)?.method === 'PATCH',
      )
      expect(patchCall).toBeDefined()
      const init = patchCall?.[1] as RequestInit
      expect(JSON.parse(String(init.body))).toMatchObject({ enable_cloud_ai: true })
    })
  })

  it('renders the BitTorrent seeding toggle with its opt-in hint', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    expect(
      screen.getByText('Help other Atlas users download faster (seed AI model via BitTorrent)'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/share the downloaded AI model over BitTorrent/i),
    ).toBeInTheDocument()
  })

  it('patches enable_bt_seeding when the seeding toggle is switched on', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)

    const seedingLabel = screen
      .getByText(/share the downloaded AI model over BitTorrent/i)
      .closest('label')
    const seedingInput = seedingLabel?.querySelector(
      'input[type="checkbox"]',
    ) as HTMLInputElement
    fireEvent.click(seedingInput)

    await waitFor(() => {
      const patchCall = mockFetch.mock.calls.find(
        ([, init]) => (init as RequestInit | undefined)?.method === 'PATCH',
      )
      expect(patchCall).toBeDefined()
      const init = patchCall?.[1] as RequestInit
      expect(JSON.parse(String(init.body))).toMatchObject({ enable_bt_seeding: true })
    })
  })

  it('shows the model swarm magnet link when the backend exposes one', async () => {
    mockFetchSettings.mockResolvedValue(baseSettings)
    mockFetch.mockResolvedValue({
      ok: true,
      json: () =>
        Promise.resolve({
          enable_llm: true,
          enable_media_agent: true,
          enable_verification_agent: true,
          enable_cloud_ai: false,
          enable_bt_seeding: true,
          groq_key_available: false,
          max_concurrent_downloads: 3,
          max_concurrent_conversions: 2,
          low_spec_mode: false,
          bt_seed_magnet: 'magnet:?xt=urn:btih:abc123&dn=model.gguf',
        }),
    })
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    expect(
      screen.getByText(/share it with another Atlas install so it can pull the model from peers/i),
    ).toBeInTheDocument()
    expect(screen.getByText('magnet:?xt=urn:btih:abc123&dn=model.gguf')).toBeInTheDocument()
  })

  it('hides the magnet link when no torrent has been generated yet', async () => {
    setupMocks()
    render(<SettingsPage />)
    await waitFor(() => screen.queryByText('Loading...') === null)
    expect(
      screen.queryByText(/model swarm magnet link/i),
    ).not.toBeInTheDocument()
  })
})
