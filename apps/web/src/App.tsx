import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import StatusPage from './pages/StatusPage'
import DownloadsPage from './pages/DownloadsPage'
import SettingsPage from './pages/SettingsPage'
import MediaLibraryPage from './pages/MediaLibraryPage'
import AnalyticsPage from './pages/AnalyticsPage'
import SearchPage from './pages/SearchPage'
import FileDownloadsPage from './pages/FileDownloadsPage'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<Navigate to="/downloads" replace />} />
        <Route path="/downloads" element={<DownloadsPage />} />
        <Route path="/media" element={<MediaLibraryPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/file-downloads" element={<FileDownloadsPage />} />
        <Route path="/status" element={<StatusPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  )
}
