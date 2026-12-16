import { DownloadItem } from '../api/client'

interface StatusBarProps {
  downloads: DownloadItem[]
  version: string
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

export default function StatusBar({ downloads, version }: StatusBarProps) {
  const activeDownloads = downloads.filter((d) => d.status === 'downloading')
  const completedToday = downloads.filter((d) => d.status === 'completed')

  const totalSpeedBps = activeDownloads.reduce((sum, d) => sum + d.speed_bytes_per_second, 0)

  const downloadedTodayBytes = downloads
    .filter((d) => d.status === 'completed')
    .reduce((sum, d) => sum + (d.total_bytes ?? d.received_bytes), 0)

  return (
    <footer
      className="fixed bottom-0 left-[200px] right-0 h-16 flex items-center px-6 gap-0 z-20 border-t"
      style={{ backgroundColor: '#070d1a', borderColor: '#1e3a5f' }}
    >
      <Stat label="DOWNLOADING" value={String(activeDownloads.length)} sublabel="active" valueColor="#06b6d4" />
      <Divider />
      <Stat
        label="TOTAL SPEED"
        value={formatSpeed(totalSpeedBps)}
        sublabel={speedUnit(totalSpeedBps)}
        valueColor="#f59e0b"
      />
      <Divider />
      <Stat label="DOWNLOADED TODAY" value={formatGB(downloadedTodayBytes)} sublabel="GB" valueColor="#f1f5f9" />
      <Divider />
      <Stat label="COMPLETED TODAY" value={String(completedToday.length)} sublabel="files" valueColor="#10b981" />

      <div className="flex-1" />

      <span
        className="text-[10px]"
        style={{ color: '#334155', fontFamily: '"JetBrains Mono", monospace' }}
      >
        v{version}
      </span>
    </footer>
  )
}

function Stat({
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
    <div className="flex flex-col items-start px-5 py-2">
      <span className="text-[9px] font-semibold tracking-widest" style={{ color: '#475569' }}>
        {label}
      </span>
      <div className="flex items-baseline gap-1">
        <span
          className="text-lg font-bold leading-none"
          style={{ color: valueColor, fontFamily: '"JetBrains Mono", monospace' }}
        >
          {value}
        </span>
        <span className="text-[10px]" style={{ color: '#475569' }}>{sublabel}</span>
      </div>
    </div>
  )
}

function Divider() {
  return (
    <div className="self-stretch w-px my-3" style={{ backgroundColor: '#1e3a5f' }} />
  )
}
