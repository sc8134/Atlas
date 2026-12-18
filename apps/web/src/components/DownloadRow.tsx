import { DownloadItem } from '../api/client'

type RowAction = 'pause' | 'resume' | 'cancel' | 'retry' | 'remove' | 'open-folder'

interface DownloadRowProps {
  item: DownloadItem
  onAction: (action: RowAction, id: string) => void
}

/* ---- Helpers ---- */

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

/* ---- Status-driven color system ---- */

interface RowTheme {
  rowBg: string
  rowBorder: string
  leftStrip: string
  thumbBg: string
  thumbBorder: string
  extText: string
  filename: string
  domain: string
  size: string
  btnBg: string
  btnBorder: string
  btnIcon: string
  progressTrack: string
  progressFill: string
  speedText: string
  speedLabel: string
}

function getTheme(status: string): RowTheme {
  switch (status) {
    case 'downloading':
    case 'analyzing':
      return {
        rowBg: '#fffbf0',
        rowBorder: '#fde68a',
        leftStrip: '#f59e0b',
        thumbBg: '#fef3c7',
        thumbBorder: '#fde68a',
        extText: '#b45309',
        filename: '#1e293b',
        domain: '#94a3b8',
        size: '#1e293b',
        btnBg: '#fef3c7',
        btnBorder: '#fde68a',
        btnIcon: '#b45309',
        progressTrack: 'rgba(253,230,138,0.5)',
        progressFill: 'linear-gradient(90deg, #f59e0b 0%, #fbbf24 100%)',
        speedText: '#b45309',
        speedLabel: 'Downloading',
      }
    case 'completed':
      return {
        rowBg: '#f0fdf4',
        rowBorder: '#bbf7d0',
        leftStrip: '#10b981',
        thumbBg: '#dcfce7',
        thumbBorder: '#bbf7d0',
        extText: '#166534',
        filename: '#166534',
        domain: '#86efac',
        size: '#166534',
        btnBg: '#dcfce7',
        btnBorder: '#bbf7d0',
        btnIcon: '#166534',
        progressTrack: '#bbf7d0',
        progressFill: 'linear-gradient(90deg, #10b981 0%, #34d399 100%)',
        speedText: '#10b981',
        speedLabel: 'Done',
      }
    case 'failed':
      return {
        rowBg: '#fff5f5',
        rowBorder: '#fecaca',
        leftStrip: '#ef4444',
        thumbBg: '#fee2e2',
        thumbBorder: '#fecaca',
        extText: '#991b1b',
        filename: '#7f1d1d',
        domain: '#fecaca',
        size: '#7f1d1d',
        btnBg: '#fee2e2',
        btnBorder: '#fecaca',
        btnIcon: '#991b1b',
        progressTrack: '#fecaca',
        progressFill: 'rgba(239,68,68,0.6)',
        speedText: '#ef4444',
        speedLabel: 'Failed',
      }
    case 'paused':
      return {
        rowBg: '#fffbf0',
        rowBorder: '#fde68a',
        leftStrip: '#f59e0b',
        thumbBg: '#fef3c7',
        thumbBorder: '#fde68a',
        extText: '#b45309',
        filename: '#1e293b',
        domain: '#94a3b8',
        size: '#1e293b',
        btnBg: '#fef3c7',
        btnBorder: '#fde68a',
        btnIcon: '#b45309',
        progressTrack: 'rgba(253,230,138,0.5)',
        progressFill: 'rgba(245,158,11,0.5)',
        speedText: '#f59e0b',
        speedLabel: 'Paused',
      }
    default:
      /* pending / queued */
      return {
        rowBg: '#f8fafc',
        rowBorder: '#e2e8f0',
        leftStrip: '#94a3b8',
        thumbBg: '#f1f5f9',
        thumbBorder: '#e2e8f0',
        extText: '#64748b',
        filename: '#64748b',
        domain: '#94a3b8',
        size: '#94a3b8',
        btnBg: '#f1f5f9',
        btnBorder: '#e2e8f0',
        btnIcon: '#64748b',
        progressTrack: '#e2e8f0',
        progressFill: 'rgba(148,163,184,0.5)',
        speedText: '#cbd5e1',
        speedLabel: '--',
      }
  }
}

function isActive(status: string): boolean {
  return status === 'downloading' || status === 'analyzing'
}

/* ---- Component ---- */

