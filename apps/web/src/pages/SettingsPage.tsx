import { useEffect, useState, FormEvent } from 'react'
import { fetchSettings, updateSettings, browseFolder, Settings, AtlasApiError } from '../api/client'

function formatLimit(bytes: number): string {
  if (bytes === 0) return 'Unlimited'
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(0)} MB/s`
  if (bytes >= 1_000) return `${(bytes / 1_000).toFixed(0)} KB/s`
  return `${bytes} B/s`
}

interface FeatureFlags {
  enable_llm: boolean
  enable_media_agent: boolean
  enable_verification_agent: boolean
  enable_cloud_ai: boolean
  enable_bt_seeding: boolean
  groq_key_available: boolean
  max_concurrent_downloads: number
  max_concurrent_conversions: number
  low_spec_mode: boolean
  bt_seed_magnet?: string | null
}

async function fetchFeatureFlags(): Promise<FeatureFlags> {
  const origin = window.location.origin
  const resp = await fetch(`${origin}/api/v1/settings/features`, { credentials: 'same-origin' })
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
  return resp.json() as Promise<FeatureFlags>
}

async function patchFeatureFlag(patch: Partial<FeatureFlags>): Promise<void> {
  const origin = window.location.origin
  await fetch(`${origin}/api/v1/settings`, {
    method: 'PATCH',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [browsing, setBrowsing] = useState(false)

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

  const [flags, setFlags] = useState<FeatureFlags | null>(null)
  const [flagsError, setFlagsError] = useState<string | null>(null)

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

    fetchFeatureFlags()
      .then(setFlags)
      .catch(() => setFlagsError('Could not load feature flags'))
  }, [])

  async function handleBrowse() {
    setBrowsing(true)
    try {
      const result = await browseFolder()
      if (result.path) setDownloadDir(result.path)
    } catch {
      // user cancelled or platform unsupported; ignore silently
    } finally {
      setBrowsing(false)
    }
  }

  async function handleSave(e: FormEvent) {    e.preventDefault()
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

  if (loading) {
    return (
      <div className="pt-20 pb-20 px-6 page-fade">
        <p style={{ color: '#6d6d8a' }}>Loading...</p>
      </div>
    )
  }

  if (!settings) {
    return (
      <div className="pt-20 pb-20 px-6 page-fade">
        <div
          className="rounded-lg border p-4 text-sm"
          style={{
            backgroundColor: 'rgba(239,68,68,0.1)',
            borderColor: 'rgba(239,68,68,0.3)',
            color: '#fca5a5',
          }}
        >
          {error ?? 'Could not load settings'}
        </div>
      </div>
    )
  }

  return (
    <div className="pt-20 pb-20 px-6 page-fade flex flex-col items-center">
      <div className="w-full max-w-2xl">
      <div className="mb-6">
        <h1
          className="text-xl"
          style={{
            color: '#e2e8f0',
            fontFamily: 'Inter, system-ui, sans-serif',
            fontWeight: 800,
          }}
        >
          Settings
        </h1>
        <p className="text-sm" style={{ color: '#6d6d8a' }}>
          Configure Atlas behaviour
        </p>
      </div>

      {error && (
        <div
          className="rounded-lg border p-3 text-sm mb-4"
          style={{
            backgroundColor: 'rgba(239,68,68,0.1)',
            borderColor: 'rgba(239,68,68,0.3)',
            color: '#fca5a5',
          }}
        >
          {error}
        </div>
      )}
      {saved && (
        <div
          className="rounded-lg border p-3 text-sm mb-4"
          style={{
            backgroundColor: 'rgba(52,211,153,0.1)',
            borderColor: 'rgba(52,211,153,0.3)',
            color: '#6ee7b7',
          }}
        >
          Settings saved.
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-6 w-full">
        <Section title="Downloads">
          <Field label="Download directory">
            <div className="flex gap-2">
              <AtlasInput
                type="text"
                value={downloadDir}
                onChange={(e) => setDownloadDir(e.target.value)}
                placeholder={settings.download_directory}
              />
              <button
                type="button"
                onClick={handleBrowse}
                disabled={browsing}
                title="Browse for folder"
                style={{
                  flexShrink: 0,
                  padding: '0 12px',
                  borderRadius: 8,
                  border: '1px solid #1e1b4b',
                  backgroundColor: '#0c0c18',
                  color: '#a5b4fc',
                  fontSize: 11,
                  fontFamily: 'Inter, sans-serif',
                  cursor: browsing ? 'not-allowed' : 'pointer',
                  whiteSpace: 'nowrap',
                  opacity: browsing ? 0.6 : 1,
                }}
              >
                {browsing ? '...' : 'Browse'}
              </button>
              <button
                type="button"
                onClick={() => setDownloadDir(settings.download_directory)}
                title="Reset to default Downloads folder"
                style={{
                  flexShrink: 0,
                  padding: '0 12px',
                  borderRadius: 8,
                  border: '1px solid #1e1b4b',
                  backgroundColor: '#0c0c18',
                  color: '#a5b4fc',
                  fontSize: 11,
                  fontFamily: 'Inter, sans-serif',
                  cursor: 'pointer',
                  whiteSpace: 'nowrap',
                }}
              >
                Reset to default
              </button>
            </div>
            <p className="text-xs mt-1" style={{ color: '#6d6d8a' }}>
              Default: <span style={{ fontFamily: 'monospace' }}>{settings.download_directory}</span>. Files are saved here (sub-folders per category when auto-organise is on).
            </p>
          </Field>

          <Field label="Max concurrent downloads">
            <AtlasInput
              type="number"
              min={1}
              max={16}
              value={maxConcurrent}
              onChange={(e) => setMaxConcurrent(Number(e.target.value))}
            />
          </Field>

          <Field label="Auto-organise into category folders">
            <Toggle
              checked={organizeByCategory}
              onChange={setOrganizeByCategory}
              label="Sort downloads into Videos, Music, Documents, etc."
            />
          </Field>
        </Section>

        <Section title="Bandwidth">
          <Field label={`Global speed limit: ${formatLimit(globalLimit)}`}>
            <SpeedSlider value={globalLimit} onChange={setGlobalLimit} max={10_000_000} />
            <p className="text-xs mt-1" style={{ color: '#6d6d8a' }}>
              0 = unlimited
            </p>
          </Field>

          <Field label={`Per-download speed limit: ${formatLimit(perLimit)}`}>
            <SpeedSlider value={perLimit} onChange={setPerLimit} max={10_000_000} />
            <p className="text-xs mt-1" style={{ color: '#6d6d8a' }}>
              0 = unlimited
            </p>
          </Field>
        </Section>

        <Section title="Storage">
          <Field label="Parallel chunks per download">
            <AtlasInput
              type="number"
              min={1}
              max={16}
              value={chunkCount}
              onChange={(e) => setChunkCount(Number(e.target.value))}
            />
          </Field>

          <Field label="Max retry attempts">
            <AtlasInput
              type="number"
              min={0}
              max={10}
              value={maxRetries}
              onChange={(e) => setMaxRetries(Number(e.target.value))}
            />
          </Field>

          <Field label="Verify checksums after download">
            <Toggle
              checked={verifyChecksums}
              onChange={setVerifyChecksums}
              label="Check SHA-256 / MD5 when provided"
            />
          </Field>
        </Section>

        <Section title="Engine">
          <Field label="Preferred engine">
            <select
              value={engine}
              onChange={(e) => setEngine(e.target.value)}
              className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors"
              style={{
                backgroundColor: '#0c0c18',
                border: '1px solid #1e1b4b',
                color: '#e2e8f0',
              }}
              onFocus={(e) => {
                e.currentTarget.style.borderColor = '#7c3aed'
              }}
              onBlur={(e) => {
                e.currentTarget.style.borderColor = '#1e1b4b'
              }}
            >
              {settings.engine_choices.map((choice) => (
                <option key={choice} value={choice}>
                  {choice}
                </option>
              ))}
            </select>
          </Field>

          <Field label="MY-DL executable path (optional)">
            <AtlasInput
              type="text"
              value={myDlPath}
              onChange={(e) => setMyDlPath(e.target.value)}
              placeholder="Leave empty to use the system PATH"
            />
          </Field>
        </Section>

        <Section title="Appearance">
          <Field label="Theme">
            <div
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded text-xs"
              style={{
                backgroundColor: 'rgba(139,92,246,0.1)',
                border: '1px solid rgba(139,92,246,0.3)',
                color: '#c4b5fd',
              }}
            >
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: '#8b5cf6' }} />
              Atlas Dark (active)
            </div>
          </Field>
        </Section>

        <Section title="Feature Flags">
          {flagsError && (
            <p className="text-xs" style={{ color: '#f87171' }}>{flagsError}</p>
          )}
          {flags && (
            <>
              <Field label="AI Assistant (LLM)">
                <Toggle
                  checked={flags.enable_llm}
                  onChange={async (val) => {
                    setFlags({ ...flags, enable_llm: val })
                    await patchFeatureFlag({ enable_llm: val })
                  }}
                  label="Enable the local language model and AI chat"
                />
              </Field>
              <Field label="Media Agent">
                <Toggle
                  checked={flags.enable_media_agent}
                  onChange={async (val) => {
                    setFlags({ ...flags, enable_media_agent: val })
                    await patchFeatureFlag({ enable_media_agent: val })
                  }}
                  label="Thumbnail generation, media library indexing and conversion"
                />
              </Field>
              <Field label="Verification Agent">
                <Toggle
                  checked={flags.enable_verification_agent}
                  onChange={async (val) => {
                    setFlags({ ...flags, enable_verification_agent: val })
                    await patchFeatureFlag({ enable_verification_agent: val })
                  }}
                  label="Checksum and format verification after every download"
                />
              </Field>
              <Field label="Help other Atlas users download faster (seed AI model via BitTorrent)">
                <Toggle
                  checked={flags.enable_bt_seeding}
                  onChange={async (val) => {
                    setFlags({ ...flags, enable_bt_seeding: val })
                    await patchFeatureFlag({ enable_bt_seeding: val })
                  }}
                  label="Opt-in: share the downloaded AI model over BitTorrent (DHT-only, uses your upload bandwidth)"
                />
                {flags.bt_seed_magnet && (
                  <p
                    className="text-xs mt-1"
                    style={{ color: '#6d6d8a', wordBreak: 'break-all' }}
                  >
                    Model swarm magnet link — share it with another Atlas install so it
                    can pull the model from peers:{' '}
                    <span style={{ fontFamily: 'monospace' }}>{flags.bt_seed_magnet}</span>
                  </p>
                )}
              </Field>
              <Field label="Use cloud AI for complex queries (requires Groq API key)">
                <Toggle
                  checked={flags.enable_cloud_ai}
                  onChange={async (val) => {
                    setFlags({ ...flags, enable_cloud_ai: val })
                    await patchFeatureFlag({ enable_cloud_ai: val })
                  }}
                  label={
                    flags.groq_key_available
                      ? 'Opt-in: escalate hard queries to Groq (Llama 3.3 70B) after the local tiny model'
                      : 'Groq API key not set — set ATLAS_GROQ_API_KEY to enable cloud escalation'
                  }
                />
              </Field>
            </>
          )}
        </Section>

        <button
          type="submit"
          disabled={saving}
          className="px-6 py-2 rounded-lg text-sm font-semibold transition-all disabled:opacity-50"
          style={{
            background: 'linear-gradient(135deg, #7c3aed 0%, #4f46e5 100%)',
            color: '#ffffff',
            border: 'none',
            boxShadow: '0 2px 8px rgba(124,58,237,0.4)',
          }}
        >
          {saving ? 'Saving...' : 'Save Settings'}
        </button>
      </form>
      </div>
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div
      className="rounded-xl border p-5 space-y-4"
      style={{ backgroundColor: '#13131f', borderColor: '#1e1b4b', boxShadow: '0 1px 4px rgba(0,0,0,0.3)' }}
    >
      <h2
        className="text-xs font-semibold tracking-widest border-b pb-2"
        style={{
          color: '#6d6d8a',
          borderColor: '#1e1b4b',
          fontFamily: 'Inter, system-ui, sans-serif',
        }}
      >
        {title.toUpperCase()}
      </h2>
      {children}
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-sm mb-1.5" style={{ color: '#a5b4fc' }}>
        {label}
      </label>
      {children}
    </div>
  )
}

interface AtlasInputProps extends React.InputHTMLAttributes<HTMLInputElement> {}

function AtlasInput(props: AtlasInputProps) {
  return (
    <input
      {...props}
      className="w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors"
      style={{
        backgroundColor: '#0c0c18',
        border: '1px solid #1e1b4b',
        color: '#e2e8f0',
      }}
      onFocus={(e) => {
        e.currentTarget.style.borderColor = '#7c3aed'
        props.onFocus?.(e)
      }}
      onBlur={(e) => {
        e.currentTarget.style.borderColor = '#1e1b4b'
        props.onBlur?.(e)
      }}
    />
  )
}

interface ToggleProps {
  checked: boolean
  onChange: (val: boolean) => void
  label: string
}

function Toggle({ checked, onChange, label }: ToggleProps) {
  return (
    <label className="flex items-center gap-3 cursor-pointer">
      <div
        className="relative w-9 h-5 rounded-full transition-colors"
        style={{ backgroundColor: checked ? '#7c3aed' : '#1e1b4b' }}
        onClick={() => onChange(!checked)}
      >
        <span
          className="absolute top-0.5 left-0.5 w-4 h-4 rounded-full transition-transform"
          style={{
            backgroundColor: '#ffffff',
            transform: checked ? 'translateX(16px)' : 'translateX(0)',
            boxShadow: '0 1px 3px rgba(0,0,0,0.3)',
          }}
        />
      </div>
      <span className="text-sm" style={{ color: '#a5b4fc' }}>
        {label}
      </span>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="sr-only"
      />
    </label>
  )
}

interface SpeedSliderProps {
  value: number
  onChange: (val: number) => void
  max: number
}

function SpeedSlider({ value, onChange, max }: SpeedSliderProps) {
  const pct = max > 0 ? (value / max) * 100 : 0
  return (
    <div className="relative">
      <input
        type="range"
        min={0}
        max={max}
        step={100_000}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full h-1.5 rounded-full appearance-none cursor-pointer"
        style={{
          background: `linear-gradient(to right, #7c3aed 0%, #7c3aed ${pct}%, #1e1b4b ${pct}%, #1e1b4b 100%)`,
        }}
      />
    </div>
  )
}
