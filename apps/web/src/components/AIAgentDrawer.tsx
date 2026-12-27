import { useEffect, useRef, useState } from 'react'
import { sendChatMessage, type ChatResponse } from '../api/chat'
import {
  getLLMStatus,
  getModelDownloadStatus,
  startModelDownload,
  type LLMStatus,
} from '../api/client'
import { useTypewriter } from '../hooks/useTypewriter'

const LLM_STATUS_POLL_MS = 5_000
const DRAWER_OPEN_KEY = 'atlas_agent_drawer_open'

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  downloadCard?: ChatResponse['download_card']
  toolName?: string
  toolResult?: Record<string, unknown>
  searchResults?: ChatResponse['search_results']
  downloadsList?: ChatResponse['downloads_list']
  systemStatus?: ChatResponse['system_status']
}

const QUICK_ACTIONS = [
  { label: 'Download a video', prompt: 'Download this video: ' },
  { label: 'Search media', prompt: 'Search YouTube for ' },
  { label: 'Convert a file', prompt: 'Convert my file to ' },
  { label: 'System info', prompt: 'What is the system status?' },
]

function formatTime(d: Date): string {
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

function loadDrawerState(): boolean {
  try {
    return localStorage.getItem(DRAWER_OPEN_KEY) === 'true'
  } catch {
    return false
  }
}

function saveDrawerState(open: boolean): void {
  try {
    localStorage.setItem(DRAWER_OPEN_KEY, open ? 'true' : 'false')
  } catch {
    // ignore
  }
}

/** Minimal robot-face SVG avatar — no external image fetch. */
function RobotAvatar() {
  return (
    <svg
      width="36"
      height="36"
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      {/* Head */}
      <rect x="6" y="10" width="24" height="18" rx="4" fill="#1e1b4b" stroke="#7c3aed" strokeWidth="1.5" />
      {/* Antenna */}
      <line x1="18" y1="10" x2="18" y2="5" stroke="#8b5cf6" strokeWidth="1.5" strokeLinecap="round" />
      <circle cx="18" cy="4" r="2" fill="#8b5cf6" />
      {/* Eyes */}
      <rect x="10" y="16" width="5" height="4" rx="1.5" fill="#8b5cf6" opacity="0.9" />
      <rect x="21" y="16" width="5" height="4" rx="1.5" fill="#8b5cf6" opacity="0.9" />
      {/* Mouth */}
      <path d="M12 25 Q18 29 24 25" stroke="#7c3aed" strokeWidth="1.5" fill="none" strokeLinecap="round" />
      {/* Ear bolts */}
      <circle cx="6" cy="19" r="2" fill="#1e1b4b" stroke="#7c3aed" strokeWidth="1" />
      <circle cx="30" cy="19" r="2" fill="#1e1b4b" stroke="#7c3aed" strokeWidth="1" />
    </svg>
  )
}

/** Blinking "online" indicator. */
function OnlineIndicator() {
  return (
    <span
      style={{
        display: 'inline-block',
        width: 8,
        height: 8,
        borderRadius: '50%',
        backgroundColor: '#10b981',
        animation: 'agentPulse 2s ease-in-out infinite',
        flexShrink: 0,
      }}
      title="Online"
    />
  )
}

function TypingDots() {
  return (
    <div style={{ display: 'flex', gap: 4, padding: '10px 12px', alignItems: 'center' }}>
      <span style={{ fontSize: 11, color: '#6d6d8a', marginRight: 2 }}>Thinking</span>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          style={{
            width: 5,
            height: 5,
            borderRadius: '50%',
            backgroundColor: '#8b5cf6',
            display: 'inline-block',
            animation: `agentDot 1.2s ${i * 0.2}s ease-in-out infinite`,
          }}
        />
      ))}
    </div>
  )
}

function TypewriterBubble({ content, live }: { content: string; live: boolean }) {
  const { displayed, isDone } = useTypewriter(live ? content : '')
  if (!live) return <span style={{ wordBreak: 'break-word' }}>{content}</span>
  return (
    <span style={{ wordBreak: 'break-word' }}>
      {displayed}
      {!isDone && (
        <span
          style={{
            display: 'inline-block',
            width: 2,
            height: '1em',
            background: '#8b5cf6',
            marginLeft: 2,
            verticalAlign: 'text-bottom',
            animation: 'agentCursor 530ms step-end infinite',
          }}
          aria-hidden="true"
        />
      )}
    </span>
  )
}

