# Atlas AI Hardening Report

**Branch:** main  
**Base commit:** 71102a3  
**Date:** 2025-01

---

## Verification Results

| Check | Result | Evidence |
|-------|--------|----------|
| pytest | PASS | 360 passed, 3 warnings in 118 s |
| mypy | PASS | no issues found in 114 source files |
| ruff | PASS | All checks passed |
| tsc --noEmit | PASS | exit 0, no errors |
| ESLint --max-warnings=0 | PASS | exit 0, no warnings |
| Vitest | PASS | 55 tests passed (6 test files) |
| npm run build | PASS | built in 4.24 s, 279 kB JS bundle |

---

## GROUP 1: Critical Wiring

### 1a. DownloadService bus events
**Status: Already complete in v0.8.0.**  
`download_service.py` publishes `event.download.completed` and `event.download.failed` on the bus. The bus is injected via constructor and wired in `container.py`. Verified no additional changes needed.

### 1b. Media package wiring
**Status: Already complete in v0.8.0.**  
`container.py` builds `MediaLibraryService`, `ThumbnailService`, and `ConversionQueue` and injects them into the router. `app.py` starts and stops agents through `agent_registry.start_all()` / `stop_all()`. No changes needed.

### 1c. Chunk state persistence
**Status: Already complete in v0.8.0.**  
`chunk_manager.py` calls `_persist_chunk()` which writes to `ChunkStateRow` via SQLite after every chunk completes. State is cleared on completion/cancel via `_clear_chunk_state()`. No changes needed.

---

## GROUP 2: AI Chat Hardening

### 2a. Confidence fallback
**Status: Already complete in v0.8.0.**  
`pipeline.py` always returns the AI reply regardless of confidence. The low-confidence path returns the reply with an actions list; replies are never discarded.

### 2b. MediaConvert action
**Status: Already complete in v0.8.0.**  
`ai.py` wires `ActionType.MEDIA_CONVERT` to call `ConversionQueue.enqueue()` via `_handle_media_convert()`. Returns `job_id` in the reply string.

### 2c. download_card fix
**Status: Already complete in v0.8.0.**  
When `StartDownload` succeeds, `download_card` is populated with `download_id`, `filename`, `engine`, and `priority` from the bus reply.

### 2d. QueueControl wire-up
**Status: Already complete in v0.8.0.**  
`pause_all` and `resume_all` call `downloads.pause_all()` and `downloads.resume_all()` directly in `ai.py`.

---

## GROUP 3: UI and UX Fixes

### 3a. Converter modal
**Changed:** `MediaLibraryPage.tsx`  
Replaced `ConvertDropdown` (small inline dropdown) with `ConvertModal` (full modal). Modal features:
- Format selector pills: MP4/MKV/WebM for video, MP3/AAC/FLAC/WAV for audio
- Resolution selector: 720p/1080p/4K, only shown for video-to-video conversions
- Amber Convert button matching the Atlas design system
- Progress bar that animates 0-100% once job is queued
- White modal background, `#e2e8f0` borders, `#f59e0b` amber accents

### 3b. Download directory browse
**Changed:** `apps/api/atlas_service/api/routes/settings.py`, `apps/web/src/api/client.ts`, `apps/web/src/pages/SettingsPage.tsx`  
Added `POST /api/v1/settings/browse-folder` endpoint that runs PowerShell `FolderBrowserDialog` and returns `{path: string}`. Added `browseFolder()` to the API client. Added Browse button next to the download directory input in SettingsPage.

### 3c. YouTube search
**Changed:** `packages/agents/atlas_agents/search_agent.py`, `apps/web/src/pages/SearchPage.tsx`, `apps/web/src/api/client.ts`  
Added `youtube_search(query, max_results=8)` method using yt-dlp `ytsearch{n}:query`. Returns title/url/thumbnail/duration/view_count. `SearchResult` dataclass extended with these fields. `searchContent()` API client function accepts a `source` parameter. `SearchPage.tsx` rebuilt with:
- Platform toggle pills (All/YouTube/Web) in the header
- YouTube results rendered as a thumbnail grid with platform badge, duration, view count, and Download button
- Web results rendered as the existing list cards
- Download button opens `NewDownloadModal` pre-filled with the URL

### 3d. Engine routing fix
**Changed:** `packages/my-engine/my_engine/registry.py`  
Added `.pdf`, `.doc`, `.docx`, `.xls`, `.xlsx`, `.ppt`, `.pptx` to `LARGE_FILE_EXTENSIONS` so these route to aria2/HTTP instead of yt-dlp.

### 3e. Sidebar cleanup
**Changed:** `apps/web/src/components/Sidebar.tsx`, `apps/web/src/components/Layout.tsx`  
Removed the ENGINES section (yt-dlp/aria2/ffmpeg/my-dl pills) and the CURRENT BUILD phase badge. Removed the `engines` and `version` props from `SidebarProps`. Updated `Layout.tsx` to not pass them and removed unused imports.

