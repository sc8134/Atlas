import { useEffect, useState, FormEvent, useCallback } from 'react'
import {
  listDownloads,
  createDownload,
  pauseDownload,
  resumeDownload,
  cancelDownload,
  retryDownload,
  DownloadItem,
  DownloadPriority,
  AtlasApiError,
} from '../api/client'

const POLL_INTERVAL_MS = 1500

function formatBytes(bytes: number): string {
  if (bytes >= 1_000_000_000) return `${(bytes / 1_000_000_000).toFixed(1)} GB`
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`
  if (bytes >= 1_000) return `${(bytes / 1_000).toFixed(1)} KB`
  return `${bytes} B`
}

function formatSpeed(bytesPerSec: number): string {
  if (bytesPerSec <= 0) return ''
  return `${formatBytes(bytesPerSec)}/s`
}

function formatEta(seconds: number | null): string {
  if (seconds === null || seconds <= 0) return ''
  if (seconds < 60) return `${Math.round(seconds)}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`
}

function progressPercent(item: DownloadItem): number | null {
  if (item.total_bytes === null || item.total_bytes === 0) return null
  return Math.min(100, Math.round((item.received_bytes / item.total_bytes) * 100))
}

function statusBadgeClass(status: string): string {
  const map: Record<string, string> = {
    pending: 'bg-slate-700 text-slate-200',
    analyzing: 'bg-purple-800 text-purple-100',
    downloading: 'bg-sky-700 text-sky-100',
    paused: 'bg-yellow-800 text-yellow-100',
    completed: 'bg-green-800 text-green-100',
    failed: 'bg-red-800 text-red-100',
    archived: 'bg-slate-600 text-slate-300',
  }
  return map[status] ?? 'bg-slate-700 text-slate-200'
}

function priorityBadgeClass(priority: string): string {
  const map: Record<string, string> = {
    critical: 'bg-red-900 text-red-200',
    high: 'bg-orange-900 text-orange-200',
    normal: 'bg-slate-700 text-slate-300',
    low: 'bg-slate-800 text-slate-400',
  }
  return map[priority] ?? 'bg-slate-700 text-slate-300'
}

const PRIORITY_OPTIONS: { value: DownloadPriority; label: string }[] = [
  { value: 'critical', label: 'Critical' },
  { value: 'high', label: 'High' },
  { value: 'normal', label: 'Normal' },
  { value: 'low', label: 'Low' },
]

const FORMAT_OPTIONS = [
  { value: '', label: 'Default (best)' },
  { value: 'best', label: 'Best quality' },
  { value: 'audio-only', label: 'Audio only (MP3)' },
  { value: '1080p', label: '1080p' },
  { value: '720p', label: '720p' },
  { value: '480p', label: '480p' },
  { value: '360p', label: '360p' },
]

function isActiveStatus(status: string): boolean {
  return status === 'downloading' || status === 'pending' || status === 'analyzing'
}

export default function DownloadsPage() {
  const [downloads, setDownloads] = useState<DownloadItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [addUrl, setAddUrl] = useState('')
  const [addPriority, setAddPriority] = useState<DownloadPriority>('normal')
  const [addFormat, setAddFormat] = useState('')
  const [adding, setAdding] = useState(false)
  const [addError, setAddError] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<string>('')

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
    load()
  }, [load])

  useEffect(() => {
    const hasActive = downloads.some((d) => isActiveStatus(d.status))
    if (!hasActive) return
    const timer = setInterval(load, POLL_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [downloads, load])

  async function handleAdd(e: FormEvent) {
    e.preventDefault()
    if (!addUrl.trim()) return
    setAdding(true)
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
    } finally {
      setAdding(false)
    }
  }

  async function handleAction(
    action: 'pause' | 'resume' | 'cancel' | 'retry',
    id: string,
  ) {
    try {
      let updated: DownloadItem
      if (action === 'pause') updated = await pauseDownload(id)
      else if (action === 'resume') updated = await resumeDownload(id)
      else if (action === 'cancel') updated = await cancelDownload(id)
      else updated = await retryDownload(id)
      setDownloads((prev) => prev.map((d) => (d.download_id === id ? updated : d)))
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Action failed')
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Downloads</h1>

      <form onSubmit={handleAdd} className="space-y-3">
        <div className="flex gap-3">
          <input
            type="url"
            value={addUrl}
            onChange={(e) => setAddUrl(e.target.value)}
            placeholder="https://example.com/file.zip or YouTube URL"
            className="flex-1 rounded-md bg-slate-800 border border-slate-600 px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-sky-500"
            required
          />
          <button
            type="submit"
            disabled={adding}
            className="rounded-md bg-sky-600 hover:bg-sky-500 disabled:opacity-50 px-4 py-2 text-sm font-medium text-white transition-colors shrink-0"
          >
            {adding ? 'Adding...' : 'Add'}
          </button>
        </div>
        <div className="flex gap-3">
          <div className="flex-1">
            <label className="block text-xs text-slate-400 mb-1">Priority</label>
            <select
              value={addPriority}
              onChange={(e) => setAddPriority(e.target.value as DownloadPriority)}
              className="w-full rounded-md bg-slate-800 border border-slate-600 px-3 py-1.5 text-sm text-white focus:outline-none focus:border-sky-500"
            >
              {PRIORITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1">
            <label className="block text-xs text-slate-400 mb-1">
              Format (for media URLs)
            </label>
            <select
              value={addFormat}
              onChange={(e) => setAddFormat(e.target.value)}
              className="w-full rounded-md bg-slate-800 border border-slate-600 px-3 py-1.5 text-sm text-white focus:outline-none focus:border-sky-500"
            >
              {FORMAT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </form>

      {addError && (
        <div className="rounded-lg bg-red-900/40 border border-red-700 p-3 text-red-300 text-sm">
          {addError}
        </div>
      )}

      <div className="flex items-center gap-3">
        <label className="text-sm text-slate-400">Filter:</label>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-md bg-slate-800 border border-slate-600 px-3 py-1 text-sm text-white focus:outline-none focus:border-sky-500"
        >
          <option value="">All</option>
          <option value="pending">Pending</option>
          <option value="downloading">Downloading</option>
          <option value="paused">Paused</option>
          <option value="completed">Completed</option>
          <option value="failed">Failed</option>
        </select>
        <button
          onClick={load}
          className="ml-auto rounded px-3 py-1 text-xs bg-slate-700 hover:bg-slate-600 text-slate-200 transition-colors"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg bg-red-900/40 border border-red-700 p-3 text-red-300 text-sm">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-slate-400">Loading...</p>
      ) : downloads.length === 0 ? (
        <p className="text-slate-500">No downloads{statusFilter ? ` with status "${statusFilter}"` : ''} yet.</p>
      ) : (
        <ul className="space-y-3">
          {downloads.map((item) => (
            <DownloadCard
              key={item.download_id}
              item={item}
              onAction={handleAction}
            />
          ))}
        </ul>
      )}
    </div>
  )
}

function DownloadCard({
  item,
  onAction,
}: {
  item: DownloadItem
  onAction: (action: 'pause' | 'resume' | 'cancel' | 'retry', id: string) => void
}) {
  const pct = progressPercent(item)

  return (
    <li className="rounded-lg bg-slate-800 border border-slate-700 p-4 space-y-2">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <p className="font-medium text-sm truncate">{item.filename}</p>
          <p className="text-xs text-slate-400 truncate mt-0.5">{item.url}</p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 mt-1 text-xs text-slate-500">
            <span>
              {formatBytes(item.received_bytes)}
              {item.total_bytes !== null && ` / ${formatBytes(item.total_bytes)}`}
            </span>
            {item.speed_bytes_per_second > 0 && (
              <span className="text-sky-400">{formatSpeed(item.speed_bytes_per_second)}</span>
            )}
            {item.eta_seconds !== null && item.eta_seconds > 0 && (
              <span>ETA {formatEta(item.eta_seconds)}</span>
            )}
            {item.engine_name && (
              <span className="text-slate-600">via {item.engine_name}</span>
            )}
            {item.format_option && (
              <span className="text-slate-600">{item.format_option}</span>
            )}
          </div>
          {item.error && (
            <p className="text-xs text-red-400 mt-1 truncate" title={item.error}>
              {item.error}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0 flex-wrap justify-end">
          <span
            className={`rounded px-2 py-0.5 text-xs font-medium ${priorityBadgeClass(item.priority)}`}
          >
            {item.priority}
          </span>
          <span
            className={`rounded px-2 py-0.5 text-xs font-medium ${statusBadgeClass(item.status)}`}
          >
            {item.status}
          </span>
          {item.status === 'downloading' && (
            <ActionButton onClick={() => onAction('pause', item.download_id)}>
              Pause
            </ActionButton>
          )}
          {item.status === 'paused' && (
            <ActionButton onClick={() => onAction('resume', item.download_id)}>
              Resume
            </ActionButton>
          )}
          {item.status === 'failed' && (
            <ActionButton onClick={() => onAction('retry', item.download_id)}>
              Retry
            </ActionButton>
          )}
          {(item.status === 'pending' ||
            item.status === 'downloading' ||
            item.status === 'paused') && (
            <ActionButton
              onClick={() => onAction('cancel', item.download_id)}
              className="bg-red-900/50 hover:bg-red-800 text-red-200"
            >
              Cancel
            </ActionButton>
          )}
        </div>
      </div>

      {pct !== null && item.status === 'downloading' && (
        <div className="w-full bg-slate-700 rounded-full h-1.5">
          <div
            className="bg-sky-500 h-1.5 rounded-full transition-all duration-300"
            style={{ width: `${pct}%` }}
          />
        </div>
      )}
      {pct !== null && item.status === 'completed' && (
        <div className="w-full bg-green-900/50 rounded-full h-1.5">
          <div className="bg-green-500 h-1.5 rounded-full w-full" />
        </div>
      )}
    </li>
  )
}

function ActionButton({
  onClick,
  children,
  className,
}: {
  onClick: () => void
  children: React.ReactNode
  className?: string
}) {
  return (
    <button
      onClick={onClick}
      className={`rounded px-2 py-0.5 text-xs transition-colors ${
        className ?? 'bg-slate-700 hover:bg-slate-600 text-slate-200'
      }`}
    >
      {children}
    </button>
  )
}
