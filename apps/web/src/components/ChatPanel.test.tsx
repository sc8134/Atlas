import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import ChatPanel from './ChatPanel'
import * as chatApi from '../api/chat'

vi.mock('../api/chat', () => ({
  sendChatMessage: vi.fn(),
  getSession: vi.fn(),
  deleteSession: vi.fn(),
}))

const mockSend = vi.mocked(chatApi.sendChatMessage)

const baseResponse: chatApi.ChatResponse = {
  intent: 'greet',
  confidence: 0.95,
  action_type: 'SystemStatus',
  reply: 'Hello! I am Atlas AI.',
  clarification_needed: false,
  clarification_question: null,
  download_card: null,
  session_id: 'test-sid',
}

describe('ChatPanel', () => {
  afterEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
  })

  it('renders the panel with header', () => {
    render(<ChatPanel onClose={vi.fn()} />)
    expect(screen.getByText('AI Chat')).toBeInTheDocument()
  })

  it('renders the close button', () => {
    render(<ChatPanel onClose={vi.fn()} />)
    expect(screen.getByLabelText('Close chat panel')).toBeInTheDocument()
  })

  it('calls onClose when close button is clicked', () => {
    const onClose = vi.fn()
    render(<ChatPanel onClose={onClose} />)
    fireEvent.click(screen.getByLabelText('Close chat panel'))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('renders suggested prompts when no messages', () => {
    render(<ChatPanel onClose={vi.fn()} />)
    expect(screen.getByText('Download a YouTube video')).toBeInTheDocument()
    expect(screen.getAllByText('Pause all downloads').length).toBeGreaterThan(0)
  })

  it('renders the message input', () => {
    render(<ChatPanel onClose={vi.fn()} />)
    expect(screen.getByLabelText('Chat message input')).toBeInTheDocument()
  })

  it('renders the send button', () => {
    render(<ChatPanel onClose={vi.fn()} />)
    expect(screen.getByLabelText('Send message')).toBeInTheDocument()
  })

  it('submits a message when send button is clicked', async () => {
    mockSend.mockResolvedValue(baseResponse)
    render(<ChatPanel onClose={vi.fn()} />)
    const input = screen.getByLabelText('Chat message input')
    fireEvent.change(input, { target: { value: 'hello' } })
    fireEvent.click(screen.getByLabelText('Send message'))
    await waitFor(() => expect(mockSend).toHaveBeenCalled())
    expect(mockSend).toHaveBeenCalledWith(expect.any(String), 'hello')
  })

  it('submits a message on Enter key', async () => {
    mockSend.mockResolvedValue(baseResponse)
    render(<ChatPanel onClose={vi.fn()} />)
    const input = screen.getByLabelText('Chat message input')
    fireEvent.change(input, { target: { value: 'hello' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter' })
    await waitFor(() => expect(mockSend).toHaveBeenCalled())
  })

  it('displays user message in the chat after sending', async () => {
    mockSend.mockResolvedValue(baseResponse)
    render(<ChatPanel onClose={vi.fn()} />)
    const input = screen.getByLabelText('Chat message input')
    fireEvent.change(input, { target: { value: 'hello atlas' } })
    fireEvent.click(screen.getByLabelText('Send message'))
    await waitFor(() => expect(screen.getAllByText('hello atlas').length).toBeGreaterThan(0))
  })

  it('displays AI response after sending', async () => {
    mockSend.mockResolvedValue(baseResponse)
    render(<ChatPanel onClose={vi.fn()} />)
    const input = screen.getByLabelText('Chat message input')
    fireEvent.change(input, { target: { value: 'hi' } })
    fireEvent.click(screen.getByLabelText('Send message'))
    await waitFor(() =>
      expect(screen.getAllByText('Hello! I am Atlas AI.').length).toBeGreaterThan(0),
    )
  })

  it('shows download card when response includes one', async () => {
    const withCard: chatApi.ChatResponse = {
      ...baseResponse,
      intent: 'download_file',
      action_type: 'StartDownload',
      reply: 'Download queued.',
      download_card: {
        download_id: 'abc-123-def',
        filename: 'file.zip',
        engine: 'http',
        priority: 'normal',
      },
    }
    mockSend.mockResolvedValue(withCard)
    render(<ChatPanel onClose={vi.fn()} />)
    const input = screen.getByLabelText('Chat message input')
    fireEvent.change(input, { target: { value: 'download file.zip' } })
    fireEvent.click(screen.getByLabelText('Send message'))
    await waitFor(() => expect(screen.getByText('file.zip')).toBeInTheDocument())
    expect(screen.getByText('normal')).toBeInTheDocument()
  })

  it('shows error message when API call fails', async () => {
    mockSend.mockRejectedValue(new Error('Network error'))
    render(<ChatPanel onClose={vi.fn()} />)
    const input = screen.getByLabelText('Chat message input')
    fireEvent.change(input, { target: { value: 'hello' } })
    fireEvent.click(screen.getByLabelText('Send message'))
    await waitFor(() =>
      expect(screen.getByText(/Could not reach Atlas AI/)).toBeInTheDocument(),
    )
  })

  it('clears input after submitting', async () => {
    mockSend.mockResolvedValue(baseResponse)
    render(<ChatPanel onClose={vi.fn()} />)
    const input = screen.getByLabelText('Chat message input') as HTMLInputElement
    fireEvent.change(input, { target: { value: 'hello' } })
    fireEvent.click(screen.getByLabelText('Send message'))
    await waitFor(() => expect(input.value).toBe(''))
  })

  it('send button is disabled when input is empty', () => {
    render(<ChatPanel onClose={vi.fn()} />)
    const btn = screen.getByLabelText('Send message') as HTMLButtonElement
    expect(btn.disabled).toBe(true)
  })

  it('clicking a suggested prompt sends it as a message', async () => {
    mockSend.mockResolvedValue(baseResponse)
    render(<ChatPanel onClose={vi.fn()} />)
    const prompts = screen.getAllByText('Pause all downloads')
    fireEvent.click(prompts[0])
    await waitFor(() =>
      expect(mockSend).toHaveBeenCalledWith(expect.any(String), 'Pause all downloads'),
    )
  })
})
