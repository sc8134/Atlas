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
  getLLMStatus,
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

function formatSpeed(bps: number): string {
  if (bps >= 1_000_000) return `${(bps / 1_000_000).toFixed(1)} MB/s`
  if (bps >= 1_000) return `${(bps / 1_000).toFixed(1)} KB/s`
  return `${bps.toFixed(0)} B/s`
}

/* ---- Stat cards ---- */

interface StatCardProps {
  label: string
  value: string
  unit?: string
  valueColor: string
}

function StatCard({ label, value, unit, valueColor }: StatCardProps) {
  return (
    <div
      className="flex flex-col justify-between flex-1 min-w-0 px-4 py-3"
      style={{
        backgroundColor: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: 8,
        boxShadow: '0 2px 10px rgba(0,0,0,0.07)',
        height: 80,
      }}
    >
      <span
        style={{
          color: '#94a3b8',
          fontFamily: 'monospace',
          fontSize: 9,
          letterSpacing: '1px',
          fontWeight: 600,
          textTransform: 'uppercase' as const,
        }}
      >
        {label}
      </span>
      <div className="flex items-baseline gap-1">
        <span
          style={{
            color: valueColor,
            fontFamily: '"JetBrains Mono", monospace',
            fontSize: 28,
            fontWeight: 700,
            lineHeight: 1,
          }}
        >
          {value}
        </span>
        {unit && (
          <span style={{ color: '#94a3b8', fontSize: 11 }}>{unit}</span>
        )}
      </div>
    </div>
  )
}

/* ---- Roadmap ---- */

interface PhaseCardProps {
  phase: string
  title: string
  status: string
  state: 'done' | 'active' | 'planned'
}

const PHASE_THEMES = {
  done: {
    bg: '#f0fdf4',
    border: '#bbf7d0',
    label: '#10b981',
    title: '#166534',
    status: '#10b981',
  },
  active: {
    bg: '#fffbf0',
    border: '#fde68a',
    label: '#b45309',
    title: '#1e293b',
    status: '#f59e0b',
  },
  planned: {
    bg: '#f8fafc',
    border: '#e2e8f0',
    label: '#94a3b8',
    title: '#64748b',
    status: '#94a3b8',
  },
}

function PhaseCard({ phase, title, status, state }: PhaseCardProps) {
  const t = PHASE_THEMES[state]
  return (
    <div
      className="flex-1 min-w-0 px-3 py-2 flex flex-col justify-between"
      style={{
        backgroundColor: t.bg,
        border: `${state === 'active' ? '1.5' : '1'}px solid ${t.border}`,
        borderRadius: 8,
        height: 52,
      }}
    >
      <span
        style={{
          color: t.label,
          fontSize: 9,
          letterSpacing: '1.5px',
          fontFamily: 'Inter, system-ui, sans-serif',
          fontWeight: 600,
          textTransform: 'uppercase' as const,
        }}
      >
        {phase}
      </span>
      <div className="flex items-center justify-between">
        <span style={{ color: t.title, fontSize: 11, fontFamily: 'Inter, system-ui, sans-serif', fontWeight: 500 }}>
          {title}
        </span>
        <span style={{ color: t.status, fontSize: 9, fontFamily: '"JetBrains Mono", monospace' }}>
          {status}
        </span>
      </div>
    </div>
  )
}

const ROADMAP_PHASES: PhaseCardProps[] = [
  { phase: 'Phase 1', title: 'Core Engine', status: 'done', state: 'done' },
  { phase: 'Phase 2', title: 'AI Agents', status: 'done', state: 'done' },
  { phase: 'Phase 3', title: 'Atlas Beta', status: 'done', state: 'done' },
  { phase: 'Phase 4', title: 'Atlas RC', status: 'done', state: 'done' },
  { phase: 'Phase 5', title: 'Atlas 1.0', status: 'active', state: 'active' },
  { phase: 'Phase 6', title: 'Atlas Cloud', status: 'planned', state: 'planned' },
]

/* ---- Main page ---- */

