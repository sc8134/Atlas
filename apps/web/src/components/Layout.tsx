import { Outlet, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Sidebar from './Sidebar'
import ChatPanel from './ChatPanel'
import {
  listAgents,
  listDownloads,
  getStorageAnalytics,
} from '../api/client'

const LIVE_TELEMETRY_INTERVAL_MS = 3000

export default function Layout() {
  const [agentsCount, setAgentsCount] = useState(0)
  const [storageUsedBytes, setStorageUsedBytes] = useState(0)
  const [storageTotalBytes, setStorageTotalBytes] = useState(0)
  const [bandwidthBytesPerSec, setBandwidthBytesPerSec] = useState(0)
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
    // Live agent count powers the Status badge in the sidebar.
    listAgents()
      .then((agents) => setAgentsCount(agents.length))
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
        agentsCount={agentsCount}
        storageUsedBytes={storageUsedBytes}
        storageTotalBytes={storageTotalBytes}
        bandwidthBytesPerSec={bandwidthBytesPerSec}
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
