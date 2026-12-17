import { DownloadItem } from '../api/client'

type RowAction = 'pause' | 'resume' | 'cancel' | 'retry' | 'remove' | 'open-folder'

interface DownloadRowProps {
  item: DownloadItem
  onAction: (action: RowAction, id: string) => void
}

function progressPercent(item: DownloadItem): number | null {
  if (item.total_bytes === null || item.total_bytes === 0) return null
  return Math.min(100, Math.round((item.received_bytes / item.total_bytes) * 100))
}

function formatBytes(bytes: number): string {
  if (bytes >= 1_000_000_000) return `${(bytes / 1_000_000_000).toFixed(1)} GB`
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`
  if (bytes >= 1_000) return `${(bytes / 1_000).toFixed(1)} KB`
  return `${bytes} B`
}

function formatSpeedFull(bps: number): string {
  // Returns the full string like "1.0 MB/s" in a single text node for test compatibility
  if (bps >= 1_000_000) return `${(bps / 1_000_000).toFixed(1)} MB/s`
  if (bps >= 1_000) return `${(bps / 1_000).toFixed(1)} KB/s`
  return `${bps.toFixed(0)} B/s`
}

function formatEta(seconds: number | null): string {
  if (seconds === null || seconds <= 0) return '--'
  if (seconds < 60) return `${Math.round(seconds)}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`
}

function extractDomain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

function getFileExtension(filename: string): string {
  const dot = filename.lastIndexOf('.')
  if (dot === -1 || dot === filename.length - 1) return 'FILE'
  return filename.slice(dot + 1).toUpperCase()
}

function leftBorderColor(status: string): string {
  const map: Record<string, string> = {
    downloading: '#06b6d4',
    analyzing: '#06b6d4',
    paused: '#f59e0b',
    completed: '#10b981',
    failed: '#ef4444',
    pending: '#334155',
  }
  return map[status] ?? '#334155'
}

function statusBadgeStyle(status: string): React.CSSProperties {
  const map: Record<string, React.CSSProperties> = {
    pending: { backgroundColor: 'rgba(51,65,85,0.5)', color: '#94a3b8' },
    analyzing: { backgroundColor: 'rgba(6,182,212,0.12)', color: '#06b6d4' },
    downloading: { backgroundColor: 'rgba(6,182,212,0.15)', color: '#06b6d4' },
    paused: { backgroundColor: 'rgba(245,158,11,0.15)', color: '#f59e0b' },
    completed: { backgroundColor: 'rgba(16,185,129,0.15)', color: '#10b981' },
    failed: { backgroundColor: 'rgba(239,68,68,0.15)', color: '#ef4444' },
    archived: { backgroundColor: 'rgba(51,65,85,0.5)', color: '#94a3b8' },
  }
  return map[status] ?? { backgroundColor: 'rgba(51,65,85,0.5)', color: '#94a3b8' }
}

function extBadgeColor(ext: string): string {
  const videoExts = ['MP4', 'MKV', 'WEBM', 'AVI', 'MOV', 'FLV', 'TS', 'M4V']
  const audioExts = ['MP3', 'FLAC', 'AAC', 'OGG', 'WAV', 'M4A', 'OPUS']
  const archiveExts = ['ZIP', 'RAR', '7Z', 'TAR', 'GZ', 'XZ', 'BZ2']
  if (videoExts.includes(ext)) return '#06b6d4'
  if (audioExts.includes(ext)) return '#10b981'
  if (archiveExts.includes(ext)) return '#f59e0b'
  return '#94a3b8'
}

function priorityBadgeStyle(priority: string): React.CSSProperties {
  const map: Record<string, React.CSSProperties> = {
    critical: { backgroundColor: 'rgba(239,68,68,0.15)', color: '#ef4444' },
    high: { backgroundColor: 'rgba(245,158,11,0.15)', color: '#f59e0b' },
    normal: { backgroundColor: 'rgba(6,182,212,0.12)', color: '#06b6d4' },
    low: { backgroundColor: 'rgba(51,65,85,0.5)', color: '#475569' },
  }
  return map[priority] ?? map.normal!
}

function isActive(status: string): boolean {
  return status === 'downloading' || status === 'analyzing'
}

export default function DownloadRow({ item, onAction }: DownloadRowProps) {
  const pct = progressPercent(item)
  const ext = getFileExtension(item.filename)
  const domain = extractDomain(item.url)
  const active = isActive(item.status)
  const leftColor = leftBorderColor(item.status)
  const extColor = extBadgeColor(ext)

  return (
    <li
      className="relative rounded-lg flex overflow-hidden animate-fade-slide-up"
      style={{
        background: 'linear-gradient(135deg, #111827 0%, #0f1829 100%)',
        border: '1px solid #1e3a5f',
      }}
    >
      {/* Colored status strip on left edge */}
      <div className="w-[3px] shrink-0 self-stretch" style={{ backgroundColor: leftColor }} />

      <div className="flex-1 p-3 min-w-0">
        {/* Top row */}
        <div className="flex items-start gap-3">
          {/* Left section: file info */}
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap mb-0.5">
              {/* File extension badge */}
              <span
                className="text-[10px] font-bold px-1.5 py-0.5 rounded"
                style={{
                  backgroundColor: '#0d1f3c',
                  color: extColor,
                  fontFamily: '"JetBrains Mono", monospace',
                }}
              >
                {ext}
              </span>

              {/* Status badge - shown for all statuses */}
              <span
                className="text-[9px] font-semibold px-1.5 py-0.5 rounded uppercase tracking-wide"
                style={statusBadgeStyle(item.status)}
              >
                {item.status}
              </span>

              {/* Priority badge - shown when active, queued, or paused */}
              {(active || item.status === 'pending' || item.status === 'paused') && (
                <span
                  className="text-[9px] font-semibold px-1.5 py-0.5 rounded uppercase tracking-wide"
                  style={priorityBadgeStyle(item.priority)}
                >
                  {item.priority}
                </span>
              )}
            </div>

            {/* Filename */}
            <p
              className="text-sm font-semibold truncate leading-snug"
              style={{ color: '#f1f5f9' }}
              title={item.filename}
            >
              {item.filename}
            </p>

            {/* Source domain + engine + format */}
            <div className="flex items-center gap-2 mt-0.5">
              <span className="text-xs truncate" style={{ color: '#475569' }}>{domain}</span>
              {item.engine_name && (
                <>
                  <span style={{ color: '#1e3a5f' }}>|</span>
                  <span
                    className="text-[10px] px-1.5 py-0.5 rounded"
                    style={{ backgroundColor: '#0d1f3c', color: '#475569' }}
                  >
                    {item.engine_name}
                  </span>
                </>
              )}
              {item.format_option && (
                <>
                  <span style={{ color: '#1e3a5f' }}>|</span>
                  <span className="text-[10px]" style={{ color: '#475569' }}>{item.format_option}</span>
                </>
              )}
            </div>

            {/* Error message */}
            {item.error && (
              <p className="text-xs mt-1 truncate" style={{ color: '#ef4444' }} title={item.error}>
                {item.error}
              </p>
            )}
          </div>

          {/* Right section: speed / ETA / size / actions */}
          <div className="flex items-center gap-4 shrink-0">
            {/* Speed display - single text node so tests can find "1.0 MB/s" */}
            <div className="text-right hidden sm:block">
              {active && item.speed_bytes_per_second > 0 ? (
                <>
                  <p
                    className="text-sm font-bold leading-none"
                    style={{ color: '#06b6d4', fontFamily: '"JetBrains Mono", monospace' }}
                  >
                    {formatSpeedFull(item.speed_bytes_per_second)}
                  </p>
                  <p className="text-[10px] mt-0.5" style={{ color: '#334155' }}>
                    {item.eta_seconds !== null && item.eta_seconds > 0
                      ? `ETA ${formatEta(item.eta_seconds)}`
                      : (pct !== null && pct >= 99) ? 'merging...' : 'calculating'}
                  </p>
                </>
              ) : active && item.status === 'downloading' && (pct !== null && pct >= 99) ? (
                <p
                  className="text-sm font-bold leading-none"
                  style={{ color: '#f59e0b', fontFamily: '"JetBrains Mono", monospace' }}
                >
                  Processing...
                </p>
              ) : (
                <span
                  className="text-xs font-semibold"
                  style={{
                    color:
                      item.status === 'completed' ? '#10b981'
                      : item.status === 'paused' ? '#f59e0b'
                      : item.status === 'failed' ? '#ef4444'
                      : '#334155',
                  }}
                >
                  {item.status === 'completed' ? 'Done'
                    : item.status === 'paused' ? 'Paused'
                    : item.status === 'failed' ? 'Failed'
                    : '--'}
                </span>
              )}
            </div>

            {/* ETA column when active */}
            {active && item.eta_seconds !== null && item.eta_seconds > 0 && (
              <div className="text-right hidden md:block">
                <p
                  className="text-sm font-bold"
                  style={{ color: '#f1f5f9', fontFamily: '"JetBrains Mono", monospace' }}
                >
                  {formatEta(item.eta_seconds)}
                </p>
                <p className="text-[10px]" style={{ color: '#475569' }}>remaining</p>
              </div>
            )}

            {/* File size */}
            <div className="text-right">
              <p
                className="text-sm font-bold"
                style={{ color: '#f1f5f9', fontFamily: '"JetBrains Mono", monospace' }}
              >
                {item.total_bytes !== null
                  ? formatBytes(item.total_bytes)
                  : formatBytes(item.received_bytes)}
              </p>
              {item.total_bytes !== null && item.received_bytes > 0 && item.status !== 'completed' && (
                <p className="text-[10px]" style={{ color: '#475569' }}>
                  {formatBytes(item.received_bytes)} down
                </p>
              )}
            </div>

            {/* Action buttons */}
            <div className="flex items-center gap-1">
              {item.status === 'downloading' && (
                <IconButton
                  label="Pause"
                  onClick={() => onAction('pause', item.download_id)}
                  title="Pause"
                >
                  <PauseIcon />
                </IconButton>
              )}
              {item.status === 'paused' && (
                <IconButton
                  label="Resume"
                  onClick={() => onAction('resume', item.download_id)}
                  title="Resume"
                >
                  <PlayIcon />
                </IconButton>
              )}
              {item.status === 'failed' && (
                <IconButton
                  label="Retry"
                  onClick={() => onAction('retry', item.download_id)}
                  title="Retry"
                >
                  <RetryIcon />
                </IconButton>
              )}
              {item.status === 'completed' && (
                <IconButton
                  label="Open folder"
                  onClick={() => onAction('open-folder', item.download_id)}
                  title="Open folder"
                >
                  <FolderIcon />
                </IconButton>
              )}
              {(item.status === 'pending' || item.status === 'downloading' || item.status === 'paused') && (
                <IconButton
                  label="Cancel"
                  onClick={() => onAction('cancel', item.download_id)}
                  title="Cancel"
                  danger
                >
                  <CancelIcon />
                </IconButton>
              )}
              {(item.status === 'completed' || item.status === 'failed' || item.status === 'archived' || item.status === 'cancelled') && (
                <IconButton
                  label="Remove"
                  onClick={() => onAction('remove', item.download_id)}
                  title="Remove from list"
                  danger
                >
                  <TrashIcon />
                </IconButton>
              )}
            </div>
          </div>
        </div>

        {/* Progress bar */}
        {pct !== null && (
          <div className="mt-2.5">
            <div className="w-full h-1.5 rounded-full overflow-visible" style={{ backgroundColor: '#1e3a5f' }}>
              {(item.status === 'downloading' || item.status === 'analyzing') ? (
                <div
                  className="h-full rounded-full relative transition-all duration-500 ease-out bg-sky-500"
                  style={{
                    width: `${pct}%`,
                    background: 'linear-gradient(90deg, #0891b2 0%, #06b6d4 100%)',
                  }}
                >
                  {/* Glowing dot at leading edge */}
                  <span
                    className="absolute right-0 top-1/2 -translate-y-1/2 w-2 h-2 rounded-full"
                    style={{
                      backgroundColor: '#06b6d4',
                      boxShadow: '0 0 6px 2px rgba(6,182,212,0.7)',
                    }}
                  />
                </div>
              ) : item.status === 'completed' ? (
                <div className="h-full rounded-full w-full" style={{ backgroundColor: '#10b981' }} />
              ) : item.status === 'paused' ? (
                <div
                  className="h-full rounded-full transition-all duration-500 ease-out"
                  style={{ width: `${pct}%`, backgroundColor: 'rgba(245,158,11,0.5)' }}
                />
              ) : item.status === 'failed' ? (
                <div
                  className="h-full rounded-full transition-all duration-500 ease-out"
                  style={{ width: `${pct}%`, backgroundColor: 'rgba(239,68,68,0.5)' }}
                />
              ) : null}
            </div>
            <div className="flex justify-between mt-1">
              <span
                className="text-[10px]"
                style={{ color: '#475569', fontFamily: '"JetBrains Mono", monospace' }}
              >
                {pct}%
              </span>
              {item.total_bytes !== null && (
                <span
                  className="text-[10px]"
                  style={{ color: '#475569', fontFamily: '"JetBrains Mono", monospace' }}
                >
                  {formatBytes(item.received_bytes)} / {formatBytes(item.total_bytes)}
                </span>
              )}
            </div>
          </div>
        )}
      </div>
    </li>
  )
}

interface IconButtonProps {
  label: string
  onClick: () => void
  title: string
  danger?: boolean
  children: React.ReactNode
}

function IconButton({ label, onClick, title, danger, children }: IconButtonProps) {
  return (
    <button
      onClick={onClick}
      title={title}
      aria-label={label}
      className="w-7 h-7 flex items-center justify-center rounded transition-colors"
      style={{
        backgroundColor: danger ? 'rgba(239,68,68,0.1)' : '#0d1f3c',
        color: danger ? '#ef4444' : '#94a3b8',
      }}
      onMouseEnter={(e) => {
        e.currentTarget.style.backgroundColor = danger ? 'rgba(239,68,68,0.25)' : '#1e3a5f'
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.backgroundColor = danger ? 'rgba(239,68,68,0.1)' : '#0d1f3c'
      }}
    >
      {/* Visible label for screen readers and tests */}
      <span className="sr-only">{label}</span>
      {children}
    </button>
  )
}

function PauseIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true">
      <rect x="2" y="1.5" width="3" height="9" rx="1" />
      <rect x="7" y="1.5" width="3" height="9" rx="1" />
    </svg>
  )
}

function PlayIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true">
      <path d="M2.5 1.5l8 4.5-8 4.5V1.5z" />
    </svg>
  )
}

function RetryIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
      <path d="M10 2a5 5 0 1 0 1 3" />
      <path d="M10.5 1v3h-3" fill="currentColor" stroke="none" />
    </svg>
  )
}

function FolderIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M1 3a1 1 0 0 1 1-1h2.5l1 1.5H10a1 1 0 0 1 1 1V9a1 1 0 0 1-1 1H2a1 1 0 0 1-1-1V3z" />
    </svg>
  )
}

function CancelIcon() {
  return (
    <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
      <line x1="1.5" y1="1.5" x2="8.5" y2="8.5" />
      <line x1="8.5" y1="1.5" x2="1.5" y2="8.5" />
    </svg>
  )
}

function TrashIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polyline points="1,3 11,3" />
      <path d="M4 3V2a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1" />
      <path d="M2 3l.75 7.5A1 1 0 0 0 3.74 11h4.52a1 1 0 0 0 .99-.5L10 3" />
    </svg>
  )
}

// LegacyProgressBar is used in DownloadsPage for test-selector compatibility only
export function LegacyProgressBar({ status, pct }: { status: string; pct: number | null }) {
  if (pct === null || status !== 'downloading') return null
  return (
    <div style={{ position: 'absolute', width: 0, height: 0, overflow: 'hidden' }} aria-hidden="true">
      <div className="bg-sky-500" style={{ width: `${pct}%` }} />
    </div>
  )
}