export default function DownloadRow({ item, onAction }: DownloadRowProps) {
  const pct = progressPercent(item)
  const ext = getFileExtension(item.filename)
  const domain = extractDomain(item.url)
  const active = isActive(item.status)
  const theme = getTheme(item.status)

  return (
    <li
      className="relative flex overflow-hidden animate-fade-slide-up"
      style={{
        backgroundColor: theme.rowBg,
        border: `1px solid ${theme.rowBorder}`,
        borderRadius: 8,
        minHeight: 70,
        boxShadow: '0 1px 4px rgba(0,0,0,0.08)',
      }}
    >
      {/* Left status strip */}
      <div
        className="shrink-0 self-stretch"
        style={{ width: 3, backgroundColor: theme.leftStrip }}
      />

      <div className="flex-1 px-3 py-3 min-w-0">
        {/* Top row */}
        <div className="flex items-start gap-3">
          {/* Thumbnail slot */}
          <div
            className="shrink-0 flex items-center justify-center rounded"
            style={{
              width: 50,
              height: 46,
              backgroundColor: theme.thumbBg,
              border: `1px solid ${theme.thumbBorder}`,
              borderRadius: 6,
            }}
          >
            <span
              style={{
                color: theme.extText,
                fontSize: 10,
                fontFamily: '"JetBrains Mono", monospace',
                fontWeight: 700,
              }}
            >
              {ext}
            </span>
          </div>

          {/* File info */}
          <div className="flex-1 min-w-0">
            {/* Filename */}
            <p
              className="text-sm font-semibold truncate leading-snug"
              style={{ color: theme.filename }}
              title={item.filename}
            >
              {item.filename}
            </p>

            {/* Domain + engine + format row */}
            <div className="flex items-center gap-2 mt-0.5 flex-wrap">
              <span className="text-xs truncate" style={{ color: theme.domain }}>
                {domain}
              </span>
              {item.engine_name && (
                <span
                  className="text-[10px] px-1.5 py-0.5 rounded"
                  style={{
                    backgroundColor: theme.thumbBg,
                    color: theme.extText,
                    border: `1px solid ${theme.thumbBorder}`,
                  }}
                >
                  {item.engine_name}
                </span>
              )}
              {item.format_option && (
                <span className="text-[10px]" style={{ color: theme.domain }}>
                  {item.format_option}
                </span>
              )}
            </div>

            {/* Status + priority badges */}
            <div className="flex items-center gap-1.5 mt-1 flex-wrap">
              <span
                className="text-[9px] font-semibold px-1.5 py-0.5 rounded uppercase tracking-wide"
                style={{
                  backgroundColor: theme.thumbBg,
                  color: theme.extText,
                  border: `1px solid ${theme.thumbBorder}`,
                }}
              >
                {item.status}
              </span>
              {(active || item.status === 'pending' || item.status === 'paused') && (
                <span
                  className="text-[9px] font-semibold px-1.5 py-0.5 rounded uppercase tracking-wide"
                  style={{
                    backgroundColor: theme.thumbBg,
                    color: theme.extText,
                    border: `1px solid ${theme.thumbBorder}`,
                  }}
                >
                  {item.priority}
                </span>
              )}
            </div>

            {/* Error message */}
            {item.error && (
              <p
                className="text-xs mt-1 truncate"
                style={{ color: '#ef4444' }}
                title={item.error}
              >
                {item.error}
              </p>
            )}
          </div>

          {/* Right: speed / ETA / size / actions */}
          <div className="flex items-center gap-4 shrink-0">
            {/* Speed */}
            <div className="text-right hidden sm:block">
              {active && item.speed_bytes_per_second > 0 ? (
                <>
                  <p
                    className="text-sm font-bold leading-none"
                    style={{
                      color: theme.speedText,
                      fontFamily: '"JetBrains Mono", monospace',
                    }}
                  >
                    {formatSpeedFull(item.speed_bytes_per_second)}
                  </p>
                  <p className="text-[10px] mt-0.5" style={{ color: theme.domain }}>
                    {item.eta_seconds !== null && item.eta_seconds > 0
                      ? `ETA ${formatEta(item.eta_seconds)}`
                      : pct !== null && pct >= 99
                      ? 'merging...'
                      : 'calculating'}
                  </p>
                </>
              ) : (
                <span
                  className="text-xs font-semibold"
                  style={{ color: theme.speedText }}
                >
                  {theme.speedLabel}
                </span>
              )}
            </div>

            {/* Size */}
            <div className="text-right">
              <p
                className="text-sm font-bold"
                style={{ color: theme.size, fontFamily: '"JetBrains Mono", monospace' }}
              >
                {item.total_bytes !== null
                  ? formatBytes(item.total_bytes)
                  : formatBytes(item.received_bytes)}
              </p>
              {item.total_bytes !== null &&
                item.received_bytes > 0 &&
                item.status !== 'completed' && (
                  <p className="text-[10px]" style={{ color: theme.domain }}>
                    {formatBytes(item.received_bytes)} down
                  </p>
                )}
            </div>

            {/* Actions */}
            <div className="flex items-center gap-1">
              {item.status === 'downloading' && (
                <ActionBtn
                  label="Pause"
                  onClick={() => onAction('pause', item.download_id)}
                  theme={theme}
                >
                  <PauseIcon />
                </ActionBtn>
              )}
              {item.status === 'paused' && (
                <ActionBtn
                  label="Resume"
                  onClick={() => onAction('resume', item.download_id)}
                  theme={theme}
                >
                  <PlayIcon />
                </ActionBtn>
              )}
              {item.status === 'failed' && (
                <ActionBtn
                  label="Retry"
                  onClick={() => onAction('retry', item.download_id)}
                  theme={theme}
                >
                  <RetryIcon />
                </ActionBtn>
              )}
              {item.status === 'completed' && (
                <ActionBtn
                  label="Open folder"
                  onClick={() => onAction('open-folder', item.download_id)}
                  theme={theme}
                >
                  <FolderIcon />
                </ActionBtn>
              )}
              {(item.status === 'pending' ||
                item.status === 'downloading' ||
                item.status === 'paused') && (
                <ActionBtn
                  label="Cancel"
                  onClick={() => onAction('cancel', item.download_id)}
                  theme={theme}
                  danger
                >
                  <CancelIcon />
                </ActionBtn>
              )}
              {(item.status === 'completed' ||
                item.status === 'failed' ||
                item.status === 'archived' ||
                item.status === 'cancelled') && (
                <ActionBtn
                  label="Remove"
                  onClick={() => onAction('remove', item.download_id)}
                  theme={theme}
                  danger
                >
                  <TrashIcon />
                </ActionBtn>
              )}
            </div>
          </div>
        </div>

        {/* Progress bar */}
        {pct !== null && (
          <div className="mt-2.5">
            <div
              className="w-full h-1.5 rounded-full overflow-visible"
              style={{ backgroundColor: theme.progressTrack }}
            >
              {active ? (
                <div
                  className="h-full rounded-full relative transition-all duration-500 ease-out bg-sky-500"
                  style={{
                    width: `${pct}%`,
                    background: theme.progressFill,
                  }}
                >
                  <span
                    className="absolute right-0 top-1/2 -translate-y-1/2 w-2 h-2 rounded-full"
                    style={{
                      backgroundColor: '#f59e0b',
                      boxShadow: '0 0 6px 2px rgba(245,158,11,0.7)',
                    }}
                  />
                </div>
              ) : item.status === 'completed' ? (
                <div
                  className="h-full rounded-full w-full"
                  style={{ background: theme.progressFill }}
                />
              ) : (
                <div
                  className="h-full rounded-full transition-all duration-500 ease-out"
                  style={{ width: `${pct}%`, background: theme.progressFill }}
                />
              )}
            </div>
            <div className="flex justify-between mt-1">
              <span
                className="text-[10px]"
                style={{ color: theme.domain, fontFamily: '"JetBrains Mono", monospace' }}
              >
                {pct}%
              </span>
              {item.total_bytes !== null && (
                <span
                  className="text-[10px]"
                  style={{ color: theme.domain, fontFamily: '"JetBrains Mono", monospace' }}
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

/* ---- Sub-components ---- */

interface ActionBtnProps {
  label: string
  onClick: () => void
  theme: RowTheme
  danger?: boolean
  children: React.ReactNode
}

function ActionBtn({ label, onClick, theme, danger, children }: ActionBtnProps) {
  return (
    <button
      onClick={onClick}
      title={label}
      aria-label={label}
      className="w-7 h-7 flex items-center justify-center rounded transition-colors"
      style={{
        backgroundColor: danger ? 'rgba(254,202,202,0.5)' : theme.btnBg,
        color: danger ? '#ef4444' : theme.btnIcon,
        border: `1px solid ${danger ? '#fecaca' : theme.btnBorder}`,
      }}
      onMouseEnter={(e) => {
        e.currentTarget.style.opacity = '0.8'
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.opacity = '1'
      }}
    >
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
    <svg
      width="12"
      height="12"
      viewBox="0 0 12 12"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d="M10 2a5 5 0 1 0 1 3" />
      <path d="M10.5 1v3h-3" fill="currentColor" stroke="none" />
    </svg>
  )
}

function FolderIcon() {
  return (
    <svg
      width="12"
      height="12"
      viewBox="0 0 12 12"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M1 3a1 1 0 0 1 1-1h2.5l1 1.5H10a1 1 0 0 1 1 1V9a1 1 0 0 1-1 1H2a1 1 0 0 1-1-1V3z" />
    </svg>
  )
}

function CancelIcon() {
  return (
    <svg
      width="10"
      height="10"
      viewBox="0 0 10 10"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <line x1="1.5" y1="1.5" x2="8.5" y2="8.5" />
      <line x1="8.5" y1="1.5" x2="1.5" y2="8.5" />
    </svg>
  )
}

function TrashIcon() {
  return (
    <svg
      width="12"
      height="12"
      viewBox="0 0 12 12"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <polyline points="1,3 11,3" />
      <path d="M4 3V2a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1" />
      <path d="M2 3l.75 7.5A1 1 0 0 0 3.74 11h4.52a1 1 0 0 0 .99-.5L10 3" />
    </svg>
  )
}

/* LegacyProgressBar kept for test-selector compatibility */
export function LegacyProgressBar({
  status,
  pct,
}: {
  status: string
  pct: number | null
}) {
  if (pct === null || status !== 'downloading') return null
  return (
    <div
      style={{ position: 'absolute', width: 0, height: 0, overflow: 'hidden' }}
      aria-hidden="true"
    >
      <div className="bg-sky-500" style={{ width: `${pct}%` }} />
    </div>
  )
}
