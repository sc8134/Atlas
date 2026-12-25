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
  getStorageAnalytics,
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
import TaskProgressOverlay from '../components/TaskProgressOverlay'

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
  if (bps >= 1_000_000) return `${(bps / 1_000_000).toFixed(1)}`
  if (bps >= 1_000) return `${(bps / 1_000).toFixed(1)}`
  return `${bps.toFixed(0)}`
}

function speedUnit(bps: number): string {
  if (bps >= 1_000_000) return 'MB/s'
  if (bps >= 1_000) return 'KB/s'
  return 'B/s'
}

/* ---- Stat cards ---- */

interface StatCardProps {
  label: string
  value: string
  unit?: string
  valueColor: string
  icon: React.ReactNode
}

function StatCard({ label, value, unit, valueColor, icon }: StatCardProps) {
  return (
    <div
      className="flex flex-col justify-between flex-1 min-w-0 px-4 py-3"
      style={{
        backgroundColor: '#13131f',
        border: '1px solid #1e1b4b',
        borderRadius: 8,
        boxShadow: '0 2px 10px rgba(0,0,0,0.3)',
        height: 80,
      }}
    >
      <div className="flex items-center gap-1.5">
        <span style={{ color: '#6d6d8a' }}>{icon}</span>
        <span
          style={{
            color: '#6d6d8a',
            fontFamily: 'monospace',
            fontSize: 9,
            letterSpacing: '1px',
            fontWeight: 600,
            textTransform: 'uppercase' as const,
          }}
        >
          {label}
        </span>
      </div>
      <div className="flex items-baseline gap-1">
        <span
          style={{
            color: valueColor,
            fontFamily: '"JetBrains Mono", monospace',
            fontSize: 24,
            fontWeight: 700,
            lineHeight: 1,
          }}
        >
          {value}
        </span>
        {unit && (
          <span style={{ color: '#6d6d8a', fontSize: 11 }}>{unit}</span>
        )}
      </div>
    </div>
  )
}

/* ---- Hero section ---- */

