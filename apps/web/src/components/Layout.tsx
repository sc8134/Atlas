import { Outlet, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Sidebar from './Sidebar'
import ChatPanel from './ChatPanel'
import {
  listEngines,
  listAgents,
  listDownloads,
  fetchHealth,
  getStorageAnalytics,
  EngineStatus,
} from '../api/client'

const LIVE_TELEMETRY_INTERVAL_MS = 3000

export default function Layout() {
  const [engines, setEngines] = useState<EngineStatus[]>([])
  const [agentsCount, setAgentsCount] = useState(0)
  const [storageUsedBytes, setStorageUsedBytes] = useState(0)
  const [storageTotalBytes, setStorageTotalBytes] = useState(0)
  const [bandwidthBytesPerSec, setBandwidthBytesPerSec] = useState(0)
  const [version, setVersion] = useState('')
  const [chatOpen, setChatOpen] = useState(false)
  const navigate = useNavigate()

  async function refreshTelemetry() {
    // Live download speed from the transfer rows themselves.
    try {
      const items = await listDownloads()
      const speed = items
        .filter((d) => d.status === 'downloading')
        .reduce((sum, d) => sum + d.speed_bytes_per_second, 0)
      setBandwidthBytesPerSec(speed)
    } catch {
      // telemetry only; keep the previous value
    }
  }

  useEffect(() => {
    // Load download engines availability
    listEngines()
      .then((data) => setEngines(data))
      .catch(() => {})

    // Live agent count powers the Status badge in the sidebar.
    listAgents()
      .then((agents) => setAgentsCount(agents.length))
      .catch(() => {})

    fetchHealth()
      .then((health) => setVersion(health.version))
      .catch(() => {})

    // Real disk usage of the download directory plus library size.
    getStorageAnalytics()
      .then((storage) => {
        setStorageUsedBytes(storage.used_bytes)
        setStorageTotalBytes(storage.total_bytes)
      })
      .catch(() => {})

    refreshTelemetry()
    const timer = setInterval(refreshTelemetry, LIVE_TELEMETRY_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [])

  // Merge ffmpeg into the engines list so Sidebar can render its dot correctly
  const allEngines: EngineStatus[] = [
    ...engines,
    { name: 'ffmpeg', available: false, capabilities: ['media', 'convert', 'thumbnail'] },
  ]

  function handleViewDownloads() {
    setChatOpen(false)
    navigate('/downloads')
  }

  return (
    <div
      className="min-h-screen"
      style={{ background: 'linear-gradient(180deg, #f0f2f5 0%, #ebe8e1 100%)' }}
    >
      <Sidebar
        engines={allEngines}
        agentsCount={agentsCount}
        storageUsedBytes={storageUsedBytes}
        storageTotalBytes={storageTotalBytes}
        bandwidthBytesPerSec={bandwidthBytesPerSec}
        version={version}
        onOpenChat={() => setChatOpen(true)}
      />
      {/* Main content area offset for 280px sidebar */}
      <div style={{ marginLeft: 280 }}>
        <Outlet />
      </div>
      {chatOpen && (
        <ChatPanel onClose={() => setChatOpen(false)} onViewDownloads={handleViewDownloads} />
      )}
    </div>
  )
}
