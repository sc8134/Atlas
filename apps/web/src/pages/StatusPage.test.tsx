import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import StatusPage from './StatusPage'
import * as client from '../api/client'

vi.mock('../api/client', () => ({
  fetchHealth: vi.fn(),
  listEngines: vi.fn().mockResolvedValue([]),
  listAgents: vi.fn().mockResolvedValue([]),
  getBusStats: vi.fn().mockResolvedValue({
    total_published: 0,
    total_delivered: 0,
    total_dead_letters: 0,
    active_topics: [],
    topic_counts: {},
  }),
  getLLMStatus: vi.fn().mockResolvedValue({
    status: 'ready',
    model: 'test-model',
    ready: true,
    download_progress: 0,
    error: null,
    groq_available: false,
  }),
  getTinyLLMStatus: vi.fn().mockResolvedValue({
    status: 'ready',
    model: 'qwen2.5-0.5b-instruct-q4_k_m.gguf',
    ready: true,
    download_progress: 0,
    error: null,
    groq_available: false,
  }),
  restartAgent: vi.fn(),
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

const mockFetchHealth = vi.mocked(client.fetchHealth)

describe('StatusPage', () => {
  afterEach(() => vi.clearAllMocks())

  it('shows loading state initially', () => {
    mockFetchHealth.mockImplementation(() => new Promise(() => {}))
    render(<StatusPage />)
    expect(screen.getByText('Loading service status…')).toBeInTheDocument()
  })

  it('renders health data after load', async () => {
    mockFetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'atlas-service',
      version: '0.1.0',
      uptime_seconds: 3665,
    })
    render(<StatusPage />)
    await waitFor(() => expect(screen.queryByText('Loading service status…')).not.toBeInTheDocument())
    expect(screen.getByText('ok')).toBeInTheDocument()
    expect(screen.getByText('0.1.0')).toBeInTheDocument()
    expect(screen.getByText('1h 1m 5s')).toBeInTheDocument()
  })

  it('shows the tiny AI model card with the Qwen model name', async () => {
    mockFetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'atlas-service',
      version: '0.1.0',
      uptime_seconds: 10,
    })
    render(<StatusPage />)
    await waitFor(() => expect(screen.queryByText('Loading service status…')).not.toBeInTheDocument())
    expect(screen.getByText('TINY AI MODEL')).toBeInTheDocument()
    expect(screen.getByText('qwen2.5-0.5b-instruct-q4_k_m.gguf')).toBeInTheDocument()
    expect(screen.getAllByText('Ready').length).toBeGreaterThanOrEqual(1)
    expect(
      screen.getByText(/Handles quick commands the intent classifier misses/i),
    ).toBeInTheDocument()
  })

  it('shows the tiny model as installing while it downloads', async () => {
    const { getTinyLLMStatus } = await import('../api/client')
    vi.mocked(getTinyLLMStatus).mockResolvedValueOnce({
      status: 'downloading',
      model: 'qwen2.5-0.5b-instruct-q4_k_m.gguf',
      ready: false,
      download_progress: 42,
      error: null,
      groq_available: false,
    })
    mockFetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'atlas-service',
      version: '0.1.0',
      uptime_seconds: 10,
    })
    render(<StatusPage />)
    await waitFor(() => expect(screen.getByText('Installing…')).toBeInTheDocument())
    expect(screen.getByText('42%')).toBeInTheDocument()
  })

  it('shows an error message when the fetch fails', async () => {
    const { AtlasApiError } = await import('../api/client')
    mockFetchHealth.mockRejectedValue(new AtlasApiError(503, 'unavailable', 'service down'))
    render(<StatusPage />)
    await waitFor(() => expect(screen.queryByText('Loading service status…')).not.toBeInTheDocument())
    expect(screen.getByText('service down')).toBeInTheDocument()
  })
})