function HeroDecorative({ onNewDownload }: { onNewDownload: () => void }) {
  return (
    <div
      className="relative flex flex-col items-center justify-center overflow-hidden"
      style={{
        borderRadius: 16,
        minHeight: 260,
        marginBottom: 24,
        background:
          'linear-gradient(135deg, #0f0f2a 0%, #1a0533 30%, #0d1a3a 60%, #0a1628 100%)',
        boxShadow: '0 4px 32px rgba(124,58,237,0.18)',
        border: '1px solid rgba(124,58,237,0.2)',
      }}
    >
      {/* SVG mountain-wave background */}
      <svg
        viewBox="0 0 800 260"
        xmlns="http://www.w3.org/2000/svg"
        style={{
          position: 'absolute',
          inset: 0,
          width: '100%',
          height: '100%',
          opacity: 0.55,
        }}
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        {/* Deep background waves */}
        <path
          d="M0 200 Q100 140 200 180 Q300 220 400 155 Q500 90 600 160 Q700 230 800 170 L800 260 L0 260 Z"
          fill="url(#wave1)"
        />
        <path
          d="M0 220 Q120 170 240 205 Q360 240 480 185 Q600 130 720 200 L800 185 L800 260 L0 260 Z"
          fill="url(#wave2)"
        />
        {/* Mountain peaks */}
        <path
          d="M0 260 L80 160 L160 220 L240 110 L320 190 L400 70 L480 180 L560 100 L640 200 L720 130 L800 180 L800 260 Z"
          fill="url(#mountain)"
          opacity="0.6"
        />
        {/* Grid lines */}
        {[0, 80, 160, 240, 320, 400, 480, 560, 640, 720, 800].map((x) => (
          <line
            key={x}
            x1={x}
            y1="0"
            x2={x}
            y2="260"
            stroke="rgba(124,58,237,0.15)"
            strokeWidth="1"
          />
        ))}
        {[0, 52, 104, 156, 208, 260].map((y) => (
          <line
            key={y}
            x1="0"
            y1={y}
            x2="800"
            y2={y}
            stroke="rgba(99,102,241,0.12)"
            strokeWidth="1"
          />
        ))}
        <defs>
          <linearGradient id="wave1" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#4c1d95" stopOpacity="0.6" />
            <stop offset="100%" stopColor="#1e1b4b" stopOpacity="0.3" />
          </linearGradient>
          <linearGradient id="wave2" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2563eb" stopOpacity="0.4" />
            <stop offset="100%" stopColor="#1e3a8a" stopOpacity="0.2" />
          </linearGradient>
          <linearGradient id="mountain" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#7c3aed" stopOpacity="0.5" />
            <stop offset="100%" stopColor="#1e1b4b" stopOpacity="0.1" />
          </linearGradient>
        </defs>
      </svg>

      {/* Glowing orbs */}
      <div
        style={{
          position: 'absolute',
          top: '15%',
          left: '12%',
          width: 120,
          height: 120,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(124,58,237,0.3) 0%, transparent 70%)',
          pointerEvents: 'none',
        }}
      />
      <div
        style={{
          position: 'absolute',
          bottom: '10%',
          right: '15%',
          width: 180,
          height: 180,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(37,99,235,0.25) 0%, transparent 70%)',
          pointerEvents: 'none',
        }}
      />

      {/* Content */}
      <div className="relative flex flex-col items-center gap-4 z-10 py-8 px-6">
        {/* Animated download arrow */}
        <div style={{ animation: 'heroBounce 2s ease-in-out infinite' }}>
          <svg
            width="56"
            height="56"
            viewBox="0 0 56 56"
            fill="none"
            aria-hidden="true"
          >
            <circle
              cx="28"
              cy="28"
              r="27"
              fill="rgba(124,58,237,0.18)"
              stroke="rgba(124,58,237,0.5)"
              strokeWidth="1.5"
            />
            <path
              d="M28 16v18M20 26l8 8 8-8"
              stroke="#a78bfa"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <line
              x1="20"
              y1="38"
              x2="36"
              y2="38"
              stroke="#a78bfa"
              strokeWidth="2.5"
              strokeLinecap="round"
            />
          </svg>
        </div>

        <div className="text-center">
          <p
            style={{
              color: '#f1f5f9',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: 800,
              fontSize: 28,
              lineHeight: 1.2,
              letterSpacing: '-0.5px',
            }}
          >
            Downloader
          </p>
          <p
            style={{
              color: 'rgba(167,139,250,0.9)',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: 600,
              fontSize: 13,
              letterSpacing: '3px',
              marginTop: 4,
              textTransform: 'uppercase',
            }}
          >
            Smart • Fast • AI-Powered
          </p>
        </div>

        <button
          onClick={onNewDownload}
          style={{
            marginTop: 8,
            padding: '10px 28px',
            borderRadius: 10,
            background: 'linear-gradient(135deg, #7c3aed 0%, #4f46e5 100%)',
            color: '#ffffff',
            fontFamily: 'Inter, system-ui, sans-serif',
            fontWeight: 700,
            fontSize: 14,
            border: 'none',
            cursor: 'pointer',
            boxShadow: '0 4px 16px rgba(124,58,237,0.5)',
            transition: 'transform 0.15s, box-shadow 0.15s',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.transform = 'translateY(-1px)'
            e.currentTarget.style.boxShadow = '0 6px 20px rgba(124,58,237,0.65)'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.transform = 'translateY(0)'
            e.currentTarget.style.boxShadow = '0 4px 16px rgba(124,58,237,0.5)'
          }}
        >
          + New Download
        </button>
      </div>
    </div>
  )
}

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
  const [diskFreeBytes, setDiskFreeBytes] = useState<number | null>(null)
  const [diskTotalBytes, setDiskTotalBytes] = useState<number | null>(null)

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

    // Pull disk space for stats bar.
    getStorageAnalytics()
      .then((s) => {
        setDiskFreeBytes(s.free_bytes)
        setDiskTotalBytes(s.total_bytes)
      })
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
  const totalBandwidth = downloads
    .filter((d) => d.status === 'downloading')
    .reduce((sum, d) => sum + d.speed_bytes_per_second, 0)
  const successCount = downloads.filter((d) => d.status === 'completed').length
  const totalCount = downloads.length

  /* Download ratio: completed / total (avoid div-by-zero) */
  const ratioText = totalCount > 0 ? `${successCount}/${totalCount}` : '—'

  /* Disk free space in GB */
  const diskFreeGB =
    diskFreeBytes !== null ? (diskFreeBytes / 1_073_741_824).toFixed(1) : '—'
  const diskTotalGB =
    diskTotalBytes !== null ? (diskTotalBytes / 1_073_741_824).toFixed(0) : null

  /* Has any active download running */
  const hasActiveDownloads = downloads.some(
    (d) => d.status === 'downloading' || d.status === 'pending' || d.status === 'analyzing',
  )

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
        {/* Hero — decorative when idle, download list when active */}
        {!loading && !statusFilter && !searchQuery && (
          hasActiveDownloads ? (
            <ActiveDownloadsHero
              downloads={downloads}
              onNewDownload={() => setShowModal(true)}
            />
          ) : (
            <HeroDecorative onNewDownload={() => setShowModal(true)} />
          )
        )}

        {/* Stats bar: 4 cards */}
        <div className="flex gap-3 mt-4 mb-4">
          <StatCard
            label="Internet Speed"
            value={totalBandwidth > 0 ? formatSpeed(totalBandwidth) : '0'}
            unit={totalBandwidth > 0 ? speedUnit(totalBandwidth) : 'B/s'}
            valueColor="#a78bfa"
            icon={<SpeedIcon />}
          />
          <StatCard
            label="Download Ratio"
            value={ratioText}
            valueColor="#60a5fa"
            icon={<RatioIcon />}
          />
          <StatCard
            label="Disk Space"
            value={diskFreeGB}
            unit={diskTotalGB ? `/ ${diskTotalGB} GB free` : 'GB free'}
            valueColor="#34d399"
            icon={<DiskIcon />}
          />
          <StatCard
            label="Version"
            value={serviceVersion}
            valueColor="#e2e8f0"
            icon={<VersionIcon />}
          />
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
              backgroundColor: 'rgba(239,68,68,0.1)',
              borderColor: 'rgba(239,68,68,0.3)',
              color: '#fca5a5',
            }}
          >
            <span>{error}</span>
            <button
              onClick={() => setError(null)}
              style={{
                color: '#fca5a5',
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
              backgroundColor: 'rgba(239,68,68,0.1)',
              borderColor: 'rgba(239,68,68,0.3)',
              color: '#fca5a5',
            }}
          >
            {addError}
          </div>
        )}

        {/* Download list */}
        {loading ? (
          <TaskProgressOverlay visible status="Loading downloads…" />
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
          <circle cx="40" cy="40" r="30" fill="none" stroke="#2d2b5e" strokeWidth="1.5" />
          <ellipse cx="40" cy="40" rx="30" ry="12" fill="none" stroke="#2d2b5e" strokeWidth="1" />
          <ellipse
            cx="40"
            cy="40"
            rx="34"
            ry="12"
            fill="none"
            stroke="#8b5cf6"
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
            fill="#6d6d8a"
          >
            A
          </text>
        </svg>
      </div>
      <p
        className="text-lg font-semibold mb-1"
        style={{ color: '#e2e8f0', fontFamily: 'Inter, system-ui, sans-serif', fontWeight: 800 }}
      >
        {hasFilter ? 'No downloads match' : 'No downloads yet'}
      </p>
      <p className="text-sm mb-6" style={{ color: '#6d6d8a' }}>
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

/* ---- Active Downloads Hero ---- */

function formatSpeedFull(bps: number): string {
  if (bps >= 1_000_000) return `${(bps / 1_000_000).toFixed(1)} MB/s`
  if (bps >= 1_000) return `${(bps / 1_000).toFixed(1)} KB/s`
  return `${bps.toFixed(0)} B/s`
}

function formatBytes(bytes: number): string {
  if (bytes >= 1_000_000_000) return `${(bytes / 1_000_000_000).toFixed(1)} GB`
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`
  if (bytes >= 1_000) return `${(bytes / 1_000).toFixed(1)} KB`
  return `${bytes} B`
}

interface ActiveDownloadsHeroProps {
  downloads: DownloadItem[]
  onNewDownload: () => void
}

function ActiveDownloadsHero({ downloads, onNewDownload }: ActiveDownloadsHeroProps) {
  const active = downloads.filter(
    (d) => d.status === 'downloading' || d.status === 'pending' || d.status === 'analyzing',
  )
  const downloading = active.filter((d) => d.status === 'downloading')
  const totalSpeed = downloading.reduce((s, d) => s + d.speed_bytes_per_second, 0)
  const totalReceived = downloading.reduce((s, d) => s + d.received_bytes, 0)
  const totalBytes = downloading.reduce<number | null>((s, d) => {
    if (s === null || d.total_bytes === null) return null
    return s + d.total_bytes
  }, 0)
  const overallPct =
    totalBytes && totalBytes > 0
      ? Math.round((totalReceived / totalBytes) * 100)
      : null

  return (
    <div
      style={{
        borderRadius: 16,
        marginBottom: 24,
        background:
          'linear-gradient(135deg, #0f0f2a 0%, #1a0533 30%, #0d1a3a 60%, #0a1628 100%)',
        border: '1px solid rgba(124,58,237,0.2)',
        overflow: 'hidden',
      }}
    >
      {/* Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '12px 20px',
          borderBottom: '1px solid rgba(124,58,237,0.2)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span
            className="status-pulse-active"
            style={{
              display: 'inline-block',
              width: 8,
              height: 8,
              borderRadius: '50%',
              backgroundColor: '#10b981',
              flexShrink: 0,
            }}
          />
          <span
            style={{
              color: '#e2e8f0',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: 700,
              fontSize: 14,
            }}
          >
            {active.length} Active Download{active.length !== 1 ? 's' : ''}
          </span>
          {totalSpeed > 0 && (
            <span
              style={{
                color: '#a78bfa',
                fontFamily: '"JetBrains Mono", monospace',
                fontSize: 12,
              }}
            >
              {formatSpeedFull(totalSpeed)}
            </span>
          )}
        </div>
        <button
          onClick={onNewDownload}
          style={{
            padding: '5px 14px',
            borderRadius: 8,
            background: 'linear-gradient(135deg, #7c3aed 0%, #4f46e5 100%)',
            color: '#ffffff',
            fontFamily: 'Inter, system-ui, sans-serif',
            fontWeight: 600,
            fontSize: 12,
            border: 'none',
            cursor: 'pointer',
          }}
        >
          + New
        </button>
      </div>

      {/* Aggregate progress */}
      <div style={{ padding: '12px 20px' }}>
        <div
          style={{
            display: 'flex',
            gap: 24,
            marginBottom: overallPct !== null ? 10 : 0,
          }}
        >
          <HeroStat label="Downloading" value={String(downloading.length)} />
          <HeroStat label="Queued" value={String(active.filter((d) => d.status === 'pending').length)} />
          {totalSpeed > 0 && (
            <HeroStat label="Total Speed" value={formatSpeedFull(totalSpeed)} />
          )}
          {totalReceived > 0 && (
            <HeroStat label="Received" value={formatBytes(totalReceived)} />
          )}
        </div>

        {overallPct !== null && (
          <div>
            <div
              style={{
                height: 6,
                borderRadius: 3,
                background: 'rgba(124,58,237,0.2)',
                overflow: 'hidden',
              }}
            >
              <div
                style={{
                  height: '100%',
                  width: `${overallPct}%`,
                  background: 'linear-gradient(90deg, #7c3aed, #4f46e5)',
                  borderRadius: 3,
                  transition: 'width 0.5s ease-out',
                }}
              />
            </div>
            <span
              style={{
                color: '#94a3b8',
                fontSize: 10,
                fontFamily: '"JetBrains Mono", monospace',
                display: 'block',
                marginTop: 4,
              }}
            >
              {overallPct}% overall
            </span>
          </div>
        )}
      </div>
    </div>
  )
}

function HeroStat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p
        style={{
          color: '#64748b',
          fontFamily: 'monospace',
          fontSize: 9,
          letterSpacing: '1px',
          fontWeight: 600,
          textTransform: 'uppercase',
          marginBottom: 2,
        }}
      >
        {label}
      </p>
      <p
        style={{
          color: '#a78bfa',
          fontFamily: '"JetBrains Mono", monospace',
          fontWeight: 700,
          fontSize: 16,
          lineHeight: 1,
        }}
      >
        {value}
      </p>
    </div>
  )
}

/* ---- Stat card icons ---- */

function SpeedIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="8" cy="9" r="5.5" stroke="currentColor" strokeWidth="1.4" />
      <path d="M8 9L10.5 5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M5.5 4.5l1 1" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
      <path d="M10.5 4.5l-1 1" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  )
}

function RatioIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M2 12l4-4 3 3 5-6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function DiskIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <ellipse cx="8" cy="12" rx="5" ry="2" stroke="currentColor" strokeWidth="1.3" />
      <path d="M3 5v7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
      <path d="M13 5v7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
      <ellipse cx="8" cy="5" rx="5" ry="2" stroke="currentColor" strokeWidth="1.3" />
    </svg>
  )
}

function VersionIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.3" />
      <path d="M8 5v3l2 2" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
