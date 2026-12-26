import { Outlet, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Sidebar from './Sidebar'
import AIAgentDrawer from './AIAgentDrawer'
import AiModelSplash from './AiModelSplash'
import {
  listAgents,
  getStorageAnalytics,
} from '../api/client'

const SIDEBAR_WIDTH = 220

export default function Layout() {
  const [agentsCount, setAgentsCount] = useState(0)
  const [storageUsedBytes, setStorageUsedBytes] = useState(0)
  const [storageTotalBytes, setStorageTotalBytes] = useState(0)
  const navigate = useNavigate()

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
  }, [])

  function handleViewDownloads() {
    navigate('/downloads')
  }

  return (
    <div className="min-h-screen bg-shell-bg flex">
      <AiModelSplash />
      {/* Left sidebar — fixed, 220px */}
      <Sidebar
        agentsCount={agentsCount}
        storageUsedBytes={storageUsedBytes}
        storageTotalBytes={storageTotalBytes}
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
    </div>
  )
}
