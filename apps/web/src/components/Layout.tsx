import { Outlet, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Sidebar from './Sidebar'
import ChatPanel from './ChatPanel'
import { listEngines, listAgents, EngineStatus } from '../api/client'

export default function Layout() {
  const [engines, setEngines] = useState<EngineStatus[]>([])
  const [ffmpegAvailable, setFfmpegAvailable] = useState(false)
  const [chatOpen, setChatOpen] = useState(false)
  const navigate = useNavigate()

  useEffect(() => {
    // Load download engines availability
    listEngines()
      .then((data) => setEngines(data))
      .catch(() => {})

    // Load agent health to get ffmpeg availability from media agent
    listAgents()
      .then((agents) => {
        const media = agents.find((a) => a.name === 'media')
        if (media) {
          const ffmpeg = media.metrics['ffmpeg_available']
          setFfmpegAvailable(ffmpeg === true)
        }
      })
      .catch(() => {})
  }, [])

  // Merge ffmpeg into the engines list so Sidebar can render its dot correctly
  const allEngines: EngineStatus[] = [
    ...engines,
    { name: 'ffmpeg', available: ffmpegAvailable, capabilities: ['media', 'convert', 'thumbnail'] },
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
