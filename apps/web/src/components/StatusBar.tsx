import { DownloadItem } from '../api/client'

interface StatusBarProps {
  downloads: DownloadItem[]
  version: string
  llmReady?: boolean
}

function formatSpeed(bps: number): string {
  if (bps >= 1_000_000) return `${(bps / 1_000_000).toFixed(1)}`
  if (bps >= 1_000) return `${(bps / 1_000).toFixed(1)}`
  return bps.toFixed(0)
}

function speedUnit(bps: number): string {
  if (bps >= 1_000_000) return 'MB/s'
  if (bps >= 1_000) return 'KB/s'
  return 'B/s'
}

function formatGB(bytes: number): string {
  return (bytes / 1_073_741_824).toFixed(2)
}

const LABEL_STYLE: React.CSSProperties = {
  color: '#94a3b8',
  fontFamily: 'monospace',
  fontSize: 9,
  letterSpacing: '1.5px',
  fontWeight: 600,
  textTransform: 'uppercase' as const,
}

const VALUE_STYLE_BASE: React.CSSProperties = {
  fontFamily: '"JetBrains Mono", monospace',
  fontWeight: 700,
  fontSize: 15,
  lineHeight: 1,
}

export default function StatusBar({ downloads, version, llmReady = false }: StatusBarProps) {
  const activeDownloads = downloads.filter((d) => d.status === 'downloading')
  const completedToday = downloads.filter((d) => d.status === 'completed')
  const totalSpeedBps = activeDownloads.reduce((sum, d) => sum + d.speed_bytes_per_second, 0)
  const downloadedTodayBytes = downloads
    .filter((d) => d.status === 'completed')
    .reduce((sum, d) => sum + (d.total_bytes ?? d.received_bytes), 0)

  return (
    <footer
      className="fixed right-0 z-20 flex items-center border-t"
      style={{
        left: 280,
        bottom: 0,
        height: 60,
        backgroundColor: '#ffffff',
        borderColor: '#e2e8f0',
        paddingLeft: 24,
        paddingRight: 24,
      }}
    >
      <StatCell
        label="DOWNLOADING"
        value={String(activeDownloads.length)}
        sublabel="active"
        valueColor="#b45309"
      />
      <Divider />
      <StatCell
        label="TOTAL SPEED"
        value={formatSpeed(totalSpeedBps)}
        sublabel={speedUnit(totalSpeedBps)}
        valueColor="#b45309"
      />
      <Divider />
      <StatCell
        label="TRANSFERRED"
        value={formatGB(downloadedTodayBytes)}
        sublabel="GB"
        valueColor="#0f172a"
      />
      <Divider />
      <StatCell
        label="COMPLETED"
        value={String(completedToday.length)}
        sublabel="files"
        valueColor="#166534"
      />
      <Divider />

      {/* AI dot — reflects real LLM status when available */}
      <div className="flex items-center gap-1.5 px-4">
        <span
          className="w-1.5 h-1.5 rounded-full shrink-0"
          style={{
            backgroundColor: llmReady ? '#10b981' : '#f59e0b',
            animation: llmReady ? 'statusPulse 2s ease-in-out infinite' : undefined,
          }}
        />
        <span style={{ ...LABEL_STYLE, letterSpacing: '0.5px', fontSize: 10 }}>AI</span>
      </div>

      <div className="flex-1" />

      {/* Build badge */}
      <div
        className="flex items-center gap-2 px-3 py-1 rounded"
        style={{
          backgroundColor: '#f8fafc',
          border: '1px solid #e2e8f0',
        }}
      >
        <span style={{ ...LABEL_STYLE, letterSpacing: '0.5px', fontSize: 10, color: '#b45309' }}>
            Phase 5 Atlas 1.0
          </span>
      </div>

      <span
        className="ml-3 text-[10px]"
        style={{ color: '#94a3b8', fontFamily: '"JetBrains Mono", monospace' }}
      >
        v{version}
      </span>
    </footer>
  )
}

function StatCell({
  label,
  value,
  sublabel,
  valueColor,
}: {
  label: string
  value: string
  sublabel: string
  valueColor: string
}) {
  return (
    <div className="flex flex-col items-start px-4 py-2">
      <span style={LABEL_STYLE}>{label}</span>
      <div className="flex items-baseline gap-1 mt-0.5">
        <span style={{ ...VALUE_STYLE_BASE, color: valueColor }}>{value}</span>
        <span style={{ color: '#94a3b8', fontSize: 10 }}>{sublabel}</span>
      </div>
    </div>
  )
}

function Divider() {
  return (
    <div
      className="self-stretch w-px my-3"
      style={{ backgroundColor: '#e2e8f0' }}
    />
  )
}
