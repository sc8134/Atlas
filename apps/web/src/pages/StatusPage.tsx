import { useEffect, useState } from 'react'
import { fetchHealth, ServiceHealth, AtlasApiError } from '../api/client'

function formatUptime(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  if (h > 0) return `${h}h ${m}m ${s}s`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
}

export default function StatusPage() {
  const [health, setHealth] = useState<ServiceHealth | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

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
    return () => {
      cancelled = true
    }
  }, [])

  if (loading) {
    return <p className="text-slate-400">Loading...</p>
  }

  if (error) {
    return (
      <div className="rounded-lg bg-red-900/40 border border-red-700 p-4 text-red-300">
        {error}
      </div>
    )
  }

  if (!health) return null

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Service Status</h1>
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <StatCard label="Status" value={health.status} accent="green" />
        <StatCard label="Service" value={health.service} />
        <StatCard label="Version" value={health.version} />
        <StatCard label="Uptime" value={formatUptime(health.uptime_seconds)} />
      </div>
    </div>
  )
}

interface StatCardProps {
  label: string
  value: string
  accent?: 'green'
}

function StatCard({ label, value, accent }: StatCardProps) {
  const valueClass = accent === 'green' ? 'text-green-400' : 'text-white'
  return (
    <div className="rounded-lg bg-slate-800 border border-slate-700 p-4">
      <p className="text-xs text-slate-400 uppercase tracking-wider mb-1">{label}</p>
      <p className={`text-lg font-semibold ${valueClass}`}>{value}</p>
    </div>
  )
}
