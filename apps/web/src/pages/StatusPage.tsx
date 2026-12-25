import { useEffect, useState, useCallback } from 'react'
import {
  fetchHealth,
  listEngines,
  listAgents,
  getBusStats,
  restartAgent,
  ServiceHealth,
  EngineStatus,
  AgentHealthInfo,
  BusStats,
  AtlasApiError,
} from '../api/client'
import TaskProgressOverlay from '../components/TaskProgressOverlay'

async function triggerDiagnosticsExport(): Promise<void> {
  const url = `${window.location.origin}/api/v1/diagnostics/export`
  const res = await fetch(url, { credentials: 'same-origin' })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  const blob = await res.blob()
  const objectUrl = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = objectUrl
  anchor.download = 'atlas-diagnostics.json'
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(objectUrl)
}

const REFRESH_INTERVAL_MS = 10_000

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
  const [agents, setAgents] = useState<AgentHealthInfo[]>([])
  const [busStats, setBusStats] = useState<BusStats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null)
  const [restartingAgent, setRestartingAgent] = useState<string | null>(null)
  const [exportingDiag, setExportingDiag] = useState(false)
  const [exportDiagMsg, setExportDiagMsg] = useState<string | null>(null)

  const loadAll = useCallback(async () => {
    try {
      const h = await fetchHealth()
      setHealth(h)
      setError(null)
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Failed to load status')
    } finally {
      setLoading(false)
    }
    try {
      const engs = await listEngines()
      setEngines(engs)
    } catch {
      // non-fatal
    }
    try {
      const ags = await listAgents()
      setAgents(ags)
    } catch {
      // non-fatal
    }
    try {
      const stats = await getBusStats()
      setBusStats(stats)
    } catch {
      // non-fatal
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    loadAll().catch(() => {})
    const timer = setInterval(() => {
      if (!cancelled) loadAll().catch(() => {})
    }, REFRESH_INTERVAL_MS)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [loadAll])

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

  async function handleRestartAgent(name: string) {
    setRestartingAgent(name)
    try {
      await restartAgent(name)
      await loadAll()
    } catch {
      // ignore
    } finally {
      setRestartingAgent(null)
    }
  }

  async function handleExportDiagnostics() {
    setExportingDiag(true)
    setExportDiagMsg(null)
    try {
      await triggerDiagnosticsExport()
      setExportDiagMsg('Download started.')
    } catch {
      setExportDiagMsg('Export failed.')
    } finally {
      setExportingDiag(false)
      setTimeout(() => setExportDiagMsg(null), 4000)
    }
  }

  if (loading) {
    return (
      <div className="pt-20 pb-20 px-6 page-fade">
        <TaskProgressOverlay visible status="Loading service status…" />
      </div>
    )
  }

  if (error && !health) {
    return (
      <div className="pt-20 pb-20 px-6 page-fade">
        <div
          className="rounded-lg border p-4 text-sm"
          style={{ backgroundColor: 'rgba(254,202,202,0.3)', borderColor: '#fecaca', color: '#991b1b' }}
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
        <h1 className="text-xl font-bold" style={{ color: '#0f172a', fontFamily: 'Inter, system-ui, sans-serif', fontWeight: 800 }}>
          Service Status
        </h1>
        <p className="text-sm" style={{ color: '#94a3b8' }}>System health and engine availability</p>
      </div>

      {/* Service health card */}
      <div className="rounded-xl border p-5 mb-6" style={{ backgroundColor: '#ffffff', borderColor: '#e2e8f0', boxShadow: '0 2px 10px rgba(0,0,0,0.07)' }}>
        <div className="flex items-center gap-2 mb-4">
          <span
            className="w-2 h-2 rounded-full status-pulse-active"
            style={{ backgroundColor: health.status === 'ok' ? '#10b981' : '#ef4444' }}
          />
          <h2 className="text-sm font-semibold" style={{ color: '#0f172a', fontFamily: 'Inter, system-ui, sans-serif', fontWeight: 700 }}>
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

      {/* Agents section */}
      {agents.length > 0 && (
        <div className="mb-6">
          <h2 className="text-xs font-semibold tracking-widest mb-3" style={{ color: '#94a3b8' }}>
            AGENTS
          </h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {agents.map((agent) => (
              <AgentCard
                key={agent.name}
                agent={agent}
                restarting={restartingAgent === agent.name}
                onRestart={() => handleRestartAgent(agent.name)}
              />
            ))}
          </div>
        </div>
      )}

      {/* Bus stats card */}
      {busStats && (
        <div className="mb-6">
          <h2 className="text-xs font-semibold tracking-widest mb-3" style={{ color: '#94a3b8' }}>
            MESSAGE BUS
          </h2>
          <div className="rounded-xl border p-5" style={{ backgroundColor: '#ffffff', borderColor: '#e2e8f0', boxShadow: '0 2px 10px rgba(0,0,0,0.07)' }}>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 mb-4">
              <InfoCell label="Published" value={String(busStats.total_published)} />
              <InfoCell label="Delivered" value={String(busStats.total_delivered)} />
              <InfoCell
                label="Dead Letters"
                value={String(busStats.total_dead_letters)}
                accent={busStats.total_dead_letters > 0 ? 'red' : undefined}
              />
              <InfoCell label="Active Topics" value={String(busStats.active_topics.length)} />
            </div>
            {busStats.active_topics.length > 0 && (
              <div className="flex flex-wrap gap-1 mt-2">
                {busStats.active_topics.map((t) => (
                  <span
                    key={t}
                    className="text-[9px] px-1.5 py-0.5 rounded"
                    style={{ backgroundColor: '#f8fafc', color: '#94a3b8', border: '1px solid #e2e8f0' }}
                  >
                    {t}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Engine cards */}
      {engines.length > 0 && (
        <div className="mb-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-xs font-semibold tracking-widest" style={{ color: '#94a3b8' }}>
              ENGINES
            </h2>
            <button
              onClick={handleRefreshEngines}
              disabled={refreshing}
              className="text-xs px-2.5 py-1 rounded border transition-colors"
              style={{
                borderColor: '#e2e8f0',
                color: refreshing ? '#cbd5e1' : '#94a3b8',
                backgroundColor: '#f8fafc',
              }}
            >
              {refreshing ? 'Refreshing...' : 'Refresh Engines'}
            </button>
          </div>
          {refreshMsg && (
            <p className="text-xs mb-2" style={{ color: '#10b981' }}>{refreshMsg}</p>
          )}
          <TaskProgressOverlay visible={refreshing} status="Refreshing engines…" />
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {engines.map((eng) => (
              <EngineCard key={eng.name} engine={eng} />
            ))}
          </div>
        </div>
      )}

      {/* Diagnostics section */}
      <div className="mb-6">
        <h2 className="text-xs font-semibold tracking-widest mb-3" style={{ color: '#94a3b8' }}>
          DIAGNOSTICS
        </h2>
        <div className="rounded-xl border p-5" style={{ backgroundColor: '#ffffff', borderColor: '#e2e8f0', boxShadow: '0 2px 10px rgba(0,0,0,0.07)' }}>
          <p className="text-sm mb-3" style={{ color: '#64748b' }}>
            Export a full diagnostic bundle (logs, bus stats, agent health, traces) for debugging.
          </p>
          <div className="flex items-center gap-3">
            <button
              onClick={handleExportDiagnostics}
              disabled={exportingDiag}
              className="text-xs px-3 py-1.5 rounded border transition-colors"
              style={{
                borderColor: '#e2e8f0',
                color: exportingDiag ? '#cbd5e1' : '#0f172a',
                backgroundColor: exportingDiag ? '#f8fafc' : '#f1f5f9',
                fontWeight: 600,
              }}
            >
              {exportingDiag ? 'Exporting…' : 'Export Diagnostics'}
            </button>
            {exportDiagMsg && (
              <span className="text-xs" style={{ color: '#10b981' }}>{exportDiagMsg}</span>
            )}
          </div>
        </div>
      </div>

      {/* Recent activity */}
      <div>
        <h2 className="text-xs font-semibold tracking-widest mb-3" style={{ color: '#94a3b8' }}>
          RECENT ACTIVITY
        </h2>
        <div className="rounded-xl border divide-y" style={{ borderColor: '#e2e8f0' }}>
          {activity.map((item) => (
            <div key={item.id} className="flex items-center gap-3 px-4 py-3">
              <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: '#06b6d4' }} />
              <span className="text-sm flex-1" style={{ color: '#64748b' }}>{item.message}</span>
              <span className="text-xs" style={{ color: '#94a3b8' }}>{item.time}</span>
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
  const valueColor = accent === 'green' ? '#166534' : accent === 'red' ? '#991b1b' : '#0f172a'
  return (
    <div>
      <p className="text-[9px] font-semibold tracking-widest mb-0.5" style={{ color: '#94a3b8' }}>
        {label.toUpperCase()}
      </p>
      <p className="text-base font-semibold" style={{ color: valueColor, fontFamily: '"JetBrains Mono", monospace' }}>
        {value}
      </p>
    </div>
  )
}

interface AgentCardProps {
  agent: AgentHealthInfo
  restarting: boolean
  onRestart: () => void
}

function AgentCard({ agent, restarting, onRestart }: AgentCardProps) {
  const dotColor =
    agent.status === 'healthy' ? '#10b981' : agent.status === 'degraded' ? '#f59e0b' : '#ef4444'
  const badgeColor =
    agent.status === 'healthy'
      ? { bg: 'rgba(16,185,129,0.12)', text: '#166534' }
      : agent.status === 'degraded'
      ? { bg: 'rgba(245,158,11,0.12)', text: '#b45309' }
      : { bg: 'rgba(239,68,68,0.12)', text: '#991b1b' }

  const processed = typeof agent.metrics.messages_processed === 'number'
    ? agent.metrics.messages_processed
    : 0
  const lastCheck = agent.last_check
    ? new Date(agent.last_check).toLocaleTimeString()
    : 'never'

  return (
    <div
      className="rounded-xl border p-4"
      style={{ backgroundColor: '#ffffff', borderColor: '#e2e8f0', boxShadow: '0 1px 4px rgba(0,0,0,0.05)' }}
    >
      <div className="flex items-center gap-2 mb-2">
        <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: dotColor }} />
        <span className="text-sm font-semibold flex-1" style={{ color: '#0f172a', fontFamily: 'Inter, system-ui, sans-serif', fontWeight: 700 }}>
          {agent.name}
        </span>
        <span
          className="text-[10px] font-medium px-1.5 py-0.5 rounded"
          style={{ backgroundColor: badgeColor.bg, color: badgeColor.text }}
        >
          {agent.status}
        </span>
      </div>
      <p className="text-xs mb-2 truncate" style={{ color: '#94a3b8' }}>{agent.description}</p>
      <div className="flex items-center justify-between text-[10px]" style={{ color: '#94a3b8' }}>
        <span>msgs: <span style={{ color: '#64748b' }}>{processed}</span></span>
        <span>checked: <span style={{ color: '#64748b' }}>{lastCheck}</span></span>
      </div>
      <button
        onClick={onRestart}
        disabled={restarting}
        className="mt-2 w-full text-[10px] px-2 py-1 rounded border transition-colors"
        style={{
          borderColor: '#e2e8f0',
          color: restarting ? '#cbd5e1' : '#94a3b8',
          backgroundColor: '#f8fafc',
        }}
      >
        {restarting ? 'Restarting...' : 'Restart'}
      </button>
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
      style={{ backgroundColor: '#ffffff', borderColor: '#e2e8f0', boxShadow: '0 1px 4px rgba(0,0,0,0.05)' }}
    >
      <div className="flex items-center gap-2 mb-2">
        <span
          className="w-2 h-2 rounded-full shrink-0"
          style={{ backgroundColor: engine.available ? '#10b981' : '#f59e0b' }}
        />
        <span className="text-sm font-semibold" style={{ color: '#0f172a', fontFamily: 'Inter, system-ui, sans-serif', fontWeight: 700 }}>
          {engine.name}
        </span>
        <span
          className="ml-auto text-[10px] font-medium px-1.5 py-0.5 rounded"
          style={{
            backgroundColor: engine.available ? 'rgba(16,185,129,0.12)' : 'rgba(245,158,11,0.12)',
            color: engine.available ? '#166534' : '#b45309',
          }}
        >
          {engine.available ? 'Online' : 'Offline'}
        </span>
        {!engine.available && engine.install_tip && (
          <button
            className="ml-1 w-4 h-4 rounded-full text-[9px] flex items-center justify-center shrink-0"
            style={{ backgroundColor: '#f1f5f9', color: '#94a3b8', fontWeight: 700, border: '1px solid #e2e8f0' }}
            onClick={() => setShowTip((v) => !v)}
            aria-label={`Install tip for ${engine.name}`}
          >
            ?
          </button>
        )}
      </div>
      {!engine.available && engine.install_tip && showTip && (
        <div
          className="text-xs mt-1 px-2 py-1.5 rounded border"
          style={{ backgroundColor: '#fffbf0', borderColor: '#fde68a', color: '#94a3b8' }}
        >
          {engine.install_tip}
        </div>
      )}
      {engine.capabilities.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-2">
          {engine.capabilities.map((cap) => (
            <span key={cap} className="text-[9px] px-1.5 py-0.5 rounded" style={{ backgroundColor: '#f8fafc', color: '#64748b', border: '1px solid #e2e8f0' }}>
              {cap}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
