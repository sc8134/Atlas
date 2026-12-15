import { useEffect, useState, FormEvent } from 'react'
import { fetchSettings, updateSettings, Settings, AtlasApiError } from '../api/client'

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

  useEffect(() => {
    fetchSettings()
      .then((s) => {
        setSettings(s)
        setDownloadDir(s.download_directory)
        setMaxConcurrent(s.max_concurrent_downloads)
        setEngine(s.preferred_engine)
        setMyDlPath(s.my_dl_executable ?? '')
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

      <form onSubmit={handleSave} className="space-y-4">
        <Field label="Download directory">
          <input
            type="text"
            value={downloadDir}
            onChange={(e) => setDownloadDir(e.target.value)}
            className={inputClass}
          />
        </Field>

        <Field label="Max concurrent downloads">
          <input
            type="number"
            min={1}
            max={8}
            value={maxConcurrent}
            onChange={(e) => setMaxConcurrent(Number(e.target.value))}
            className={inputClass}
          />
        </Field>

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

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-sm text-slate-300 mb-1">{label}</label>
      {children}
    </div>
  )
}
