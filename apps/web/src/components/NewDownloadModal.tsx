import { FormEvent, useState } from 'react'
import { CreateDownloadPayload, DownloadPriority } from '../api/client'

interface NewDownloadModalProps {
  onSubmit: (payload: CreateDownloadPayload) => Promise<void>
  onClose: () => void
  initialUrl?: string
}

type Priority = DownloadPriority
type FormatOption = '' | 'best' | 'audio-only' | '720p' | '1080p' | '4k'

const PRIORITIES: { value: Priority; label: string }[] = [
  { value: 'low', label: 'Low' },
  { value: 'normal', label: 'Normal' },
  { value: 'high', label: 'High' },
  { value: 'critical', label: 'Critical' },
]

const FORMATS: { value: FormatOption; label: string }[] = [
  { value: 'best', label: 'Best' },
  { value: 'audio-only', label: 'Audio Only' },
  { value: '720p', label: '720p' },
  { value: '1080p', label: '1080p' },
  { value: '4k', label: '4K' },
]

const MEDIA_HOSTS = ['youtube.com', 'youtu.be', 'vimeo.com', 'twitch.tv', 'dailymotion.com', 'tiktok.com']
const MEDIA_EXTENSIONS = new Set([
  '.mp4', '.mkv', '.webm', '.mov', '.avi', '.flv', '.wmv', '.m4v',
  '.mp3', '.flac', '.aac', '.wav', '.ogg', '.m4a', '.opus',
])

function isMediaUrl(url: string): boolean {
  try {
    const parsed = new URL(url)
    const host = parsed.hostname.replace(/^www\./, '')
    if (MEDIA_HOSTS.some((h) => host === h || host.endsWith(`.${h}`))) return true
    const path = parsed.pathname.toLowerCase()
    return Array.from(MEDIA_EXTENSIONS).some((ext) => path.endsWith(ext))
  } catch {
    return false
  }
}

function priorityStyle(p: Priority, selected: boolean): React.CSSProperties {
  if (!selected) {
    return {
      backgroundColor: '#f8fafc',
      color: '#94a3b8',
      border: '1px solid #e2e8f0',
    }
  }
  const map: Record<Priority, React.CSSProperties> = {
    low: {
      backgroundColor: '#f1f5f9',
      color: '#64748b',
      border: '1px solid #94a3b8',
    },
    normal: {
      backgroundColor: '#fffbf0',
      color: '#b45309',
      border: '1px solid #fde68a',
    },
    high: {
      backgroundColor: '#fef3c7',
      color: '#b45309',
      border: '1px solid #f59e0b',
      fontWeight: 700,
    },
    critical: {
      backgroundColor: '#fff5f5',
      color: '#991b1b',
      border: '1px solid #fecaca',
      fontWeight: 700,
    },
  }
  return map[p]
}

const inputStyle: React.CSSProperties = {
  backgroundColor: '#f8fafc',
  border: '1px solid #e2e8f0',
  color: '#0f172a',
  borderRadius: 8,
  padding: '10px 14px',
  width: '100%',
  fontSize: 14,
  outline: 'none',
  transition: 'border-color 0.15s',
  fontFamily: 'inherit',
}

