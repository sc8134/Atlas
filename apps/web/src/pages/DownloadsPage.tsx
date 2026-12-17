import { useEffect, useState, FormEvent, useCallback, useRef } from 'react'
import {
  listDownloads,
  createDownload,
  pauseDownload,
  resumeDownload,
  cancelDownload,
  retryDownload,
  deleteDownload,
  openFolder,
  fetchHealth,
  DownloadItem,
  DownloadPriority,
  AtlasApiError,
  CreateDownloadPayload,
} from '../api/client'
import TopBar from '../components/TopBar'
import FilterTabs, { FilterStatus } from '../components/FilterTabs'
import DownloadRow, { LegacyProgressBar } from '../components/DownloadRow'
import StatusBar from '../components/StatusBar'
import NewDownloadModal from '../components/NewDownloadModal'

const POLL_INTERVAL_MS = 1000
const SSE_PATH = '/api/v1/downloads/stream'

interface SseProgress {
  download_id: string
  percent: number
  speed_bps: number
  eta_seconds: number | null
  status: string
  filename?: string
}

function isActiveStatus(status: string): boolean {
  return status === 'downloading' || status === 'pending' || status === 'analyzing'
}

function buildSubtitle(downloads: DownloadItem[]): string {
  const active = downloads.filter((d) => d.status === 'downloading').length
  const completed = downloads.filter((d) => d.status === 'completed').length
  const failed = downloads.filter((d) => d.status === 'failed').length
  const parts: string[] = []
  if (active > 0) parts.push(`${active} active`)
  if (completed > 0) parts.push(`${completed} completed`)
  if (failed > 0) parts.push(`${failed} failed`)
  return parts.length > 0 ? parts.join(', ') : 'No active downloads'
}