### 3f. Atlas icon
**New files:** `installer/atlas.ico`, `scripts/make_ico.py`  
**Changed:** `apps/api/atlas_service/runtime/tray.py`, `scripts/atlas-service.spec`, `installer/atlas-setup.nsi`  
Created `scripts/make_ico.py` to generate a Windows ICO file programmatically with Pillow at sizes 16/32/48/256. `tray.py` now loads `atlas.ico` when present and falls back to the drawn glyph. `atlas-service.spec` bundles the ICO and passes `icon=` to `EXE()`. `atlas-setup.nsi` adds `MUI_ICON` and `MUI_UNICON` defines and copies `atlas.ico` to `$INSTDIR`.

---

## GROUP 4: Frontend Data and Polish

### 4a. Sidebar live data
**Status: Already complete in v0.8.0.**  
`Layout.tsx` polls `listDownloads()` every 3 s for speed, and `getStorageAnalytics()` on mount for storage values. No mock numbers.

### 4b. Agents health cards on Status page
**Status: Already complete in v0.8.0.**  
`StatusPage.tsx` calls `GET /api/v1/agents` and auto-refreshes every 10 s via `setInterval`. Renders `AgentCard` per agent.

### 4c. Media Library page
**Changed:** `MediaLibraryPage.tsx`  
Added `crossOrigin="anonymous"` to the `<video>` element. Thumbnails already load from `/api/v1/media/{id}/thumbnail` with `PlaceholderIcon` fallback. Filter buttons already functional (call `listMedia({ type })` on change).

### 4d. isMediaUrl extension
**Changed:** `apps/web/src/components/NewDownloadModal.tsx`  
`isMediaUrl()` now also returns `true` for URLs whose path ends in `.mp4`, `.mkv`, `.webm`, `.mov`, `.avi`, `.flv`, `.wmv`, `.m4v`, `.mp3`, `.flac`, `.aac`, `.wav`, `.ogg`, `.m4a`, `.opus`.

### 4e. Search route
**Status: Already complete in v0.8.0.**  
`App.tsx` has `<Route path="/search" element={<SearchPage />} />`. Sidebar has Search nav item linking to `/search`.

---

## GROUP 5: PyInstaller and Installer

### 5a. atlas_media hiddenimports
**Changed:** `scripts/atlas-service.spec`  
Added `atlas_media.library` to hiddenimports. Added `atlas.ico` to datas and `icon=str(atlas_ico)` to `EXE()`.

### 5b. Model download script
**Changed:** `installer/atlas-setup.nsi`  
Updated the model download comment to show the aria2c command pattern:
```
"$INSTDIR\aria2c.exe" --dir="MODELS_DIR" --out="MODEL_FILE" --max-connection-per-server=4 --split=4 --continue=true "MODEL_URL"
```
The download remains opt-in (commented out) since the service handles it on first launch via `LocalLLMProvider.ensure_ready()`.

---

## Changes Summary

| File | Change |
|------|--------|
| `apps/api/atlas_service/api/routes/settings.py` | Added `POST /settings/browse-folder` endpoint |
| `apps/api/atlas_service/runtime/tray.py` | Load atlas.ico for tray icon |
| `apps/web/src/api/client.ts` | Added `browseFolder()`, `source` param to `searchContent()`, extended `AgentSearchResult` |
| `apps/web/src/components/Layout.tsx` | Removed engines/version props |
| `apps/web/src/components/NewDownloadModal.tsx` | Added `initialUrl` prop, extended `isMediaUrl` |
| `apps/web/src/components/Sidebar.tsx` | Removed ENGINES section and CURRENT BUILD badge |
| `apps/web/src/pages/MediaLibraryPage.tsx` | ConvertModal replaces ConvertDropdown, crossOrigin on video |
| `apps/web/src/pages/SearchPage.tsx` | Platform toggle, YouTube grid cards, NewDownloadModal pre-fill |
| `apps/web/src/pages/SettingsPage.tsx` | Browse button for folder picker |
| `installer/atlas-setup.nsi` | MUI_ICON/MUI_UNICON, atlas.ico, aria2c model download comment |
| `installer/atlas.ico` | New - Windows ICO 16/32/48/256 |
| `packages/agents/atlas_agents/search_agent.py` | youtube_search(), extended SearchResult |
| `packages/my-engine/my_engine/registry.py` | Added doc/archive extensions to LARGE_FILE_EXTENSIONS |
| `scripts/atlas-service.spec` | atlas_media.library hiddenimport, atlas.ico in datas/EXE icon |
| `scripts/make_ico.py` | New - Pillow-based ICO generator |
