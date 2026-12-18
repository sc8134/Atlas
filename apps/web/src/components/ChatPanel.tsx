import { useEffect, useRef, useState } from 'react'
import { sendChatMessage, type ChatResponse } from '../api/chat'
import { useTypewriter } from '../hooks/useTypewriter'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  downloadCard?: ChatResponse['download_card']
  state?: 'clarifying' | 'executing' | 'success' | 'failure' | 'normal'
}

interface ChatPanelProps {
  onClose: () => void
  onViewDownloads?: () => void
}

const SESSION_STORAGE_KEY = 'atlas_chat_history'

const SUGGESTED_PROMPTS = [
  'Download a YouTube video',
  'Check my download queue',
  'What is the fastest engine?',
  'Pause all downloads',
]

const PRIORITY_COLORS: Record<string, string> = {
  critical: '#ef4444',
  high: '#f59e0b',
  normal: '#06b6d4',
  low: '#475569',
}

function formatTime(date: Date): string {
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

function loadHistory(): Message[] {
  try {
    const raw = sessionStorage.getItem(SESSION_STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw) as Array<Record<string, unknown>>
    return parsed.map((m) => ({
      ...m,
      timestamp: new Date(m.timestamp as string),
    })) as Message[]
  } catch {
    return []
  }
}

function saveHistory(messages: Message[]): void {
  try {
    sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(messages))
  } catch {
    // sessionStorage quota exceeded; silently skip
  }
}

function TypingIndicator() {
  return (
    <div
      className="flex items-center gap-1 px-3 py-2 rounded-lg w-fit"
      style={{ backgroundColor: '#0d1f3c' }}
      aria-label="Atlas is thinking"
    >
      <span className="text-[10px] mr-1" style={{ color: '#475569' }}>thinking</span>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="w-1.5 h-1.5 rounded-full"
          style={{
            backgroundColor: '#475569',
            animation: `typing-dot 1.2s ${i * 0.2}s ease-in-out infinite`,
          }}
        />
      ))}
      <style>{`
        @keyframes typing-dot {
          0%, 60%, 100% { opacity: 0.3; transform: translateY(0); }
          30% { opacity: 1; transform: translateY(-3px); }
        }
      `}</style>
    </div>
  )
}

function MessageStateIcon({ state }: { state?: Message['state'] }) {
  if (!state || state === 'normal') return null
  if (state === 'clarifying') return (
    <span className="ml-1 text-xs" style={{ color: '#f59e0b' }} title="Clarifying">?</span>
  )
  if (state === 'executing') return (
    <span className="ml-1 text-xs" style={{ color: '#06b6d4' }} title="Executing">...</span>
  )
  if (state === 'success') return (
    <span className="ml-1 text-xs" style={{ color: '#10b981' }} title="Success">&#10003;</span>
  )
  if (state === 'failure') return (
    <span className="ml-1 text-xs" style={{ color: '#ef4444' }} title="Failed">&#10007;</span>
  )
  return null
}

function DownloadCardBubble({
  card,
  onView,
}: {
  card: NonNullable<ChatResponse['download_card']>
  onView?: () => void
}) {
  return (
    <div
      className="mt-2 rounded-md px-3 py-2 text-xs border"
      style={{ backgroundColor: '#070d1a', borderColor: '#1e3a5f' }}
    >
      <div className="flex items-center justify-between gap-2">
        <span style={{ color: '#94a3b8', fontFamily: '"JetBrains Mono", monospace' }}>
          {card.filename}
        </span>
        <span
          className="px-1.5 py-0.5 rounded text-[10px] font-semibold"
          style={{
            backgroundColor: `${PRIORITY_COLORS[card.priority] ?? '#475569'}22`,
            color: PRIORITY_COLORS[card.priority] ?? '#475569',
            border: `1px solid ${PRIORITY_COLORS[card.priority] ?? '#475569'}44`,
          }}
        >
          {card.priority}
        </span>
      </div>
      {card.engine && (
        <div className="mt-1" style={{ color: '#475569' }}>engine: {card.engine}</div>
      )}
      <div className="mt-1" style={{ color: '#475569', fontFamily: '"JetBrains Mono", monospace' }}>
        id: {card.download_id.slice(0, 8)}
      </div>
      {onView && (
        <button onClick={onView} className="mt-2 text-[10px] underline" style={{ color: '#f59e0b' }}>
          View in Downloads
        </button>
      )}
    </div>
  )
}