export default function NewDownloadModal({ onSubmit, onClose, initialUrl = '' }: NewDownloadModalProps) {
  const [url, setUrl] = useState(initialUrl)
  const [priority, setPriority] = useState<Priority>('normal')
  const [format, setFormat] = useState<FormatOption>('best')
  const [filename, setFilename] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const showFormats = url.length > 0 && isMediaUrl(url)

    async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!url.trim()) return
    setSubmitting(true)
    setError(null)
    try {
      await onSubmit({
        url: url.trim(),
        priority,
        format_option: showFormats && format ? format : null,
      })
      onClose()
    } catch (err) {
      if (err instanceof Error) {
        const msg = err.message
        // 507 Insufficient Storage — disk space error from the service
        if (msg.includes('507') || msg.toLowerCase().includes('disk space') || msg.toLowerCase().includes('not enough free')) {
          setError(`Disk full: ${msg}`)
        } else {
          setError(msg)
        }
      } else {
        setError('Failed to add download')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center animate-fade-in"
      style={{ backgroundColor: 'rgba(15,23,42,0.6)', backdropFilter: 'blur(8px)' }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      {/* Modal panel */}
      <div
        className="w-full animate-fade-slide-up"
        style={{
          maxWidth: 460,
          margin: '0 16px',
          backgroundColor: '#ffffff',
          border: '1px solid #e2e8f0',
          borderRadius: 16,
          boxShadow: '0 20px 60px rgba(0,0,0,0.15)',
          padding: 28,
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between" style={{ marginBottom: 20 }}>
          <div className="flex items-center gap-2">
            <DownloadArrowIcon />
            <h2
              style={{
                fontSize: 18,
                fontWeight: 800,
                color: '#0f172a',
                fontFamily: '"Inter", sans-serif',
                margin: 0,
              }}
            >
              New Download
            </h2>
          </div>
          <button
            onClick={onClose}
            style={{ color: '#94a3b8', fontSize: 14, background: 'none', border: 'none', cursor: 'pointer' }}
            onMouseEnter={(e) => { e.currentTarget.style.color = '#64748b' }}
            onMouseLeave={(e) => { e.currentTarget.style.color = '#94a3b8' }}
          >
            Cancel
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          {/* URL input */}
          <div style={{ marginBottom: 16 }}>
            <label
              style={{
                display: 'block',
                fontSize: 11,
                fontWeight: 500,
                color: '#64748b',
                letterSpacing: '0.5px',
                textTransform: 'uppercase',
                marginBottom: 6,
              }}
            >
              URL
            </label>
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://..."
              required
              autoFocus
              style={inputStyle}
              onFocus={(e) => { e.currentTarget.style.borderColor = '#f59e0b' }}
              onBlur={(e) => { e.currentTarget.style.borderColor = '#e2e8f0' }}
            />
          </div>

          {/* Priority pills */}
          <div style={{ marginBottom: 16 }}>
            <label
              style={{
                display: 'block',
                fontSize: 11,
                fontWeight: 500,
                color: '#64748b',
                letterSpacing: '0.5px',
                textTransform: 'uppercase',
                marginBottom: 6,
              }}
            >
              Priority
            </label>
            <div style={{ display: 'flex', gap: 8 }}>
              {PRIORITIES.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => setPriority(p.value)}
                  style={{
                    flex: 1,
                    padding: '6px 12px',
                    borderRadius: 6,
                    fontSize: 12,
                    cursor: 'pointer',
                    transition: 'all 0.15s',
                    ...priorityStyle(p.value, priority === p.value),
                  }}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          {/* Format pills - only shown for media URLs */}
          {showFormats && (
            <div style={{ marginBottom: 16 }}>
              <label
                style={{
                  display: 'block',
                  fontSize: 11,
                  fontWeight: 500,
                  color: '#64748b',
                  letterSpacing: '0.5px',
                  textTransform: 'uppercase',
                  marginBottom: 6,
                }}
              >
                Format
              </label>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {FORMATS.map((f) => (
                  <button
                    key={f.value}
                    type="button"
                    onClick={() => setFormat(f.value)}
                    style={
                      format === f.value
                        ? {
                            padding: '6px 12px',
                            borderRadius: 6,
                            fontSize: 12,
                            cursor: 'pointer',
                            backgroundColor: '#fffbf0',
                            color: '#b45309',
                            border: '1px solid #f59e0b',
                            fontWeight: 600,
                          }
                        : {
                            padding: '6px 12px',
                            borderRadius: 6,
                            fontSize: 12,
                            cursor: 'pointer',
                            backgroundColor: '#f8fafc',
                            color: '#94a3b8',
                            border: '1px solid #e2e8f0',
                          }
                    }
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Optional filename */}
          <div style={{ marginBottom: 16 }}>
            <label
              style={{
                display: 'block',
                fontSize: 11,
                fontWeight: 500,
                color: '#64748b',
                letterSpacing: '0.5px',
                textTransform: 'uppercase',
                marginBottom: 6,
              }}
            >
              Filename override{' '}
              <span style={{ color: '#94a3b8', textTransform: 'none', letterSpacing: 0 }}>(optional)</span>
            </label>
            <input
              type="text"
              value={filename}
              onChange={(e) => setFilename(e.target.value)}
              placeholder="Leave blank to auto-detect"
              style={inputStyle}
              onFocus={(e) => { e.currentTarget.style.borderColor = '#f59e0b' }}
              onBlur={(e) => { e.currentTarget.style.borderColor = '#e2e8f0' }}
            />
          </div>

          {error && (
            <p style={{ color: '#ef4444', fontSize: 12, marginBottom: 12 }}>{error}</p>
          )}

          {/* Divider */}
          <div style={{ borderTop: '1px solid #f1f5f9', marginBottom: 16 }} />

          {/* Actions */}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: 12 }}>
            <button
              type="button"
              onClick={onClose}
              style={{
                color: '#94a3b8',
                fontSize: 14,
                background: 'none',
                border: 'none',
                cursor: 'pointer',
              }}
              onMouseEnter={(e) => { e.currentTarget.style.color = '#64748b' }}
              onMouseLeave={(e) => { e.currentTarget.style.color = '#94a3b8' }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !url.trim()}
              className="btn-amber-glow"
              style={{
                padding: '10px 24px',
                borderRadius: 8,
                fontSize: 14,
                fontWeight: 700,
                color: '#ffffff',
                background: 'linear-gradient(135deg, #f59e0b, #d97706)',
                border: 'none',
                cursor: submitting || !url.trim() ? 'not-allowed' : 'pointer',
                opacity: submitting || !url.trim() ? 0.5 : 1,
                boxShadow: '0 4px 14px rgba(245,158,11,0.35)',
                transition: 'all 0.15s',
              }}
            >
              {submitting ? 'Adding...' : 'Download'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function DownloadArrowIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <circle cx="10" cy="10" r="9" stroke="#f59e0b" strokeWidth="1.5" />
      <path d="M10 6v6m0 0l-2.5-2.5M10 12l2.5-2.5" stroke="#f59e0b" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
