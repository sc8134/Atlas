import { useCallback, useEffect, useState } from 'react'
import {
  AtlasApiError,
  MediaAnalytics,
  QueueMetrics,
  fetchHealth,
  getMediaAnalytics,
  getQueueMetrics,
  listDownloads,
  DownloadItem,
  ServiceHealth,
} from '../api/client'
import StatusBar from '../components/StatusBar'

function formatBytes(bytes: number): string {
  if (bytes >= 1_073_741_824) return `${(bytes / 1_073_741_824).toFixed(2)} GB`
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(1)} MB`
  if (bytes >= 1_024) return `${(bytes / 1_024).toFixed(1)} KB`
  return `${bytes} B`
}

function formatUptime(s: number): string {
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = Math.floor(s % 60)
  if (h > 0) return `${h}h ${m}m`
  if (m > 0) return `${m}m ${sec}s`
  return `${sec}s`
}

interface StatCardProps {
  label: string
  value: string
  sub?: string
  accent?: string
  icon: React.ReactNode
}

function StatCard({ label, value, sub, accent = '#e2e8f0', icon }: StatCardProps) {
  return (
    <div
      className="bg-shell-surface border border-shell-border"
      style={{
        borderRadius: 10,
        padding: '16px 20px',
        boxShadow: '0 2px 10px rgba(0,0,0,0.3)',
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <span
          style={{
            color: '#6d6d8a',
            fontSize: 10,
            fontFamily: 'Inter, sans-serif',
            fontWeight: 600,
            letterSpacing: '1.5px',
            textTransform: 'uppercase',
          }}
        >
          {label}
        </span>
        <span style={{ opacity: 0.5 }}>{icon}</span>
      </div>
      <span
        style={{
          color: accent,
          fontFamily: '"JetBrains Mono", monospace',
          fontSize: 28,
          fontWeight: 700,
          lineHeight: 1,
        }}
      >
        {value}
      </span>
      {sub && (
        <span style={{ color: '#6d6d8a', fontSize: 11, fontFamily: 'Inter, sans-serif' }}>
          {sub}
        </span>
      )}
    </div>
  )
}

interface SectionProps {
  title: string
  children: React.ReactNode
}

function Section({ title, children }: SectionProps) {
  return (
    <div style={{ marginBottom: 28 }}>
      <p
        style={{
          color: '#6d6d8a',
          fontSize: 10,
          fontFamily: 'Inter, sans-serif',
          fontWeight: 600,
          letterSpacing: '2px',
          textTransform: 'uppercase',
          marginBottom: 12,
        }}
      >
        {title}
      </p>
      {children}
    </div>
  )
}

function BarChart({
  data,
}: {
  data: { label: string; value: number; color: string }[]
}) {
  const max = Math.max(...data.map((d) => d.value), 1)
  return (
    <div
      className="bg-shell-surface border border-shell-border"
      style={{
        borderRadius: 10,
        padding: '16px 20px',
        boxShadow: '0 1px 6px rgba(0,0,0,0.3)',
      }}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {data.map((d) => (
          <div key={d.label} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span
              style={{
                width: 80,
                fontSize: 11,
                color: '#6d6d8a',
                fontFamily: 'Inter, sans-serif',
                flexShrink: 0,
                textAlign: 'right',
              }}
            >
              {d.label}
            </span>
            <div
              style={{
                flex: 1,
                height: 20,
                backgroundColor: '#0c0c18',
                borderRadius: 4,
                overflow: 'hidden',
              }}
            >
              <div
                style={{
                  height: '100%',
                  width: `${(d.value / max) * 100}%`,
                  backgroundColor: d.color,
                  borderRadius: 4,
                  transition: 'width 0.5s ease',
                  minWidth: d.value > 0 ? 4 : 0,
                }}
              />
            </div>
            <span
              style={{
                width: 32,
                fontSize: 11,
                fontFamily: '"JetBrains Mono", monospace',
                color: '#a5b4fc',
                flexShrink: 0,
              }}
            >
              {d.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

const MEDIA_TYPE_COLORS: Record<string, string> = {
  video: '#f59e0b',
  audio: '#06b6d4',
  image: '#8b5cf6',
  document: '#10b981',
  archive: '#64748b',
  other: '#94a3b8',
}

const STATUS_COLORS: Record<string, string> = {
  completed: '#10b981',
  downloading: '#06b6d4',
  pending: '#f59e0b',
  failed: '#ef4444',
  paused: '#94a3b8',
  analyzing: '#8b5cf6',
  cancelled: '#475569',
}

export default function AnalyticsPage() {
  const [health, setHealth] = useState<ServiceHealth | null>(null)
  const [downloads, setDownloads] = useState<DownloadItem[]>([])
  const [media, setMedia] = useState<MediaAnalytics | null>(null)
  const [queue, setQueue] = useState<QueueMetrics | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadAll = useCallback(async () => {
    try {
      const [h, dl, q] = await Promise.all([
        fetchHealth(),
        listDownloads(),
        getQueueMetrics(),
      ])
      setHealth(h)
      setDownloads(dl)
      setQueue(q)
      setError(null)
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Failed to load analytics')
    } finally {
      setLoading(false)
    }
    try {
      const m = await getMediaAnalytics()
      setMedia(m)
    } catch {
      // media analytics non-fatal
    }
  }, [])

  useEffect(() => {
    loadAll()
    const t = setInterval(loadAll, 15_000)
    return () => clearInterval(t)
  }, [loadAll])

  const totalDownloads = downloads.length
  const completed = downloads.filter((d) => d.status === 'completed').length
  const failed = downloads.filter((d) => d.status === 'failed').length
  const active = downloads.filter((d) => d.status === 'downloading').length
  const successRate = totalDownloads > 0 ? Math.round((completed / totalDownloads) * 100) : 0
  const totalBytes = downloads.reduce((s, d) => s + d.received_bytes, 0)

  // Status breakdown for bar chart
  const statusCounts: Record<string, number> = {}
  for (const d of downloads) {
    statusCounts[d.status] = (statusCounts[d.status] ?? 0) + 1
  }
  const statusBars = Object.entries(statusCounts).map(([status, count]) => ({
    label: status,
    value: count,
    color: STATUS_COLORS[status] ?? '#94a3b8',
  }))

  // Media type breakdown
  const mediaBars = media
    ? Object.entries(media.media_by_type).map(([type, count]) => ({
        label: type,
        value: count as number,
        color: MEDIA_TYPE_COLORS[type] ?? '#94a3b8',
      }))
    : []

  if (loading) {
    return (
      <div style={{ paddingTop: 88, paddingLeft: 24, paddingRight: 24 }}>
        <p style={{ color: '#6d6d8a' }}>Loading analytics...</p>
      </div>
    )
  }

  return (
    <>
      {/* Fixed top bar */}
      <header
        className="border-b border-shell-border"
        style={{
          position: 'fixed',
          top: 0,
          right: 0,
          left: 220,
          height: 64,
          zIndex: 20,
          background: 'linear-gradient(180deg,#0c0c18 0%,#0f0f1a 100%)',
          display: 'flex',
          alignItems: 'center',
          padding: '0 24px',
          gap: 12,
        }}
      >
        <div>
          <h1
            style={{
              color: '#e2e8f0',
              fontFamily: 'Inter, sans-serif',
              fontWeight: 800,
              fontSize: 20,
              lineHeight: 1.2,
            }}
          >
            Analytics
          </h1>
          <p style={{ color: '#6d6d8a', fontSize: 12 }}>
            Download stats, media library metrics and system health
          </p>
        </div>
        <div style={{ marginLeft: 'auto' }}>
          <button
            onClick={loadAll}
            style={{
              padding: '5px 14px',
              borderRadius: 8,
              border: '1px solid #1e1b4b',
              backgroundColor: '#13131f',
              color: '#a5b4fc',
              fontSize: 12,
              fontFamily: 'Inter, sans-serif',
              cursor: 'pointer',
            }}
          >
            Refresh
          </button>
        </div>
      </header>

      <main
        className="page-fade"
        style={{
          paddingTop: 80,
          paddingBottom: 60,
          paddingLeft: 24,
          paddingRight: 24,
          minHeight: '100vh',
        }}
      >
        {error && (
          <div
            style={{
              backgroundColor: 'rgba(239,68,68,0.1)',
              border: '1px solid rgba(239,68,68,0.3)',
              borderRadius: 8,
              padding: '8px 14px',
              color: '#fca5a5',
              fontSize: 12,
              marginBottom: 16,
            }}
          >
            {error}
          </div>
        )}

        {/* Service row */}
        {health && (
          <Section title="Service">
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))',
                gap: 12,
              }}
            >
              <StatCard
                label="Version"
                value={health.version}
                accent="#fbbf24"
                icon={<VersionIcon />}
              />
              <StatCard
                label="Uptime"
                value={formatUptime(health.uptime_seconds)}
                accent="#38bdf8"
                icon={<ClockIcon />}
              />
              <StatCard
                label="Status"
                value={health.status.toUpperCase()}
                accent={health.status === 'ok' ? '#34d399' : '#f87171'}
                icon={<PulseIcon />}
              />
              {queue && (
                <StatCard
                  label="Active Workers"
                  value={String(queue.active_workers)}
                  sub={`${queue.queued_items} queued`}
                  accent="#c4b5fd"
                  icon={<WorkerIcon />}
                />
              )}
            </div>
          </Section>
        )}

        {/* Downloads row */}
        <Section title="Downloads">
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))',
              gap: 12,
              marginBottom: 16,
            }}
          >
            <StatCard label="Total" value={String(totalDownloads)} accent="#e2e8f0" icon={<DownloadIcon />} />
            <StatCard
              label="Completed"
              value={String(completed)}
              accent="#34d399"
              icon={<CheckIcon />}
            />
            <StatCard
              label="Active"
              value={String(active)}
              accent="#38bdf8"
              icon={<SpinnerIcon />}
            />
            <StatCard
              label="Failed"
              value={String(failed)}
              accent={failed > 0 ? '#f87171' : '#e2e8f0'}
              icon={<ErrorIcon />}
            />
            <StatCard
              label="Success Rate"
              value={`${successRate}%`}
              accent={successRate >= 80 ? '#34d399' : successRate >= 50 ? '#fbbf24' : '#f87171'}
              icon={<RateIcon />}
            />
            <StatCard
              label="Data Received"
              value={formatBytes(totalBytes)}
              accent="#a5b4fc"
              icon={<DataIcon />}
            />
          </div>

          {statusBars.length > 0 && (
            <div>
              <p
                style={{
                  color: '#6d6d8a',
                  fontSize: 10,
                  fontFamily: 'Inter, sans-serif',
                  fontWeight: 600,
                  letterSpacing: '1.5px',
                  textTransform: 'uppercase',
                  marginBottom: 8,
                }}
              >
                By Status
              </p>
              <BarChart data={statusBars} />
            </div>
          )}
        </Section>

        {/* Media row */}
        {media && (
          <Section title="Media Library">
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))',
                gap: 12,
                marginBottom: 16,
              }}
            >
              <StatCard
                label="Total Items"
                value={String(media.total_media_items)}
                accent="#fbbf24"
                icon={<MediaIcon />}
              />
              <StatCard
                label="Library Size"
                value={formatBytes(media.total_media_size_bytes)}
                accent="#38bdf8"
                icon={<DataIcon />}
              />
              <StatCard
                label="Conversions"
                value={String(media.conversion_count)}
                accent="#c4b5fd"
                icon={<ConvertIcon />}
              />
            </div>
            {mediaBars.length > 0 && (
              <div>
                <p
                  style={{
                    color: '#6d6d8a',
                    fontSize: 10,
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: 600,
                    letterSpacing: '1.5px',
                    textTransform: 'uppercase',
                    marginBottom: 8,
                  }}
                >
                  By Type
                </p>
                <BarChart data={mediaBars} />
              </div>
            )}
          </Section>
        )}

        {/* Coming-soon charts section */}
        <Section title="Advanced Charts">
          <div
            className="bg-shell-surface border border-shell-border"
            style={{
              borderRadius: 10,
              padding: '32px 24px',
              textAlign: 'center',
              boxShadow: '0 1px 6px rgba(0,0,0,0.3)',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 16 }}>
              <svg width="48" height="48" viewBox="0 0 48 48" fill="none" aria-hidden="true">
                <rect x="4" y="28" width="8" height="16" rx="2" fill="rgba(124,58,237,0.3)" stroke="rgba(124,58,237,0.5)" strokeWidth="1.5" />
                <rect x="16" y="18" width="8" height="26" rx="2" fill="rgba(124,58,237,0.3)" stroke="rgba(124,58,237,0.5)" strokeWidth="1.5" />
                <rect x="28" y="8" width="8" height="36" rx="2" fill="rgba(124,58,237,0.3)" stroke="rgba(124,58,237,0.5)" strokeWidth="1.5" />
                <rect x="40" y="22" width="4" height="22" rx="2" fill="rgba(74,74,106,0.3)" stroke="#4a4a6a" strokeWidth="1.5" strokeDasharray="3 2" />
              </svg>
            </div>
            <p
              style={{
                color: '#e2e8f0',
                fontFamily: 'Inter, sans-serif',
                fontWeight: 700,
                fontSize: 15,
                marginBottom: 6,
              }}
            >
              Time-series &amp; trend charts
            </p>
            <p style={{ color: '#6d6d8a', fontSize: 13, marginBottom: 16 }}>
              Download speed history, activity heatmaps, and storage growth charts are on the roadmap.
            </p>
            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '5px 14px',
                borderRadius: 20,
                border: '1px solid rgba(124,58,237,0.4)',
                backgroundColor: 'rgba(124,58,237,0.1)',
                color: '#c4b5fd',
                fontSize: 11,
                fontFamily: 'Inter, sans-serif',
                fontWeight: 600,
                letterSpacing: '1px',
              }}
            >
              <span style={{ width: 6, height: 6, borderRadius: '50%', backgroundColor: '#8b5cf6', display: 'inline-block' }} />
              Coming soon
            </span>
          </div>
        </Section>
      </main>

      <StatusBar downloads={downloads} version={health?.version ?? ''} />
    </>
  )
}

// --- Inline icons ---

function VersionIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <path d="M4 8h8M4 5h5M4 11h3" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  )
}
function ClockIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <circle cx="8" cy="8" r="6" stroke="#94a3b8" strokeWidth="1.4" />
      <path d="M8 5v3l2 2" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  )
}
function PulseIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <path d="M1 8h3l2-5 3 10 2-5h4" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
function WorkerIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <rect x="2" y="2" width="5" height="5" rx="1" stroke="#94a3b8" strokeWidth="1.4" />
      <rect x="9" y="2" width="5" height="5" rx="1" stroke="#94a3b8" strokeWidth="1.4" />
      <rect x="2" y="9" width="5" height="5" rx="1" stroke="#94a3b8" strokeWidth="1.4" />
      <rect x="9" y="9" width="5" height="5" rx="1" stroke="#94a3b8" strokeWidth="1.4" />
    </svg>
  )
}
function DownloadIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <path d="M8 2v8M4 7l4 4 4-4M2 13h12" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
function CheckIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <circle cx="8" cy="8" r="6" stroke="#94a3b8" strokeWidth="1.4" />
      <path d="M5 8l2 2 4-4" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
function SpinnerIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <circle cx="8" cy="8" r="6" stroke="#94a3b8" strokeWidth="1.4" strokeDasharray="4 4" />
    </svg>
  )
}
function ErrorIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <circle cx="8" cy="8" r="6" stroke="#94a3b8" strokeWidth="1.4" />
      <path d="M8 5v3M8 11h.01" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  )
}
function RateIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <path d="M2 12l3-5 3 2 3-6 3 4" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
function DataIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <ellipse cx="8" cy="4" rx="5" ry="2" stroke="#94a3b8" strokeWidth="1.4" />
      <path d="M3 4v4c0 1.1 2.24 2 5 2s5-.9 5-2V4" stroke="#94a3b8" strokeWidth="1.4" />
      <path d="M3 8v4c0 1.1 2.24 2 5 2s5-.9 5-2V8" stroke="#94a3b8" strokeWidth="1.4" />
    </svg>
  )
}
function MediaIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <rect x="1" y="3" width="14" height="9" rx="1.5" stroke="#94a3b8" strokeWidth="1.4" />
      <path d="M6 6l5 2.5L6 11V6z" fill="#94a3b8" />
    </svg>
  )
}
function ConvertIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <path d="M2 8a6 6 0 1 0 6-6" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M2 2v6h6" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
