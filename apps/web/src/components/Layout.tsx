import { Outlet, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Sidebar from './Sidebar'
import ChatPanel from './ChatPanel'
import AIAgentDrawer from './AIAgentDrawer'
import {
  listAgents,
  listDownloads,
  getStorageAnalytics,
} from '../api/client'

const LIVE_TELEMETRY_INTERVAL_MS = 3000
const SIDEBAR_WIDTH = 220

export default function Layout() {
  const [agentsCount, setAgentsCount] = useState(0)
  const [storageUsedBytes, setStorageUsedBytes] = useState(0)
  const [storageTotalBytes, setStorageTotalBytes] = useState(0)
  const [bandwidthBytesPerSec, setBandwidthBytesPerSec] = useState(0)
  const [chatOpen, setChatOpen] = useState(false)
  const navigate = useNavigate()

  async function refreshTelemetry() {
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
    listAgents()
      .then((agents) => setAgentsCount(agents.length))
      .catch(() => {})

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
      style={{
        minHeight: '100vh',
        backgroundColor: '#0f0f1a',
        display: 'flex',
      }}
    >
      {/* Left sidebar — fixed, 220px */}
      <Sidebar
        agentsCount={agentsCount}
        storageUsedBytes={storageUsedBytes}
        storageTotalBytes={storageTotalBytes}
        bandwidthBytesPerSec={bandwidthBytesPerSec}
        onOpenChat={() => setChatOpen(true)}
      />

      {/* Main content area — offset by sidebar width, flex-grow */}
      <main
        style={{
          marginLeft: SIDEBAR_WIDTH,
          flex: 1,
          minWidth: 0,
          minHeight: '100vh',
          /* Leave room for the AI Agent drawer toggle button */
          paddingRight: 20,
        }}
      >
        <Outlet />
      </main>

      {/* Right panel — AI Agent drawer (collapsible, 280px open) */}
      <AIAgentDrawer onViewDownloads={handleViewDownloads} />

      {/* Legacy ChatPanel: shown when user opens AI Chat from sidebar */}
      {chatOpen && (
        <ChatPanel onClose={() => setChatOpen(false)} onViewDownloads={handleViewDownloads} />
      )}
    </div>
  )
}
