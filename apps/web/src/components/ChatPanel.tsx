import { useEffect, useRef, useState } from 'react'
import { sendChatMessage, type ChatResponse } from '../api/chat'
import { getLLMStatus, initLLM, type LLMStatus } from '../api/client'
import { useTypewriter } from '../hooks/useTypewriter'

const LLM_STATUS_POLL_MS = 5_000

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

const PRIORITY_COLORS: Record<string, { bg: string; border: string; text: string }> = {
  critical: { bg: '#fff5f5', border: '#fecaca', text: '#991b1b' },
  high: { bg: '#fef3c7', border: '#f59e0b', text: '#b45309' },
  normal: { bg: '#f1f5f9', border: '#e2e8f0', text: '#64748b' },
  low: { bg: '#f8fafc', border: '#e2e8f0', text: '#94a3b8' },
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
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 4,
        padding: '12px 14px',
        borderRadius: '4px 16px 16px 16px',
        backgroundColor: '#13131f',
        border: '1px solid #1e1b4b',
        boxShadow: '0 1px 4px rgba(0,0,0,0.3)',
        width: 'fit-content',
      }}
      aria-label="Atlas is thinking"
    >
      <span style={{ fontSize: 11, color: '#94a3b8', marginRight: 2 }}>Thinking...</span>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          style={{
            width: 6,
            height: 6,
            borderRadius: '50%',
            backgroundColor: '#94a3b8',
            display: 'inline-block',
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

function MessageStateBadge({ state }: { state?: Message['state'] }) {
  if (!state || state === 'normal') return null

  const styles: Record<string, { bg: string; color: string; label: string }> = {
    clarifying: { bg: '#fffbf0', color: '#b45309', label: '?' },
    executing: { bg: '#ecfeff', color: '#0891b2', label: '...' },
    success: { bg: '#f0fdf4', color: '#166534', label: '\u2713' },
    failure: { bg: '#fff5f5', color: '#991b1b', label: '\u2715' },
  }

  const s = styles[state]
  if (!s) return null

  return (
    <span
      title={state}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        width: 18,
        height: 18,
        borderRadius: '50%',
        backgroundColor: s.bg,
        color: s.color,
        fontSize: 10,
        fontWeight: 700,
        flexShrink: 0,
        marginLeft: 4,
      }}
    >
      {s.label}
    </span>
  )
}

