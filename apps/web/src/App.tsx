import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import StatusPage from './pages/StatusPage'
import DownloadsPage from './pages/DownloadsPage'
import SettingsPage from './pages/SettingsPage'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<Navigate to="status" replace />} />
        <Route path="status" element={<StatusPage />} />
        <Route path="downloads" element={<DownloadsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  )
}