const CURSOR_BLINK_CSS = `
  @keyframes cursor-blink {
    0%, 49% { opacity: 1; }
    50%, 100% { opacity: 0; }
  }
  .typewriter-cursor {
    display: inline-block;
    width: 2px;
    height: 1em;
    background: #94a3b8;
    margin-left: 2px;
    vertical-align: text-bottom;
    animation: cursor-blink 530ms step-end infinite;
  }
`

function TypewriterMessage({
  content,
  isLatest,
}: {
  content: string
  isLatest: boolean
}) {
  const { displayed, isDone } = useTypewriter(isLatest ? content : '')

  if (!isLatest) {
    return <span style={{ wordBreak: 'break-word' }}>{content}</span>
  }

  return (
    <>
      <style>{CURSOR_BLINK_CSS}</style>
      <span style={{ wordBreak: 'break-word' }}>
        {displayed}
        {!isDone && <span className="typewriter-cursor" aria-hidden="true" />}
      </span>
    </>
  )
}

export default function ChatPanel({ onClose, onViewDownloads }: ChatPanelProps) {
  const [messages, setMessages] = useState<Message[]>(loadHistory)
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const sessionId = useRef(`atlas-${Date.now()}-${Math.random().toString(36).slice(2)}`)
  const bottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  // Persist chat history to sessionStorage whenever messages change
  useEffect(() => {
    saveHistory(messages)
  }, [messages])

  useEffect(() => {
    if (bottomRef.current && typeof bottomRef.current.scrollIntoView === 'function') {
      bottomRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages, loading])

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  async function handleSend(text: string) {
    const trimmed = text.trim()
    if (!trimmed || loading) return

    const userMsg: Message = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: trimmed,
      timestamp: new Date(),
    }
    setMessages((prev) => [...prev, userMsg])
    setInput('')
    setLoading(true)

    try {
      const response = await sendChatMessage(sessionId.current, trimmed)

      let msgState: Message['state'] = 'normal'
      if (response.clarification_needed) {
        msgState = 'clarifying'
      } else if (response.download_card) {
        msgState = 'success'
      } else if (response.action_type === 'StartDownload' || response.action_type === 'PauseDownload' ||
                 response.action_type === 'ResumeDownload' || response.action_type === 'CancelDownload' ||
                 response.action_type === 'RetryDownload') {
        msgState = response.reply.toLowerCase().includes('could not') ||
                   response.reply.toLowerCase().includes('failed') ? 'failure' : 'success'
      }

      const reply =
        response.clarification_needed && response.clarification_question
          ? response.clarification_question
          : response.reply

      const aiMsg: Message = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        content: reply,
        timestamp: new Date(),
        downloadCard: response.download_card ?? undefined,
        state: msgState,
      }
      setMessages((prev) => [...prev, aiMsg])
    } catch {
      const errMsg: Message = {
        id: `e-${Date.now()}`,
        role: 'assistant',
        content: 'Could not reach Atlas AI. Make sure the service is running.',
        timestamp: new Date(),
        state: 'failure',
      }
      setMessages((prev) => [...prev, errMsg])
    } finally {
      setLoading(false)
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend(input)
    }
  }

  return (
    <div
      data-testid="chat-panel"
      className="fixed top-0 right-0 h-screen flex flex-col z-50 shadow-2xl"
      style={{
        width: 'min(400px, 100vw)',
        backgroundColor: '#070d1a',
        borderLeft: '1px solid #1e3a5f',
      }}
    >
      {/* Header */}
      <div
        className="flex items-center justify-between px-4 py-3 shrink-0 border-b"
        style={{ borderColor: '#1e3a5f' }}
      >
        <div className="flex items-center gap-2">
          <ChatIcon />
          <span
            className="text-sm font-semibold tracking-wide"
            style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif' }}
          >
            AI Chat
          </span>
        </div>
        <button
          onClick={onClose}
          aria-label="Close chat panel"
          className="w-7 h-7 flex items-center justify-center rounded transition-colors"
          style={{ color: '#475569' }}
          onMouseEnter={(e) => ((e.currentTarget as HTMLButtonElement).style.color = '#f1f5f9')}
          onMouseLeave={(e) => ((e.currentTarget as HTMLButtonElement).style.color = '#475569')}
        >
          <CloseIcon />
        </button>
      </div>

      {/* Message area */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
        {messages.length === 0 && !loading && (
          <div className="space-y-3">
            <p className="text-xs text-center" style={{ color: '#475569' }}>
              Atlas AI is ready. Try one of these:
            </p>
            <div className="grid grid-cols-2 gap-2">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => handleSend(prompt)}
                  className="px-2 py-2 rounded text-xs text-left transition-colors border"
                  style={{ backgroundColor: '#0d1f3c', borderColor: '#1e3a5f', color: '#94a3b8' }}
                  onMouseEnter={(e) => {
                    const el = e.currentTarget as HTMLButtonElement
                    el.style.borderColor = '#f59e0b44'
                    el.style.color = '#f1f5f9'
                  }}
                  onMouseLeave={(e) => {
                    const el = e.currentTarget as HTMLButtonElement
                    el.style.borderColor = '#1e3a5f'
                    el.style.color = '#94a3b8'
                  }}
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, idx) => {
          const isClarifying = msg.state === 'clarifying'
          const assistantBg = isClarifying
            ? 'rgba(245,158,11,0.08)'
            : '#0d1f3c'
          const assistantBorder = isClarifying
            ? 'rgba(245,158,11,0.3)'
            : '#1e3a5f'
          const isLastAssistant =
            msg.role === 'assistant' &&
            idx === messages.length - 1

          return (
            <div
              key={msg.id}
              className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'}`}
            >
              <div
                className="max-w-[85%] px-3 py-2 rounded-lg text-sm"
                style={
                  msg.role === 'user'
                    ? {
                        backgroundColor: 'rgba(245, 158, 11, 0.12)',
                        border: '1px solid rgba(245, 158, 11, 0.25)',
                        color: '#f1f5f9',
                      }
                    : {
                        backgroundColor: assistantBg,
                        border: `1px solid ${assistantBorder}`,
                        color: '#f1f5f9',
                      }
                }
              >
                <div className="flex items-start gap-1">
                  {msg.role === 'assistant' ? (
                    <TypewriterMessage content={msg.content} isLatest={isLastAssistant} />
                  ) : (
                    <span className="flex-1" style={{ wordBreak: 'break-word' }}>{msg.content}</span>
                  )}
                  <MessageStateIcon state={msg.state} />
                </div>
                {msg.downloadCard && (
                  <DownloadCardBubble card={msg.downloadCard} onView={onViewDownloads} />
                )}
              </div>
              <span
                className="text-[10px] mt-0.5 px-1"
                style={{ color: '#334155', fontFamily: '"JetBrains Mono", monospace' }}
              >
                {formatTime(msg.timestamp)}
              </span>
            </div>
          )
        })}

        {loading && (
          <div className="flex flex-col items-start">
            <TypingIndicator />
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input bar */}
      <div className="shrink-0 px-3 py-3 border-t" style={{ borderColor: '#1e3a5f' }}>
        <div
          className="flex items-center gap-2 rounded-lg px-3 py-2 border"
          style={{ backgroundColor: '#0d1f3c', borderColor: '#1e3a5f' }}
        >
          <input
            ref={inputRef}
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask Atlas AI..."
            disabled={loading}
            className="flex-1 bg-transparent text-sm outline-none"
            style={{ color: '#f1f5f9' }}
            aria-label="Chat message input"
          />
          <button
            onClick={() => handleSend(input)}
            disabled={loading || !input.trim()}
            aria-label="Send message"
            className="w-7 h-7 flex items-center justify-center rounded transition-opacity"
            style={{
              backgroundColor: '#f59e0b',
              opacity: loading || !input.trim() ? 0.4 : 1,
            }}
          >
            <SendIcon />
          </button>
        </div>
      </div>
    </div>
  )
}

function ChatIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M2 3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H9l-3 2v-2H3a1 1 0 0 1-1-1V3Z"
        stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"
      />
    </svg>
  )
}

function CloseIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M2 2l10 10M12 2L2 12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

function SendIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M1 6h10M6 1l5 5-5 5" stroke="#070d1a" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