function DownloadCardBubble({
  card,
  onView,
}: {
  card: NonNullable<ChatResponse['download_card']>
  onView?: () => void
}) {
  const pc = PRIORITY_COLORS[card.priority] ?? PRIORITY_COLORS.normal
  return (
    <div
      style={{
        marginTop: 8,
        backgroundColor: '#fffbf0',
        border: '1px solid #fde68a',
        borderRadius: 8,
        padding: '10px 12px',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <span
          style={{
            color: '#1e293b',
            fontWeight: 600,
            fontSize: 12,
            fontFamily: '"JetBrains Mono", monospace',
          }}
        >
          {card.filename}
        </span>
        <span
          style={{
            padding: '2px 8px',
            borderRadius: 4,
            fontSize: 10,
            fontWeight: 600,
            backgroundColor: pc.bg,
            color: pc.text,
            border: `1px solid ${pc.border}`,
          }}
        >
          {card.priority}
        </span>
      </div>
      {card.engine && (
        <div
          style={{
            marginTop: 4,
            display: 'inline-block',
            backgroundColor: '#f1f5f9',
            color: '#64748b',
            fontSize: 10,
            padding: '1px 6px',
            borderRadius: 4,
          }}
        >
          {card.engine}
        </div>
      )}
      <div
        style={{
          marginTop: 4,
          color: '#94a3b8',
          fontFamily: '"JetBrains Mono", monospace',
          fontSize: 10,
        }}
      >
        {card.download_id.slice(0, 8)}
      </div>
      {onView && (
        <button
          onClick={onView}
          style={{
            marginTop: 6,
            fontSize: 11,
            color: '#f59e0b',
            background: 'none',
            border: 'none',
            cursor: 'pointer',
            padding: 0,
            textDecoration: 'underline',
          }}
        >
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
    background: #f59e0b;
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
  const [llmStatus, setLlmStatus] = useState<LLMStatus | null>(null)
  const sessionId = useRef(`atlas-${Date.now()}-${Math.random().toString(36).slice(2)}`)
  const bottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    // Load and poll LLM status to surface model download progress.
    let cancelled = false
    const poll = async () => {
      try {
        const s = await getLLMStatus()
        if (!cancelled) setLlmStatus(s)
      } catch {
        // non-fatal
      }
    }
    poll()
    const timer = setInterval(poll, LLM_STATUS_POLL_MS)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [])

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
      } else if (
        response.action_type === 'StartDownload' ||
        response.action_type === 'PauseDownload' ||
        response.action_type === 'ResumeDownload' ||
        response.action_type === 'CancelDownload' ||
        response.action_type === 'RetryDownload'
      ) {
        msgState =
          response.reply.toLowerCase().includes('could not') ||
          response.reply.toLowerCase().includes('failed')
            ? 'failure'
            : 'success'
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

  const isEmpty = messages.length === 0 && !loading

  return (
    <div
      data-testid="chat-panel"
      className="fixed top-0 right-0 h-screen flex flex-col z-50"
      style={{
        width: 'min(420px, 100vw)',
        backgroundColor: '#13131f',
        borderLeft: '1px solid #1e1b4b',
        boxShadow: '-8px 0 32px rgba(0,0,0,0.5)',
      }}
    >
      {/* Header */}
      <div
        style={{
          height: 64,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 16px',
          flexShrink: 0,
          backgroundColor: '#13131f',
          borderBottom: '1px solid #1e1b4b',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <AtlasIcon />
          <span
            style={{
              color: '#e2e8f0',
              fontWeight: 700,
              fontSize: 15,
              fontFamily: '"Inter", sans-serif',
            }}
          >
            AI Chat
          </span>
          {/* LLM status dot */}
          {llmStatus && !llmStatus.ready && llmStatus.status !== 'disabled' ? (
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: '50%',
                backgroundColor: '#f59e0b',
                display: 'inline-block',
              }}
              title={
                llmStatus.status === 'downloading'
                  ? `Downloading AI model (${llmStatus.download_progress.toFixed(0)}%)…`
                  : llmStatus.status === 'loading'
                  ? 'Loading AI model…'
                  : llmStatus.status === 'error'
                  ? `AI model error: ${llmStatus.error ?? ''}`
                  : 'AI model not downloaded'
              }
            />
          ) : (
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: '50%',
                backgroundColor: '#10b981',
                display: 'inline-block',
                animation: 'statusPulse 2s ease-in-out infinite',
              }}
              title="AI ready"
            />
          )}
          {/* Trigger download when model not yet fetched */}
          {llmStatus?.status === 'not_downloaded' && (
            <button
              onClick={() => initLLM().catch(() => {})}
              style={{
                fontSize: 10,
                color: '#f59e0b',
                background: 'none',
                border: 'none',
                cursor: 'pointer',
                padding: 0,
                textDecoration: 'underline',
              }}
              title="Download AI model (~2.3 GB)"
            >
              Prepare AI
            </button>
          )}
          {llmStatus?.status === 'downloading' && (
            <span style={{ fontSize: 10, color: '#94a3b8' }}>
              {llmStatus.download_progress.toFixed(0)}%
            </span>
          )}
        </div>
        <button
          onClick={onClose}
          aria-label="Close chat panel"
          style={{
            width: 32,
            height: 32,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            borderRadius: 6,
            border: 'none',
            background: 'none',
            cursor: 'pointer',
            color: '#94a3b8',
          }}
          onMouseEnter={(e) => { e.currentTarget.style.color = '#e2e8f0' }}
          onMouseLeave={(e) => { e.currentTarget.style.color = '#94a3b8' }}
        >
          <CloseIcon />
        </button>
      </div>

      {/* LLM status banner: shown when model is not ready */}
      {llmStatus && llmStatus.status !== 'ready' && llmStatus.status !== 'disabled' && (
        <div
          style={{
            flexShrink: 0,
            backgroundColor: '#fffbf0',
            borderBottom: '1px solid #fde68a',
            padding: '8px 16px',
            display: 'flex',
            alignItems: 'center',
            gap: 8,
            fontSize: 12,
            color: '#b45309',
          }}
        >
          <span style={{ flex: 1 }}>
            AI model: <strong>{llmStatus.status}</strong>
            {llmStatus.error ? ` — ${llmStatus.error}` : ''}
          </span>
          {llmStatus.status === 'downloading' && (
            <progress
              value={llmStatus.download_progress}
              max={100}
              style={{ width: 80, height: 6, accentColor: '#f59e0b' }}
              aria-label={`Download progress ${llmStatus.download_progress.toFixed(0)}%`}
            />
          )}
          <button
            onClick={() => initLLM().catch(() => {})}
            style={{
              fontSize: 11,
              color: '#f59e0b',
              background: 'none',
              border: '1px solid #fde68a',
              borderRadius: 4,
              cursor: 'pointer',
              padding: '2px 8px',
              fontWeight: 600,
            }}
          >
            Prepare AI
          </button>
        </div>
      )}

      {/* Message area */}
      <div
        style={{
          flex: 1,
          overflowY: 'auto',
          padding: 16,
          backgroundColor: '#0c0c18',
          display: 'flex',
          flexDirection: 'column',
          gap: 12,
        }}
      >
        {isEmpty && (
          <div
            style={{
              flex: 1,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              gap: 8,
              paddingTop: 40,
            }}
          >
            <AtlasIconLarge />
            <p
              style={{
                color: '#e2e8f0',
                fontWeight: 600,
                fontSize: 15,
                margin: '8px 0 0 0',
              }}
            >
              Atlas AI is ready.
            </p>
            <p style={{ color: '#94a3b8', fontSize: 13, margin: '2px 0 16px 0' }}>
              Ask me to download anything.
            </p>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: '1fr 1fr',
                gap: 8,
                width: '100%',
              }}
            >
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => handleSend(prompt)}
                  style={{
                    padding: '8px 10px',
                    borderRadius: 8,
                    fontSize: 12,
                    textAlign: 'left',
                    backgroundColor: '#13131f',
                    border: '1px solid #1e1b4b',
                    color: '#a5b4fc',
                    cursor: 'pointer',
                    transition: 'all 0.15s',
                    lineHeight: 1.4,
                  }}
                  onMouseEnter={(e) => {
                    const el = e.currentTarget
                    el.style.borderColor = '#7c3aed'
                    el.style.color = '#c4b5fd'
                    el.style.backgroundColor = 'rgba(124,58,237,0.15)'
                  }}
                  onMouseLeave={(e) => {
                    const el = e.currentTarget
                    el.style.borderColor = '#1e1b4b'
                    el.style.color = '#a5b4fc'
                    el.style.backgroundColor = '#13131f'
                  }}
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, idx) => {
          const isLastAssistant = msg.role === 'assistant' && idx === messages.length - 1

          if (msg.role === 'user') {
            return (
              <div key={msg.id} style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end' }}>
                <div
                  style={{
                    maxWidth: '80%',
                    padding: '10px 14px',
                    borderRadius: '16px 16px 4px 16px',
                    background: 'linear-gradient(135deg, #f59e0b, #d97706)',
                    color: '#ffffff',
                    fontSize: 13,
                    wordBreak: 'break-word',
                  }}
                >
                  {msg.content}
                </div>
                <span
                  style={{
                    fontSize: 10,
                    color: '#94a3b8',
                    marginTop: 3,
                    paddingRight: 2,
                    fontFamily: '"JetBrains Mono", monospace',
                  }}
                >
                  {formatTime(msg.timestamp)}
                </span>
              </div>
            )
          }

          return (
            <div key={msg.id} style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start' }}>
              <div
                style={{
                  maxWidth: '85%',
                  padding: '12px 14px',
                  borderRadius: '4px 16px 16px 16px',
                  backgroundColor: '#13131f',
                  border: '1px solid #1e1b4b',
                  boxShadow: '0 1px 4px rgba(0,0,0,0.3)',
                  color: '#e2e8f0',
                  fontSize: 13,
                  lineHeight: 1.6,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 2 }}>
                  <TypewriterMessage content={msg.content} isLatest={isLastAssistant} />
                  <MessageStateBadge state={msg.state} />
                </div>
                {msg.downloadCard && (
                  <DownloadCardBubble card={msg.downloadCard} onView={onViewDownloads} />
                )}
              </div>
              <span
                style={{
                  fontSize: 10,
                  color: '#94a3b8',
                  marginTop: 3,
                  paddingLeft: 2,
                  fontFamily: '"JetBrains Mono", monospace',
                }}
              >
                {formatTime(msg.timestamp)}
              </span>
            </div>
          )
        })}

        {loading && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start' }}>
            <TypingIndicator />
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input bar */}
      <div
        style={{
          height: 60,
          flexShrink: 0,
          padding: '0 12px',
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          backgroundColor: '#13131f',
          borderTop: '1px solid #1e1b4b',
        }}
      >
        <input
          ref={inputRef}
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask Atlas AI..."
          disabled={loading}
          aria-label="Chat message input"
          style={{
            flex: 1,
            backgroundColor: '#0c0c18',
            border: '1px solid #1e1b4b',
            borderRadius: 24,
            padding: '10px 16px',
            fontSize: 13,
            color: '#e2e8f0',
            outline: 'none',
            transition: 'border-color 0.15s, background-color 0.15s',
          }}
          onFocus={(e) => {
            e.currentTarget.style.borderColor = '#7c3aed'
            e.currentTarget.style.backgroundColor = 'rgba(124,58,237,0.1)'
          }}
          onBlur={(e) => {
            e.currentTarget.style.borderColor = '#1e1b4b'
            e.currentTarget.style.backgroundColor = '#0c0c18'
          }}
        />
        <button
          onClick={() => handleSend(input)}
          disabled={loading || !input.trim()}
          aria-label="Send message"
          style={{
            width: 36,
            height: 36,
            borderRadius: '50%',
            border: 'none',
            cursor: loading || !input.trim() ? 'not-allowed' : 'pointer',
            backgroundColor: loading || !input.trim() ? '#e2e8f0' : '#f59e0b',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            flexShrink: 0,
            transition: 'background-color 0.15s',
          }}
          onMouseEnter={(e) => {
            if (!loading && input.trim()) {
              e.currentTarget.style.backgroundColor = '#d97706'
            }
          }}
          onMouseLeave={(e) => {
            if (!loading && input.trim()) {
              e.currentTarget.style.backgroundColor = '#f59e0b'
            }
          }}
        >
          <SendIcon disabled={loading || !input.trim()} />
        </button>
      </div>
    </div>
  )
}

function AtlasIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <circle cx="10" cy="10" r="8.5" stroke="#f59e0b" strokeWidth="1.5" />
      <ellipse cx="10" cy="10" rx="4" ry="8.5" stroke="#f59e0b" strokeWidth="1.2" />
      <line x1="1.5" y1="10" x2="18.5" y2="10" stroke="#f59e0b" strokeWidth="1.2" />
    </svg>
  )
}

function AtlasIconLarge() {
  return (
    <svg width="40" height="40" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <circle cx="20" cy="20" r="17" stroke="#f59e0b" strokeWidth="2" />
      <ellipse cx="20" cy="20" rx="8" ry="17" stroke="#f59e0b" strokeWidth="1.5" />
      <line x1="3" y1="20" x2="37" y2="20" stroke="#f59e0b" strokeWidth="1.5" />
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

function SendIcon({ disabled }: { disabled: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M2 7h10M7 2l5 5-5 5"
        stroke={disabled ? '#94a3b8' : '#ffffff'}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