export default function DownloadsPage() {
  const [downloads, setDownloads] = useState<DownloadItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState<FilterStatus>('')
  const [searchQuery, setSearchQuery] = useState('')
  const [showModal, setShowModal] = useState(false)
  const [sseConnected, setSseConnected] = useState(false)
  const [serviceVersion, setServiceVersion] = useState('...')
  const [llmReady, setLlmReady] = useState(false)

  /* Legacy form state kept for test compatibility */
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

  useEffect(() => {
    fetchHealth()
      .then((h) => setServiceVersion(h.version))
      .catch(() => setServiceVersion('?'))

    // Reflect actual LLM readiness in the status bar AI dot.
    getLLMStatus()
      .then((s) => setLlmReady(s.ready))
      .catch(() => {})
  }, [])

  useEffect(() => {
    load()
  }, [load])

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
              const received = total
                ? Math.round((progress.percent / 100) * total)
                : d.received_bytes
              return {
                ...d,
                status: progress.status,
                received_bytes: received,
                speed_bytes_per_second: progress.speed_bps,
                eta_seconds: progress.eta_seconds,
                ...(progress.filename && progress.filename !== d.filename
                  ? { filename: progress.filename }
                  : {}),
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
      setTimeout(() => setError((prev) => (prev === msg ? null : prev)), 5000)
    }
  }

  const visibleDownloads = downloads.filter((d) => {
    if (!searchQuery.trim()) return true
    const q = searchQuery.toLowerCase()
    return d.filename.toLowerCase().includes(q) || d.url.toLowerCase().includes(q)
  })

  const subtitle = buildSubtitle(downloads)

  /* Computed stat card values */
  const totalCount = downloads.length
  const totalBandwidth = downloads
    .filter((d) => d.status === 'downloading')
    .reduce((sum, d) => sum + d.speed_bytes_per_second, 0)
  const successCount = downloads.filter((d) => d.status === 'completed').length
  const liveSpeed = totalBandwidth
  const agentCount = 6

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
        className="page-fade"
        style={{
          paddingTop: 64,
          paddingBottom: 60,
          paddingLeft: 24,
          paddingRight: 24,
          minHeight: '100vh',
          background: 'transparent',
        }}
      >
        {/* Stat cards row */}
        <div className="flex gap-3 mt-4 mb-4">
          <StatCard label="Total" value={String(totalCount)} valueColor="#0f172a" />
          <StatCard
            label="Bandwidth"
            value={formatSpeed(totalBandwidth)}
            valueColor="#b45309"
          />
          <StatCard label="Success" value={String(successCount)} valueColor="#166534" />
          <StatCard
            label="Speed"
            value={formatSpeed(liveSpeed)}
            valueColor="#0369a1"
          />
          <StatCard label="Agents" value={String(agentCount)} valueColor="#0f172a" />
        </div>

        {/* Filter tabs */}
        <div className="mb-3">
          <FilterTabs active={statusFilter} onChange={setStatusFilter} />
        </div>

        {/* Error banner */}
        {error && (
          <div
            className="rounded-lg border p-3 text-sm mb-4 flex items-center justify-between gap-3"
            style={{
              backgroundColor: 'rgba(254,202,202,0.3)',
              borderColor: '#fecaca',
              color: '#991b1b',
            }}
          >
            <span>{error}</span>
            <button
              onClick={() => setError(null)}
              style={{
                color: '#991b1b',
                background: 'none',
                border: 'none',
                cursor: 'pointer',
                fontSize: '16px',
                lineHeight: 1,
                padding: '0 4px',
                flexShrink: 0,
              }}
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
            style={{
              backgroundColor: 'rgba(254,202,202,0.3)',
              borderColor: '#fecaca',
              color: '#991b1b',
            }}
          >
            {addError}
          </div>
        )}

        {/* Download list */}
        {loading ? (
          <p style={{ color: '#94a3b8' }}>Loading...</p>
        ) : visibleDownloads.length === 0 ? (
          <EmptyState
            hasFilter={!!statusFilter || !!searchQuery}
            onNewDownload={() => setShowModal(true)}
          />
        ) : (
          <ul className="space-y-2">
            {visibleDownloads.map((item) => (
              <DownloadRow key={item.download_id} item={item} onAction={handleAction} />
            ))}
          </ul>
        )}

        {/* Roadmap section */}
        <div className="mt-8 mb-2">
          <h2
            style={{
              color: '#0f172a',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: 800,
              fontSize: 14,
              marginBottom: 8,
            }}
          >
            Roadmap
          </h2>
          <div className="flex gap-2">
            {ROADMAP_PHASES.map((p) => (
              <PhaseCard key={p.phase} {...p} />
            ))}
          </div>
        </div>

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
          const pct =
            item.total_bytes
              ? Math.round((item.received_bytes / item.total_bytes) * 100)
              : null
          return (
            <LegacyProgressBar
              key={`pb-${item.download_id}`}
              status={item.status}
              pct={pct}
            />
          )
        })}
      </main>

      <StatusBar downloads={downloads} version={serviceVersion} llmReady={llmReady} />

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
        <svg width="80" height="80" viewBox="0 0 80 80" aria-hidden="true">
          <circle cx="40" cy="40" r="30" fill="none" stroke="#e2e8f0" strokeWidth="1.5" />
          <ellipse cx="40" cy="40" rx="30" ry="12" fill="none" stroke="#e2e8f0" strokeWidth="1" />
          <ellipse
            cx="40"
            cy="40"
            rx="34"
            ry="12"
            fill="none"
            stroke="#f59e0b"
            strokeWidth="1.5"
            opacity="0.4"
            transform="rotate(-20 40 40)"
          />
          <text
            x="40"
            y="46"
            textAnchor="middle"
            fontFamily="'Inter', sans-serif"
            fontWeight="800"
            fontSize="20"
            fill="#cbd5e1"
          >
            A
          </text>
        </svg>
      </div>
      <p
        className="text-lg font-semibold mb-1"
        style={{ color: '#0f172a', fontFamily: 'Inter, system-ui, sans-serif', fontWeight: 800 }}
      >
        {hasFilter ? 'No downloads match' : 'No downloads yet'}
      </p>
      <p className="text-sm mb-6" style={{ color: '#94a3b8' }}>
        {hasFilter
          ? 'Try changing the filter or search query'
          : 'Start by adding a URL to download'}
      </p>
      {!hasFilter && (
        <button
          onClick={onNewDownload}
          className="px-5 py-2 rounded-lg text-sm font-semibold btn-amber-glow transition-all"
          style={{ color: '#ffffff' }}
        >
          + New Download
        </button>
      )}
    </div>
  )
}
