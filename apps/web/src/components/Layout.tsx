import { Outlet, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Sidebar from './Sidebar'
import ChatPanel from './ChatPanel'
import { listEngines, EngineStatus } from '../api/client'

export default function Layout() {
  const [engines, setEngines] = useState<EngineStatus[]>([])
  const [chatOpen, setChatOpen] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    listEngines()
      .then((data) => setEngines(data))
      .catch(() => {
        // engines panel shows static list on failure
      })
  }, [])

  function handleViewDownloads() {
    setChatOpen(false)
    navigate('/downloads')
  }

  return (
    <div
      className="min-h-screen"
      style={{ background: 'linear-gradient(180deg, #ffffff 0%, #fdfaf4 100%)' }}
    >
      <Sidebar
        engines={engines}
        storageUsedBytes={0}
        storageTotalBytes={107_374_182_400}
        bandwidthBytesPerSec={0}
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
