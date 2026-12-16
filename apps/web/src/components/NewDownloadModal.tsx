import { FormEvent, useState } from 'react'
import { CreateDownloadPayload, DownloadPriority } from '../api/client'

interface NewDownloadModalProps {
  onSubmit: (payload: CreateDownloadPayload) => Promise<void>
  onClose: () => void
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

function isMediaUrl(url: string): boolean {
  try {
    const host = new URL(url).hostname.replace(/^www\./, '')
    return MEDIA_HOSTS.some((h) => host === h || host.endsWith(`.${h}`))
  } catch {
    return false
  }
}

function priorityColor(p: Priority, selected: boolean): React.CSSProperties {
  if (!selected) {
    return { backgroundColor: '#0d1f3c', color: '#475569', border: '1px solid #1e3a5f' }
  }
  const map: Record<Priority, React.CSSProperties> = {
    low: { backgroundColor: 'rgba(51,65,85,0.5)', color: '#94a3b8', border: '1px solid #475569' },
    normal: { backgroundColor: 'rgba(6,182,212,0.15)', color: '#06b6d4', border: '1px solid #06b6d4' },
    high: { backgroundColor: 'rgba(245,158,11,0.15)', color: '#f59e0b', border: '1px solid #f59e0b' },
    critical: { backgroundColor: 'rgba(239,68,68,0.15)', color: '#ef4444', border: '1px solid #ef4444' },
  }
  return map[p]
}

export default function NewDownloadModal({ onSubmit, onClose }: NewDownloadModalProps) {
  const [url, setUrl] = useState('')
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
      setError(err instanceof Error ? err.message : 'Failed to add download')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    /* Backdrop */
    <div
      className="fixed inset-0 z-50 flex items-center justify-center animate-fade-in"
      style={{ backgroundColor: 'rgba(7,13,26,0.8)', backdropFilter: 'blur(4px)' }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      {/* Modal panel */}
      <div
        className="w-full max-w-md mx-4 rounded-xl border p-6 animate-fade-slide-up"
        style={{ backgroundColor: '#0f172a', borderColor: '#1e3a5f' }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-5">
          <h2
            className="text-lg font-bold"
            style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif' }}
          >
            New Download
          </h2>
          <button
            onClick={onClose}
            className="text-sm transition-colors"
            style={{ color: '#475569' }}
            onMouseEnter={(e) => { e.currentTarget.style.color = '#f1f5f9' }}
            onMouseLeave={(e) => { e.currentTarget.style.color = '#475569' }}
          >
            Cancel
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* URL input */}
          <div>
            <label className="block text-xs font-medium mb-1.5" style={{ color: '#94a3b8' }}>
              URL
            </label>
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://..."
              required
              autoFocus
              className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors"
              style={{
                backgroundColor: '#0d1f3c',
                border: '1px solid #1e3a5f',
                color: '#f1f5f9',
              }}
              onFocus={(e) => { e.currentTarget.style.borderColor = '#06b6d4' }}
              onBlur={(e) => { e.currentTarget.style.borderColor = '#1e3a5f' }}
            />
          </div>

          {/* Priority pills */}
          <div>
            <label className="block text-xs font-medium mb-1.5" style={{ color: '#94a3b8' }}>
              Priority
            </label>
            <div className="flex gap-2">
              {PRIORITIES.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => setPriority(p.value)}
                  className="flex-1 py-1 rounded text-xs font-medium transition-all"
                  style={priorityColor(p.value, priority === p.value)}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          {/* Format pills - only shown for media URLs */}
          {showFormats && (
            <div>
              <label className="block text-xs font-medium mb-1.5" style={{ color: '#94a3b8' }}>
                Format
              </label>
              <div className="flex gap-2 flex-wrap">
                {FORMATS.map((f) => (
                  <button
                    key={f.value}
                    type="button"
                    onClick={() => setFormat(f.value)}
                    className="px-2.5 py-1 rounded text-xs font-medium transition-all"
                    style={
                      format === f.value
                        ? { backgroundColor: 'rgba(6,182,212,0.15)', color: '#06b6d4', border: '1px solid #06b6d4' }
                        : { backgroundColor: '#0d1f3c', color: '#475569', border: '1px solid #1e3a5f' }
                    }
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Optional filename */}
          <div>
            <label className="block text-xs font-medium mb-1.5" style={{ color: '#94a3b8' }}>
              Filename override <span style={{ color: '#334155' }}>(optional)</span>
            </label>
            <input
              type="text"
              value={filename}
              onChange={(e) => setFilename(e.target.value)}
              placeholder="Leave blank to auto-detect"
              className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors"
              style={{
                backgroundColor: '#0d1f3c',
                border: '1px solid #1e3a5f',
                color: '#f1f5f9',
              }}
              onFocus={(e) => { e.currentTarget.style.borderColor = '#06b6d4' }}
              onBlur={(e) => { e.currentTarget.style.borderColor = '#1e3a5f' }}
            />
          </div>

          {error && (
            <p className="text-xs" style={{ color: '#ef4444' }}>{error}</p>
          )}

          <div className="flex items-center justify-end gap-3 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="text-sm transition-colors"
              style={{ color: '#475569' }}
              onMouseEnter={(e) => { e.currentTarget.style.color = '#94a3b8' }}
              onMouseLeave={(e) => { e.currentTarget.style.color = '#475569' }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !url.trim()}
              className="px-5 py-2 rounded-lg text-sm font-semibold btn-amber-glow transition-all disabled:opacity-50"
              style={{ backgroundColor: '#f59e0b', color: '#0a0f1e' }}
            >
              {submitting ? 'Adding...' : 'Download'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
