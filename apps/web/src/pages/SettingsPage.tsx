import { useEffect, useState, FormEvent } from 'react'
import { fetchSettings, updateSettings, Settings, AtlasApiError } from '../api/client'

function formatLimit(bytes: number): string {
  if (bytes === 0) return 'Unlimited'
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(0)} MB/s`
  if (bytes >= 1_000) return `${(bytes / 1_000).toFixed(0)} KB/s`
  return `${bytes} B/s`
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)

  const [downloadDir, setDownloadDir] = useState('')
  const [maxConcurrent, setMaxConcurrent] = useState(3)
  const [engine, setEngine] = useState('')
  const [myDlPath, setMyDlPath] = useState('')
  const [globalLimit, setGlobalLimit] = useState(0)
  const [perLimit, setPerLimit] = useState(0)
  const [maxRetries, setMaxRetries] = useState(3)
  const [chunkCount, setChunkCount] = useState(4)
  const [organizeByCategory, setOrganizeByCategory] = useState(true)
  const [verifyChecksums, setVerifyChecksums] = useState(false)

  useEffect(() => {
    fetchSettings()
      .then((s) => {
        setSettings(s)
        setDownloadDir(s.download_directory)
        setMaxConcurrent(s.max_concurrent_downloads)
        setEngine(s.preferred_engine)
        setMyDlPath(s.my_dl_executable ?? '')
        setGlobalLimit(s.global_speed_limit_bytes)
        setPerLimit(s.per_download_speed_limit_bytes)
        setMaxRetries(s.max_retries)
        setChunkCount(s.chunk_count)
        setOrganizeByCategory(s.organize_by_category)
        setVerifyChecksums(s.verify_checksums)
        setLoading(false)
      })
      .catch((err) => {
        setError(err instanceof AtlasApiError ? err.message : 'Failed to load settings')
        setLoading(false)
      })
  }, [])

  async function handleSave(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    setSaved(false)
    try {
      const updated = await updateSettings({
        download_directory: downloadDir || undefined,
        max_concurrent_downloads: maxConcurrent,
        preferred_engine: engine || undefined,
        my_dl_executable: myDlPath || null,
        global_speed_limit_bytes: globalLimit,
        per_download_speed_limit_bytes: perLimit,
        max_retries: maxRetries,
        chunk_count: chunkCount,
        organize_by_category: organizeByCategory,
        verify_checksums: verifyChecksums,
      })
      setSettings(updated)
      setSaved(true)
      setTimeout(() => setSaved(false), 3000)
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Failed to save settings')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <p className="text-slate-400">Loading...</p>

  if (!settings) {
    return (
      <div className="rounded-lg bg-red-900/40 border border-red-700 p-4 text-red-300">
        {error ?? 'Could not load settings'}
      </div>
    )
  }

  return (
    <div className="space-y-6 max-w-lg">
      <h1 className="text-2xl font-semibold">Settings</h1>

      {error && (
        <div className="rounded-lg bg-red-900/40 border border-red-700 p-3 text-red-300 text-sm">
          {error}
        </div>
      )}
      {saved && (
        <div className="rounded-lg bg-green-900/40 border border-green-700 p-3 text-green-300 text-sm">
          Settings saved.
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-5">
        <Section title="Storage">
          <Field label="Download directory">
            <input
              type="text"
              value={downloadDir}
              onChange={(e) => setDownloadDir(e.target.value)}
              className={inputClass}
            />
          </Field>

          <Field label="Organise into category folders">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={organizeByCategory}
                onChange={(e) => setOrganizeByCategory(e.target.checked)}
                className="rounded"
              />
              <span className="text-sm text-slate-300">
                Sort downloads into Videos, Music, Documents, etc.
              </span>
            </label>
          </Field>
        </Section>

        <Section title="Queue">
          <Field label="Max concurrent downloads">
            <input
              type="number"
              min={1}
              max={16}
              value={maxConcurrent}
              onChange={(e) => setMaxConcurrent(Number(e.target.value))}
              className={inputClass}
            />
          </Field>

          <Field label="Parallel chunks per download">
            <input
              type="number"
              min={1}
              max={16}
              value={chunkCount}
              onChange={(e) => setChunkCount(Number(e.target.value))}
              className={inputClass}
            />
          </Field>

          <Field label="Max retry attempts on failure">
            <input
              type="number"
              min={0}
              max={10}
              value={maxRetries}
              onChange={(e) => setMaxRetries(Number(e.target.value))}
              className={inputClass}
            />
          </Field>
        </Section>

        <Section title="Bandwidth">
          <Field label={`Global speed limit: ${formatLimit(globalLimit)}`}>
            <input
              type="range"
              min={0}
              max={10_000_000}
              step={100_000}
              value={globalLimit}
              onChange={(e) => setGlobalLimit(Number(e.target.value))}
              className="w-full accent-sky-500"
            />
            <p className="text-xs text-slate-500 mt-1">0 = unlimited</p>
          </Field>

          <Field label={`Per-download speed limit: ${formatLimit(perLimit)}`}>
            <input
              type="range"
              min={0}
              max={10_000_000}
              step={100_000}
              value={perLimit}
              onChange={(e) => setPerLimit(Number(e.target.value))}
              className="w-full accent-sky-500"
            />
            <p className="text-xs text-slate-500 mt-1">0 = unlimited</p>
          </Field>
        </Section>

        <Section title="Engine">
          <Field label="Preferred engine">
            <select
              value={engine}
              onChange={(e) => setEngine(e.target.value)}
              className={inputClass}
            >
              {settings.engine_choices.map((choice) => (
                <option key={choice} value={choice}>
                  {choice}
                </option>
              ))}
            </select>
          </Field>

          <Field label="MY-DL executable path (optional)">
            <input
              type="text"
              value={myDlPath}
              onChange={(e) => setMyDlPath(e.target.value)}
              placeholder="Leave empty to use the system PATH"
              className={inputClass}
            />
          </Field>
        </Section>

        <Section title="Verification">
          <Field label="Verify checksums after download">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={verifyChecksums}
                onChange={(e) => setVerifyChecksums(e.target.checked)}
                className="rounded"
              />
              <span className="text-sm text-slate-300">
                Check SHA-256 / MD5 when provided
              </span>
            </label>
          </Field>
        </Section>

        <button
          type="submit"
          disabled={saving}
          className="rounded-md bg-sky-600 hover:bg-sky-500 disabled:opacity-50 px-4 py-2 text-sm font-medium text-white transition-colors"
        >
          {saving ? 'Saving...' : 'Save'}
        </button>
      </form>
    </div>
  )
}

const inputClass =
  'w-full rounded-md bg-slate-800 border border-slate-600 px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-sky-500'

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-3">
      <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider border-b border-slate-700 pb-1">
        {title}
      </h2>
      {children}
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-sm text-slate-300 mb-1">{label}</label>
      {children}
    </div>
  )
}
