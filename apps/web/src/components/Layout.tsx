import { Outlet } from 'react-router-dom'
import { useEffect, useState } from 'react'
import Sidebar from './Sidebar'
import { listEngines, EngineStatus } from '../api/client'

export default function Layout() {
  const [engines, setEngines] = useState<EngineStatus[]>([])

  useEffect(() => {
    listEngines()
      .then((data) => setEngines(data))
      .catch(() => {
        // engines panel shows "None detected" on failure
      })
  }, [])

  return (
    <div className="min-h-screen dot-grid-bg" style={{ backgroundColor: '#0a0f1e' }}>
      <Sidebar
        engines={engines}
        storageUsedBytes={0}
        storageTotalBytes={107_374_182_400}
        bandwidthBytesPerSec={0}
      />
      {/* Main content area offset for sidebar */}
      <div className="ml-[200px]">
        <Outlet />
      </div>
    </div>
  )
}
