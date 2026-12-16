import { useEffect, useState } from 'react'
import { fetchHealth, listEngines, ServiceHealth, EngineStatus, AtlasApiError } from '../api/client'

function formatUptime(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  if (h > 0) return `${h}h ${m}m ${s}s`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
}

async function refreshEngines(): Promise<EngineStatus[]> {
  const url = `${window.location.origin}/api/v1/engines/refresh`
  const res = await fetch(url, { credentials: 'same-origin' })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  const data = (await res.json()) as { engines: EngineStatus[] }
  return data.engines
}

export default function StatusPage() {
  const [health, setHealth] = useState<ServiceHealth | null>(null)
  const [engines, setEngines] = useState<EngineStatus[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    fetchHealth()
      .then((h) => {
        if (!cancelled) {
          setHealth(h)
          setLoading(false)
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof AtlasApiError ? err.message : 'Failed to load status')
          setLoading(false)
        }
      })

    try {
      listEngines()
        .then((engs) => {
          if (!cancelled) setEngines(engs)
        })
        .catch(() => {})
    } catch {
      // Not available in all environments
    }

    return () => { cancelled = true }
  }, [])

  async function handleRefreshEngines() {
    setRefreshing(true)
    setRefreshMsg(null)
    try {
      const updated = await refreshEngines()
      setEngines(updated)
      setRefreshMsg('Engines refreshed.')
    } catch {
      setRefreshMsg('Refresh failed.')
    } finally {
      setRefreshing(false)
      setTimeout(() => setRefreshMsg(null), 3000)
    }
  }

  if (loading) {
    return (
      <div className="pt-20 pb-20 px-6 page-fade">
        <p style={{ color: '#475569' }}>Loading...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="pt-20 pb-20 px-6 page-fade">
        <div
          className="rounded-lg border p-4 text-sm"
          style={{ backgroundColor: 'rgba(239,68,68,0.1)', borderColor: '#ef4444', color: '#ef4444' }}
        >
          {error}
        </div>
      </div>
    )
  }

  if (!health) return null

  const activity = [
    { id: '1', message: `Service started (${health.service} v${health.version})`, time: 'on boot' },
    { id: '2', message: 'API listening on loopback port', time: 'on boot' },
  ]

  return (
    <div className="pt-20 pb-20 px-6 page-fade">
      <div className="mb-6">
        <h1 className="text-xl font-bold" style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif' }}>
          Service Status
        </h1>
        <p className="text-sm" style={{ color: '#475569' }}>System health and engine availability</p>
      </div>

      {/* Service health card */}
      <div className="rounded-xl border p-5 mb-6" style={{ background: 'linear-gradient(135deg, #141e33 0%, #0f172a 100%)', borderColor: '#1e3a5f' }}>
        <div className="flex items-center gap-2 mb-4">
          <span
            className="w-2 h-2 rounded-full status-pulse-active"
            style={{ backgroundColor: health.status === 'ok' ? '#10b981' : '#ef4444' }}
          />
          <h2 className="text-sm font-semibold" style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif' }}>
            Atlas Service
          </h2>
        </div>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <InfoCell label="Status" value={health.status} accent={health.status === 'ok' ? 'green' : 'red'} />
          <InfoCell label="Service" value={health.service} />
          <InfoCell label="Version" value={health.version} />
          <InfoCell label="Uptime" value={formatUptime(health.uptime_seconds)} />
        </div>
      </div>

      {/* Engine cards */}
      {engines.length > 0 && (
        <div className="mb-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-semibold tracking-widest" style={{ color: '#475569' }}>
              ENGINES
            </h2>
            <button
              onClick={handleRefreshEngines}
              disabled={refreshing}
              className="text-xs px-2.5 py-1 rounded border transition-colors"
              style={{
                borderColor: '#1e3a5f',
                color: refreshing ? '#334155' : '#94a3b8',
                backgroundColor: '#0d1f3c',
              }}
            >
              {refreshing ? 'Refreshing...' : 'Refresh Engines'}
            </button>
          </div>
          {refreshMsg && (
            <p className="text-xs mb-2" style={{ color: '#10b981' }}>{refreshMsg}</p>
          )}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {engines.map((eng) => (
              <EngineCard key={eng.name} engine={eng} />
            ))}
          </div>
        </div>
      )}

      {/* Recent activity */}
      <div>
        <h2 className="text-xs font-semibold tracking-widest mb-3" style={{ color: '#475569' }}>
          RECENT ACTIVITY
        </h2>
        <div className="rounded-xl border divide-y" style={{ borderColor: '#1e3a5f' }}>
          {activity.map((item) => (
            <div key={item.id} className="flex items-center gap-3 px-4 py-3">
              <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: '#06b6d4' }} />
              <span className="text-sm flex-1" style={{ color: '#94a3b8' }}>{item.message}</span>
              <span className="text-xs" style={{ color: '#334155' }}>{item.time}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

interface InfoCellProps {
  label: string
  value: string
  accent?: 'green' | 'red'
}

function InfoCell({ label, value, accent }: InfoCellProps) {
  const valueColor = accent === 'green' ? '#10b981' : accent === 'red' ? '#ef4444' : '#f1f5f9'
  return (
    <div>
      <p className="text-[9px] font-semibold tracking-widest mb-0.5" style={{ color: '#475569' }}>
        {label.toUpperCase()}
      </p>
      <p className="text-base font-semibold" style={{ color: valueColor, fontFamily: '"JetBrains Mono", monospace' }}>
        {value}
      </p>
    </div>
  )
}

interface EngineCardExtended extends EngineStatus {
  install_tip?: string | null
}

function EngineCard({ engine }: { engine: EngineCardExtended }) {
  const [showTip, setShowTip] = useState(false)

  return (
    <div
      className="rounded-xl border p-4 relative"
      style={{ background: 'linear-gradient(135deg, #111827 0%, #0f1829 100%)', borderColor: '#1e3a5f' }}
    >
      <div className="flex items-center gap-2 mb-2">
        {/* Green dot for available, amber warning dot for unavailable */}
        <span
          className="w-2 h-2 rounded-full shrink-0"
          style={{ backgroundColor: engine.available ? '#10b981' : '#f59e0b' }}
        />
        <span className="text-sm font-semibold" style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif' }}>
          {engine.name}
        </span>
        <span
          className="ml-auto text-[10px] font-medium px-1.5 py-0.5 rounded"
          style={{
            backgroundColor: engine.available ? 'rgba(16,185,129,0.15)' : 'rgba(245,158,11,0.15)',
            color: engine.available ? '#10b981' : '#f59e0b',
          }}
        >
          {engine.available ? 'Online' : 'Offline'}
        </span>
        {/* Info button when engine is offline and has install tip */}
        {!engine.available && engine.install_tip && (
          <button
            className="ml-1 w-4 h-4 rounded-full text-[9px] flex items-center justify-center shrink-0"
            style={{ backgroundColor: '#1e3a5f', color: '#94a3b8', fontWeight: 700 }}
            onClick={() => setShowTip((v) => !v)}
            aria-label={`Install tip for ${engine.name}`}
            title={engine.install_tip}
          >
            ?
          </button>
        )}
      </div>

      {/* Install tip tooltip */}
      {!engine.available && engine.install_tip && showTip && (
        <div
          className="text-xs mt-1 px-2 py-1.5 rounded border"
          style={{ backgroundColor: '#0d1f3c', borderColor: '#f59e0b44', color: '#94a3b8' }}
        >
          {engine.install_tip}
        </div>
      )}

      {engine.capabilities.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-2">
          {engine.capabilities.map((cap) => (
            <span
              key={cap}
              className="text-[9px] px-1.5 py-0.5 rounded"
              style={{ backgroundColor: '#0d1f3c', color: '#475569' }}
            >
              {cap}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
