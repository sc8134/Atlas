import { useEffect, useState, FormEvent } from 'react'
import {
  listDownloads,
  createDownload,
  pauseDownload,
  resumeDownload,
  retryDownload,
  DownloadItem,
  AtlasApiError,
} from '../api/client'

function formatBytes(bytes: number, total: number | null): string {
  const fmt = (n: number) => {
    if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(1)} GB`
    if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)} MB`
    if (n >= 1_000) return `${(n / 1_000).toFixed(1)} KB`
    return `${n} B`
  }
  if (total === null) return fmt(bytes)
  return `${fmt(bytes)} / ${fmt(total)}`
}

function statusBadge(status: string): string {
  const map: Record<string, string> = {
    pending: 'bg-slate-700 text-slate-200',
    downloading: 'bg-sky-700 text-sky-100',
    paused: 'bg-yellow-800 text-yellow-100',
    completed: 'bg-green-800 text-green-100',
    failed: 'bg-red-800 text-red-100',
  }
  return map[status] ?? 'bg-slate-700 text-slate-200'
}

export default function DownloadsPage() {
  const [downloads, setDownloads] = useState<DownloadItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [addUrl, setAddUrl] = useState('')
  const [adding, setAdding] = useState(false)
  const [addError, setAddError] = useState<string | null>(null)

  function load() {
    listDownloads()
      .then((items) => {
        setDownloads(items)
        setLoading(false)
      })
      .catch((err) => {
        setError(err instanceof AtlasApiError ? err.message : 'Failed to load downloads')
        setLoading(false)
      })
  }

  useEffect(() => {
    load()
  }, [])

  async function handleAdd(e: FormEvent) {
    e.preventDefault()
    if (!addUrl.trim()) return
    setAdding(true)
    setAddError(null)
    try {
      const item = await createDownload(addUrl.trim())
      setDownloads((prev) => [item, ...prev])
      setAddUrl('')
    } catch (err) {
      setAddError(err instanceof AtlasApiError ? err.message : 'Failed to add download')
    } finally {
      setAdding(false)
    }
  }

  async function handleAction(action: 'pause' | 'resume' | 'retry', id: string) {
    try {
      let updated: DownloadItem
      if (action === 'pause') updated = await pauseDownload(id)
      else if (action === 'resume') updated = await resumeDownload(id)
      else updated = await retryDownload(id)
      setDownloads((prev) => prev.map((d) => (d.download_id === id ? updated : d)))
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Action failed')
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Downloads</h1>

      <form onSubmit={handleAdd} className="flex gap-3">
        <input
          type="url"
          value={addUrl}
          onChange={(e) => setAddUrl(e.target.value)}
          placeholder="https://example.com/file.zip"
          className="flex-1 rounded-md bg-slate-800 border border-slate-600 px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-sky-500"
          required
        />
        <button
          type="submit"
          disabled={adding}
          className="rounded-md bg-sky-600 hover:bg-sky-500 disabled:opacity-50 px-4 py-2 text-sm font-medium text-white transition-colors"
        >
          {adding ? 'Adding...' : 'Add'}
        </button>
      </form>

      {addError && (
        <div className="rounded-lg bg-red-900/40 border border-red-700 p-3 text-red-300 text-sm">
          {addError}
        </div>
      )}

      {error && (
        <div className="rounded-lg bg-red-900/40 border border-red-700 p-3 text-red-300 text-sm">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-slate-400">Loading...</p>
      ) : downloads.length === 0 ? (
        <p className="text-slate-500">No downloads yet.</p>
      ) : (
        <ul className="space-y-3">
          {downloads.map((item) => (
            <li
              key={item.download_id}
              className="rounded-lg bg-slate-800 border border-slate-700 p-4"
            >
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-sm truncate">{item.filename}</p>
                  <p className="text-xs text-slate-400 truncate mt-0.5">{item.url}</p>
                  <p className="text-xs text-slate-500 mt-1">
                    {formatBytes(item.received_bytes, item.total_bytes)}
                    {item.engine_name && (
                      <span className="ml-2 text-slate-600">via {item.engine_name}</span>
                    )}
                  </p>
                  {item.error && (
                    <p className="text-xs text-red-400 mt-1">{item.error}</p>
                  )}
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span
                    className={`rounded px-2 py-0.5 text-xs font-medium ${statusBadge(item.status)}`}
                  >
                    {item.status}
                  </span>
                  {item.status === 'downloading' && (
                    <ActionButton onClick={() => handleAction('pause', item.download_id)}>
                      Pause
                    </ActionButton>
                  )}
                  {item.status === 'paused' && (
                    <ActionButton onClick={() => handleAction('resume', item.download_id)}>
                      Resume
                    </ActionButton>
                  )}
                  {item.status === 'failed' && (
                    <ActionButton onClick={() => handleAction('retry', item.download_id)}>
                      Retry
                    </ActionButton>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function ActionButton({
  onClick,
  children,
}: {
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      onClick={onClick}
      className="rounded px-2 py-0.5 text-xs bg-slate-700 hover:bg-slate-600 text-slate-200 transition-colors"
    >
      {children}
    </button>
  )
}