interface AIAgentDrawerProps {
  /** Called when user navigates to downloads from the drawer */
  onViewDownloads?: () => void
}

function _truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max)}…` : text
}

const SEARCH_PLATFORM_COLORS: Record<string, string> = {
  youtube: '#f43f5e',
  vimeo: '#22d3ee',
  web: '#818cf8',
}

function SearchResultsCard({
  results,
  onDownload,
}: {
  results: NonNullable<ChatResponse['search_results']>
  onDownload: (url: string) => void
}) {
  return (
    <div
      style={{
        marginTop: 8,
        padding: 8,
        borderRadius: 6,
        backgroundColor: '#13131f',
        border: '1px solid #2d2b6b',
        fontSize: 11,
        color: '#a5b4fc',
        display: 'flex',
        flexDirection: 'column',
        gap: 6,
      }}
    >
      {results.slice(0, 5).map((r, i) => (
        <div key={`${r.url}-${i}`} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {_truncate(r.title || r.url, 30)}
          </span>
          <span
            style={{
              flexShrink: 0,
              padding: '1px 5px',
              borderRadius: 8,
              fontSize: 9,
              color: '#e2e8f0',
              backgroundColor: SEARCH_PLATFORM_COLORS[(r.platform ?? 'web').toLowerCase()] ?? '#818cf8',
            }}
          >
            {r.platform ?? 'web'}
          </span>
          <button
            onClick={() => onDownload(r.url)}
            style={{
              flexShrink: 0,
              fontSize: 10,
              color: '#8b5cf6',
              background: 'none',
              border: 'none',
              cursor: 'pointer',
              padding: 0,
              textDecoration: 'underline',
            }}
          >
            Download
          </button>
        </div>
      ))}
    </div>
  )
}

const STATUS_DOT_COLORS: Record<string, string> = {
  downloading: '#10b981',
  paused: '#eab308',
  completed: '#3b82f6',
  failed: '#ef4444',
}

function DownloadsListCard({ downloads }: { downloads: NonNullable<ChatResponse['downloads_list']> }) {
  return (
    <div
      style={{
        marginTop: 8,
        padding: 8,
        borderRadius: 6,
        backgroundColor: '#13131f',
        border: '1px solid #2d2b6b',
        fontSize: 11,
        color: '#a5b4fc',
        display: 'flex',
        flexDirection: 'column',
        gap: 6,
      }}
    >
      {downloads.slice(0, 5).map((d) => (
        <div key={d.id} style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {_truncate(d.filename || d.id, 30)}
            </span>
            <span style={{ flexShrink: 0, display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 10 }}>
              <span
                style={{
                  width: 6,
                  height: 6,
                  borderRadius: '50%',
                  backgroundColor: STATUS_DOT_COLORS[d.status] ?? '#818cf8',
                  display: 'inline-block',
                }}
              />
              {d.status}
            </span>
          </div>
          <div style={{ height: 4, borderRadius: 2, backgroundColor: '#1e1b4b', overflow: 'hidden' }}>
            <div
              style={{
                height: '100%',
                width: `${Math.max(0, Math.min(100, d.progress ?? 0))}%`,
                backgroundColor: '#7c3aed',
              }}
            />
          </div>
        </div>
      ))}
    </div>
  )
}

function SystemStatusCard({ status }: { status: NonNullable<ChatResponse['system_status']> }) {
  const cells: Array<{ label: string; value: React.ReactNode }> = [
    {
      label: 'Health',
      value: (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
          <span
            style={{
              width: 6,
              height: 6,
              borderRadius: '50%',
              backgroundColor: status.health === 'ok' ? '#10b981' : '#ef4444',
              display: 'inline-block',
            }}
          />
          {status.health}
        </span>
      ),
    },
    { label: 'Active Downloads', value: status.active_downloads },
    { label: 'Disk Free', value: `${status.disk_free_gb.toFixed(1)} GB free of ${status.disk_total_gb.toFixed(1)} GB` },
    { label: 'Queue', value: status.queued },
  ]
  return (
    <div
      style={{
        marginTop: 8,
        padding: 8,
        borderRadius: 6,
        backgroundColor: '#13131f',
        border: '1px solid #2d2b6b',
        display: 'grid',
        gridTemplateColumns: '1fr 1fr',
        gap: 6,
      }}
    >
      {cells.map((c) => (
        <div key={c.label} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <span style={{ color: '#6d6d8a', fontSize: 11 }}>{c.label}</span>
          <span style={{ color: '#e2e8f0', fontSize: 11 }}>{c.value}</span>
        </div>
      ))}
    </div>
  )
}

function DownloadStartCard({
  card,
  onViewDownloads,
}: {
  card: NonNullable<ChatResponse['download_card']>
  onViewDownloads?: () => void
}) {
  return (
    <div
      style={{
        marginTop: 8,
        padding: '8px 10px',
        borderRadius: 6,
        backgroundColor: '#1e1b4b',
        border: '1px solid #3730a3',
        fontSize: 11,
        color: '#a5b4fc',
      }}
    >
      <div style={{ fontWeight: 600, fontFamily: '"JetBrains Mono", monospace', color: '#e2e8f0' }}>
        {card.filename}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 2 }}>
        <span
          style={{
            padding: '1px 5px',
            borderRadius: 8,
            fontSize: 9,
            color: '#e2e8f0',
            backgroundColor: '#7c3aed',
          }}
        >
          Queued
        </span>
        <span style={{ color: '#6d6d8a', fontFamily: '"JetBrains Mono", monospace' }}>
          {_truncate(card.download_id, 12)}
        </span>
      </div>
      {onViewDownloads && (
        <button
          onClick={onViewDownloads}
          style={{
            marginTop: 4,
            fontSize: 10,
            color: '#8b5cf6',
            background: 'none',
            border: 'none',
            cursor: 'pointer',
            padding: 0,
            textDecoration: 'underline',
          }}
        >
          View Downloads
        </button>
      )}
    </div>
  )
}


export default function AIAgentDrawer({ onViewDownloads }: AIAgentDrawerProps) {
  const [open, setOpen] = useState<boolean>(loadDrawerState)
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [llmStatus, setLlmStatus] = useState<LLMStatus | null>(null)
  const sessionId = useRef(`agent-${Date.now()}-${Math.random().toString(36).slice(2)}`)
  const modelStartTriggered = useRef(false)
  const bottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  // Persist open/closed state to localStorage
  useEffect(() => { saveDrawerState(open) }, [open])

  // Lazy model download: kick it off the first time the drawer is opened.
  useEffect(() => {
    if (!open || modelStartTriggered.current) return
    modelStartTriggered.current = true
    getModelDownloadStatus()
      .then((s) => {
        if (s.state === 'not_started') startModelDownload().catch(() => {})
      })
      .catch(() => {})
  }, [open])

  // Poll LLM status
  useEffect(() => {
    let cancelled = false
    const poll = async () => {
      try {
        const s = await getLLMStatus()
        if (!cancelled) setLlmStatus(s)
      } catch { /* non-fatal */ }
    }
    poll()
    const timer = setInterval(poll, LLM_STATUS_POLL_MS)
    return () => { cancelled = true; clearInterval(timer) }
  }, [])

  // Auto-scroll to bottom
  useEffect(() => {
    if (open && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: 'smooth' })
    }
  }, [messages, loading, open])

  // Focus input when drawer opens
  useEffect(() => {
    if (open) inputRef.current?.focus()
  }, [open])

  async function sendMessage(text: string) {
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
      const response = await sendChatMessage(sessionId.current, trimmed, 'drawer')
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
        toolName: response.tool_name ?? undefined,
        toolResult: response.tool_result ?? undefined,
        searchResults: response.search_results ?? undefined,
        downloadsList: response.downloads_list ?? undefined,
        systemStatus: response.system_status ?? undefined,
      }
      setMessages((prev) => [...prev, aiMsg])
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: 'assistant',
          content: 'Could not reach Atlas AI. Make sure the service is running.',
          timestamp: new Date(),
        },
      ])
    } finally {
      setLoading(false)
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage(input)
    }
  }

  const isFirstOpen = messages.length === 0

  const drawerWidth = 280

  return (
    <>
      {/* Keyframe animations via style tag */}
      <style>{`
        @keyframes agentPulse {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.6; transform: scale(0.9); }
        }
        @keyframes agentDot {
          0%, 60%, 100% { opacity: 0.3; transform: translateY(0); }
          30% { opacity: 1; transform: translateY(-3px); }
        }
        @keyframes agentCursor {
          0%, 49% { opacity: 1; }
          50%, 100% { opacity: 0; }
        }
      `}</style>

      {/* Toggle button — always visible on the right edge */}
      <button
        onClick={() => setOpen((v) => !v)}
        aria-label={open ? 'Collapse AI Agent drawer' : 'Expand AI Agent drawer'}
        style={{
          position: 'fixed',
          top: '50%',
          right: open ? drawerWidth : 0,
          transform: 'translateY(-50%)',
          zIndex: 60,
          width: 20,
          height: 64,
          backgroundColor: '#1e1b4b',
          border: '1px solid #3730a3',
          borderRight: open ? 'none' : '1px solid #3730a3',
          borderRadius: open ? '6px 0 0 6px' : '6px 0 0 6px',
          cursor: 'pointer',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          transition: 'right 0.3s ease',
          color: '#8b5cf6',
        }}
        onMouseEnter={(e) => { e.currentTarget.style.backgroundColor = '#2e1e6e' }}
        onMouseLeave={(e) => { e.currentTarget.style.backgroundColor = '#1e1b4b' }}
      >
        <svg width="8" height="14" viewBox="0 0 8 14" fill="none" aria-hidden="true">
          <path
            d={open ? 'M2 2l4 5-4 5' : 'M6 2L2 7l4 5'}
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>

      {/* Drawer panel */}
      <div
        data-testid="ai-agent-drawer"
        style={{
          position: 'fixed',
          top: 0,
          right: open ? 0 : -drawerWidth,
          width: drawerWidth,
          height: '100vh',
          zIndex: 50,
          display: 'flex',
          flexDirection: 'column',
          backgroundColor: '#0c0c18',
          borderLeft: '1px solid #1e1b4b',
          transition: 'right 0.3s ease',
          boxShadow: open ? '-4px 0 24px rgba(124,58,237,0.15)' : 'none',
        }}
      >
        {/* Header */}
        <div
          style={{
            height: 64,
            flexShrink: 0,
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '0 14px',
            borderBottom: '1px solid #1e1b4b',
          }}
        >
          <RobotAvatar />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <span
                style={{
                  color: '#e2e8f0',
                  fontWeight: 700,
                  fontSize: 13,
                  fontFamily: 'Inter, system-ui, sans-serif',
                }}
              >
                Atlas AI Agent
              </span>
              <OnlineIndicator />
            </div>
            <span style={{ color: '#6d6d8a', fontSize: 10, fontFamily: 'Inter, system-ui, sans-serif' }}>
              {llmStatus?.ready ? 'Ready' : llmStatus?.status === 'downloading' ? `Downloading ${llmStatus.download_progress.toFixed(0)}%` : 'Connecting…'}
            </span>
          </div>
        </div>

        {/* Body: greeting + messages */}
        <div
          style={{
            flex: 1,
            overflowY: 'auto',
            padding: 12,
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
            scrollbarWidth: 'none',
          }}
        >
          {/* Greeting shown when no conversation yet */}
          {isFirstOpen && (
            <div
              style={{
                textAlign: 'center',
                padding: '20px 8px 12px',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: 6,
              }}
            >
              <RobotAvatar />
              <p
                style={{
                  color: '#c4b5fd',
                  fontWeight: 600,
                  fontSize: 13,
                  margin: '6px 0 0 0',
                  fontFamily: 'Inter, system-ui, sans-serif',
                }}
              >
                Hey! I'm your Atlas AI Agent.
              </p>
              <p style={{ color: '#6d6d8a', fontSize: 11, margin: '2px 0 10px 0' }}>
                Ask me anything or use a quick action below.
              </p>

              {/* Quick action buttons */}
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr 1fr',
                  gap: 7,
                  width: '100%',
                }}
              >
                {QUICK_ACTIONS.map(({ label, prompt }) => (
                  <button
                    key={label}
                    onClick={() => {
                      if (label === 'System info') {
                        sendMessage(prompt)
                      } else {
                        setInput(prompt)
                        inputRef.current?.focus()
                      }
                    }}
                    style={{
                      padding: '8px 6px',
                      borderRadius: 8,
                      fontSize: 11,
                      textAlign: 'center',
                      backgroundColor: '#13131f',
                      border: '1px solid #2d2b6b',
                      color: '#a5b4fc',
                      cursor: 'pointer',
                      transition: 'all 0.15s',
                      lineHeight: 1.3,
                      fontFamily: 'Inter, system-ui, sans-serif',
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.backgroundColor = '#1e1b4b'
                      e.currentTarget.style.borderColor = '#7c3aed'
                      e.currentTarget.style.color = '#c4b5fd'
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.backgroundColor = '#13131f'
                      e.currentTarget.style.borderColor = '#2d2b6b'
                      e.currentTarget.style.color = '#a5b4fc'
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Message list */}
          {messages.map((msg, idx) => {
            const isLastAssistant = msg.role === 'assistant' && idx === messages.length - 1
            if (msg.role === 'user') {
              return (
                <div key={msg.id} style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end' }}>
                  <div
                    style={{
                      maxWidth: '85%',
                      padding: '8px 12px',
                      borderRadius: '12px 12px 2px 12px',
                      background: 'linear-gradient(135deg, #7c3aed, #6d28d9)',
                      color: '#f1f5f9',
                      fontSize: 12,
                      wordBreak: 'break-word',
                    }}
                  >
                    {msg.content}
                  </div>
                  <span style={{ fontSize: 9, color: '#4a4a6a', marginTop: 2, fontFamily: '"JetBrains Mono", monospace' }}>
                    {formatTime(msg.timestamp)}
                  </span>
                </div>
              )
            }
            return (
              <div key={msg.id} style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start' }}>
                <div
                  style={{
                    maxWidth: '90%',
                    padding: '8px 12px',
                    borderRadius: '2px 12px 12px 12px',
                    backgroundColor: '#13131f',
                    border: '1px solid #1e1b4b',
                    color: '#c4b5fd',
                    fontSize: 12,
                    lineHeight: 1.6,
                  }}
                >
                  <TypewriterBubble content={msg.content} live={isLastAssistant} />
                  {msg.searchResults ? (
                    <SearchResultsCard results={msg.searchResults} onDownload={(url) => sendMessage(`download ${url}`)} />
                  ) : msg.downloadsList ? (
                    <DownloadsListCard downloads={msg.downloadsList} />
                  ) : msg.systemStatus ? (
                    <SystemStatusCard status={msg.systemStatus} />
                  ) : msg.downloadCard ? (
                    <DownloadStartCard card={msg.downloadCard} onViewDownloads={onViewDownloads} />
                  ) : null}
                </div>
                <span style={{ fontSize: 9, color: '#4a4a6a', marginTop: 2, fontFamily: '"JetBrains Mono", monospace' }}>
                  {formatTime(msg.timestamp)}
                </span>
              </div>
            )
          })}

          {loading && (
            <div style={{ display: 'flex', alignItems: 'flex-start' }}>
              <div
                style={{
                  backgroundColor: '#13131f',
                  border: '1px solid #1e1b4b',
                  borderRadius: '2px 12px 12px 12px',
                }}
              >
                <TypingDots />
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        {/* Input bar */}
        <div
          style={{
            flexShrink: 0,
            padding: '10px 12px',
            borderTop: '1px solid #1e1b4b',
            display: 'flex',
            gap: 8,
            alignItems: 'center',
            backgroundColor: '#0c0c18',
          }}
        >
          <input
            ref={inputRef}
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask anything..."
            disabled={loading}
            aria-label="Ask Atlas AI Agent"
            style={{
              flex: 1,
              backgroundColor: '#13131f',
              border: '1px solid #2d2b6b',
              borderRadius: 20,
              padding: '8px 14px',
              fontSize: 12,
              color: '#e2e8f0',
              outline: 'none',
              fontFamily: 'Inter, system-ui, sans-serif',
              transition: 'border-color 0.15s',
            }}
            onFocus={(e) => { e.currentTarget.style.borderColor = '#7c3aed' }}
            onBlur={(e) => { e.currentTarget.style.borderColor = '#2d2b6b' }}
          />
          <button
            onClick={() => sendMessage(input)}
            disabled={loading || !input.trim()}
            aria-label="Send to AI Agent"
            style={{
              width: 32,
              height: 32,
              borderRadius: '50%',
              border: 'none',
              cursor: loading || !input.trim() ? 'not-allowed' : 'pointer',
              backgroundColor: loading || !input.trim() ? '#1e1b4b' : '#7c3aed',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
              transition: 'background-color 0.15s',
            }}
            onMouseEnter={(e) => {
              if (!loading && input.trim()) e.currentTarget.style.backgroundColor = '#6d28d9'
            }}
            onMouseLeave={(e) => {
              if (!loading && input.trim()) e.currentTarget.style.backgroundColor = '#7c3aed'
            }}
          >
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M1 6h9M6 2l4 4-4 4"
                stroke={loading || !input.trim() ? '#4a4a6a' : '#ffffff'}
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
      </div>
    </>
  )
}