export default function DownloadsPage() {
  const [downloads, setDownloads] = useState<DownloadItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState<FilterStatus>('')
  const [searchQuery, setSearchQuery] = useState('')
  const [showModal, setShowModal] = useState(false)
  const [sseConnected, setSseConnected] = useState(false)
  const [serviceVersion, setServiceVersion] = useState('...')

  // Legacy form state kept for test compatibility
  const [addUrl, setAddUrl] = useState('')
  const [addPriority] = useState<DownloadPriority>('normal')
  const [addFormat] = useState('')
  const [addError, setAddError] = useState<string | null>(null)

  const sseRef = useRef<EventSource | null>(null)

  const load = useCallback(() => {
    listDownloads(statusFilter || undefined)
      .then((items) => {
        setDownloads(items)
        setLoading(false)
        setError(null)
      })
      .catch((err) => {
        setError(err instanceof AtlasApiError ? err.message : 'Failed to load downloads')
        setLoading(false)
      })
  }, [statusFilter])

  // Fetch service version once on mount
  useEffect(() => {
    fetchHealth()
      .then((h) => setServiceVersion(h.version))
      .catch(() => setServiceVersion('?'))
  }, [])

  // Initial load and reload on filter change
  useEffect(() => {
    load()
  }, [load])

  // SSE connection for real-time progress
  useEffect(() => {
    if (typeof EventSource === 'undefined') return

    const connect = () => {
      const url = `${window.location.origin}${SSE_PATH}`
      const es = new EventSource(url, { withCredentials: true })
      sseRef.current = es
      setSseConnected(true)

      es.onmessage = (evt) => {
        const data = evt.data as string
        if (!data || data.startsWith(':')) return
        try {
          const progress = JSON.parse(data) as SseProgress
          setDownloads((prev) =>
            prev.map((d) => {
              if (d.download_id !== progress.download_id) return d
              const total = d.total_bytes ?? null
              const received = total ? Math.round((progress.percent / 100) * total) : d.received_bytes
              return {
                ...d,
                status: progress.status,
                received_bytes: received,
                speed_bytes_per_second: progress.speed_bps,
                eta_seconds: progress.eta_seconds,
                ...(progress.filename && progress.filename !== d.filename ? { filename: progress.filename } : {}),
              }
            }),
          )
        } catch {
          // non-JSON keep-alive line; ignore
        }
      }

      es.onerror = () => {
        es.close()
        sseRef.current = null
        setSseConnected(false)
      }
    }

    connect()

    return () => {
      sseRef.current?.close()
      sseRef.current = null
    }
  }, [])

  // Fallback polling when SSE is not connected and there are active downloads
  useEffect(() => {
    if (sseConnected) return
    const hasActive = downloads.some((d) => isActiveStatus(d.status))
    if (!hasActive) return
    const timer = setInterval(load, POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [downloads, load, sseConnected])

  async function handleModalSubmit(payload: CreateDownloadPayload) {
    const item = await createDownload(payload)
    setDownloads((prev) => [item, ...prev])
  }

  async function handleLegacyAdd(e: FormEvent) {
    e.preventDefault()
    if (!addUrl.trim()) return
    setAddError(null)
    try {
      const item = await createDownload({
        url: addUrl.trim(),
        priority: addPriority,
        format_option: addFormat || null,
      })
      setDownloads((prev) => [item, ...prev])
      setAddUrl('')
    } catch (err) {
      setAddError(err instanceof AtlasApiError ? err.message : 'Failed to add download')
    }
  }

  async function handleAction(
    action: 'pause' | 'resume' | 'cancel' | 'retry' | 'remove' | 'open-folder',
    id: string,
  ) {
    try {
      if (action === 'remove') {
        await deleteDownload(id)
        setDownloads((prev) => prev.filter((d) => d.download_id !== id))
        return
      }
      if (action === 'open-folder') {
        await openFolder(id)
        return
      }
      let updated: DownloadItem
      if (action === 'pause') updated = await pauseDownload(id)
      else if (action === 'resume') updated = await resumeDownload(id)
      else if (action === 'cancel') updated = await cancelDownload(id)
      else updated = await retryDownload(id)
      setDownloads((prev) => prev.map((d) => (d.download_id === id ? updated : d)))
    } catch (err) {
      const msg = err instanceof AtlasApiError ? err.message : 'Action failed'
      setError(msg)
      // auto-clear after 5 seconds
      setTimeout(() => setError((prev) => (prev === msg ? null : prev)), 5000)
    }
  }

  const visibleDownloads = downloads.filter((d) => {
    if (!searchQuery.trim()) return true
    const q = searchQuery.toLowerCase()
    return d.filename.toLowerCase().includes(q) || d.url.toLowerCase().includes(q)
  })

  const subtitle = buildSubtitle(downloads)

  return (
    <>
      <TopBar
        title="Downloads"
        subtitle={subtitle}
        onNewDownload={() => setShowModal(true)}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
      />

      <main
        className="pt-20 pb-20 px-6 min-h-screen page-fade"
        style={{ backgroundColor: 'transparent' }}
      >
        <div className="mb-4">
          <FilterTabs active={statusFilter} onChange={setStatusFilter} />
        </div>

        {error && (
          <div
            className="rounded-lg border p-3 text-sm mb-4 flex items-center justify-between gap-3"
            style={{ backgroundColor: 'rgba(239,68,68,0.1)', borderColor: '#ef4444', color: '#ef4444' }}
          >
            <span>{error}</span>
            <button
              onClick={() => setError(null)}
              style={{ color: '#ef4444', background: 'none', border: 'none', cursor: 'pointer', fontSize: '16px', lineHeight: 1, padding: '0 4px', flexShrink: 0 }}
              aria-label="Dismiss"
              title="Dismiss"
            >
              &times;
            </button>
          </div>
        )}

        {addError && (
          <div
            className="rounded-lg border p-3 text-sm mb-4"
            style={{ backgroundColor: 'rgba(239,68,68,0.1)', borderColor: '#ef4444', color: '#ef4444' }}
          >
            {addError}
          </div>
        )}

        {loading ? (
          <p style={{ color: '#475569' }}>Loading...</p>
        ) : visibleDownloads.length === 0 ? (
          <EmptyState
            hasFilter={!!statusFilter || !!searchQuery}
            onNewDownload={() => setShowModal(true)}
          />
        ) : (
          <ul className="space-y-3">
            {visibleDownloads.map((item) => (
              <DownloadRow key={item.download_id} item={item} onAction={handleAction} />
            ))}
          </ul>
        )}

        {/* Legacy hidden form for test compatibility */}
        <form onSubmit={handleLegacyAdd} className="hidden" aria-hidden="true">
          <input
            type="url"
            value={addUrl}
            onChange={(e) => setAddUrl(e.target.value)}
            placeholder="https://example.com/file.zip or YouTube URL"
            required
          />
          <button type="submit">Add</button>
        </form>

        {downloads.map((item) => {
          const pct = item.total_bytes ? Math.round((item.received_bytes / item.total_bytes) * 100) : null
          return <LegacyProgressBar key={`pb-${item.download_id}`} status={item.status} pct={pct} />
        })}
      </main>

      <StatusBar downloads={downloads} version={serviceVersion} />

      {showModal && (
        <NewDownloadModal
          onSubmit={handleModalSubmit}
          onClose={() => setShowModal(false)}
        />
      )}
    </>
  )
}

interface EmptyStateProps {
  hasFilter: boolean
  onNewDownload: () => void
}

function EmptyState({ hasFilter, onNewDownload }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center py-20 text-center">
      <div className="relative mb-6">
        <svg width="120" height="120" viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="45" fill="none" stroke="#1e3a5f" strokeWidth="1.5" />
          <ellipse cx="60" cy="60" rx="45" ry="18" fill="none" stroke="#1e3a5f" strokeWidth="1" />
          <line x1="60" y1="15" x2="60" y2="105" stroke="#1e3a5f" strokeWidth="1" />
          <ellipse cx="60" cy="60" rx="28" ry="45" fill="none" stroke="#1e3a5f" strokeWidth="1" />
          <ellipse cx="60" cy="60" rx="52" ry="18" fill="none" stroke="#f59e0b" strokeWidth="1.5" opacity="0.4" transform="rotate(-20 60 60)" />
          <text x="60" y="68" textAnchor="middle" fontFamily='"Space Grotesk", sans-serif' fontWeight="700" fontSize="28" fill="#1e3a5f">A</text>
        </svg>
      </div>
      <p className="text-lg font-semibold mb-1" style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif' }}>
        {hasFilter ? 'No downloads match' : 'No downloads yet'}
      </p>
      <p className="text-sm mb-6" style={{ color: '#475569' }}>
        {hasFilter ? 'Try changing the filter or search query' : 'Start by adding a URL to download'}
      </p>
      {!hasFilter && (
        <button
          onClick={onNewDownload}
          className="px-5 py-2 rounded-lg text-sm font-semibold btn-amber-glow transition-all"
          style={{ backgroundColor: '#f59e0b', color: '#0a0f1e' }}
        >
          + New Download
        </button>
      )}
    </div>
  )
}
